"""Onglet « Probabilités » : est-ce que les pourcentages du graphique disent vrai ?

Deux sources de projections figées :
- le journal automatique de scen.py (data/scen_log.json, figé chaque jour par le collecteur) ;
- les projections figées à la main depuis la page (table Supabase scen_freeze).

Ce script :
1. tranche les projections manuelles échues (même règle que scen.py, bougies 5 min / 15 min / 1 h selon l'horizon)
   et écrit le verdict dans la table ;
2. pour chaque raté, note ce qui s'est passé pendant la fenêtre (alerte grave, actualité, marché entier, niveau,
   volatilité). Ce sont des coïncidences, pas des preuves de cause ;
3. publie un résumé dans feed["proba"].
Mode mesure uniquement : aucune règle n'est modifiée. Gratuit, aucune clé secrète (clé publique Supabase).
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, math, os, time, urllib.request, urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FEED, LOG, DST = os.path.join(D, "feed.json"), os.path.join(D, "scen_log.json"), os.path.join(D, "danger_state.json")
NOW = int(time.time() * 1000)
H = 3600e3
T0 = time.time()
SBU = "https://lqefewiwrecdjommktgm.supabase.co/rest/v1/"
SBK = "sb_publishable_IMMxd7lqThb0elf0Z2JwNQ_3Da4tdWq"
UA = {"User-Agent": "perps-collector", "Content-Type": "application/json"}
K5 = ("rej", "bo", "bnc", "bd", "rng")
IV = {"1h": ("5m", 300e3), "eod": ("15m", 900e3), "3j": ("1h", 3600e3)}
HZ_AUTO = {"fin de journée": "eod", "3 jours": "3j", "1 h": "1h"}
REG = []
W = {"trend": 1.2, "mom": .5, "sent": .3, "news": .6, "book": .2, "crowd": -.3}


def budget(s):
    return time.time() - T0 < s


def sb_all(path, cap):
    """Lecture par pages de 1000 (limite du serveur)."""
    out, off = [], 0
    while off < cap:
        part = sb("GET", path + "&limit=1000&offset=%d" % off) or []
        out += part
        if len(part) < 1000:
            break
        off += 1000
    return out


def sb(method, path, body=None):
    req = urllib.request.Request(SBU + path, data=None if body is None else json.dumps(body).encode(), method=method,
                                 headers={"apikey": SBK, "Authorization": "Bearer " + SBK, "User-Agent": "perps-collector",
                                          "Content-Type": "application/json", "Prefer": "return=minimal"})
    with urllib.request.urlopen(req, timeout=15) as r:
        b = r.read()
        return json.loads(b) if b else None


CC = {}


def candles(coin, iv, a, b):
    key = (coin, iv, int(a // 6e5), int(b // 6e5))
    if key in CC:
        return CC[key]
    body = json.dumps({"type": "candleSnapshot", "req": {"coin": coin, "interval": iv, "startTime": int(a), "endTime": int(b)}}).encode()
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=body, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        cs = [[int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])] for k in json.loads(r.read())]
    time.sleep(0.2)
    CC[key] = cs
    return cs


def outcome(e, cs, ivms):
    cs = [k for k in cs if k[0] + ivms > e["t"] and k[0] < e["end"]]
    if len(cs) < 1:
        return None
    for k in cs:
        hu, hd = k[2] >= e["up"], k[3] <= e["dn"]
        if hu and hd:
            return "amb"
        if hu or hd:
            last = cs[-1][4]
            if hu:
                return "bo" if e.get("rh") is None or last > e["rh"] else "rej"
            return "bd" if e.get("sl") is None or last < e["sl"] else "bnc"
    return "rng"


def direction(k):
    return "up" if k in ("bo", "rej") else "dn" if k in ("bd", "bnc") else "flat" if k == "rng" else None


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def ret(coin, a, b):
    try:
        cs = candles(coin, "1h", a - H, b + H)
        ins = [k for k in cs if a - H <= k[0] < b]
        if len(ins) < 2:
            return None
        return (ins[-1][4] / ins[0][1] - 1) * 100
    except Exception:
        return None


def context(e, F, alerts):
    """Ce qui a coïncidé avec un raté. Jamais une preuve de cause."""
    sym = e["c"].split(":")[-1].upper()
    top = max(e["pr"], key=e["pr"].get)
    o = e["o"]
    pd, od = direction(top), direction(o)
    # 1. alerte grave ou actualité pendant la fenêtre
    for a in alerts:
        if str(a.get("asset") or "").upper() != sym:
            continue
        t = a.get("first") or a.get("det") or 0
        if e["t"] <= t <= e["end"]:
            txt = a.get("head") or a.get("title") or a.get("fam") or "alerte"
            return {"tag": "evt", "txt": "Alerte grave à " + datetime.fromtimestamp(t / 1000, ZoneInfo("Europe/Paris")).strftime("%H:%M") + " : " + str(txt)[:160]}
    gn = (((F.get("gnews") or {}).get("by") or {}).get(sym)) or []
    for n in gn:
        t = n.get("t") or 0
        if e["t"] <= t <= e["end"]:
            return {"tag": "evt", "txt": "Actualité pendant la fenêtre : " + str(n.get("title") or "")[:160]}
    # 2. tout le marché dans le même sens
    ref = "BTC" if not e["c"].startswith("xyz:") else "xyz:SP500"
    if ref != e["c"] and od in ("up", "dn"):
        m = ret(ref, e["t"], e["end"])
        lim = 2.5 if ref == "BTC" else 1.0
        if m is not None and abs(m) >= lim and (m > 0) == (od == "up"):
            return {"tag": "mkt", "txt": ("Tout le marché" if ref != "BTC" else "Le Bitcoin") + " a " + ("monté" if m > 0 else "baissé") + " de %.1f %% sur la période." % abs(m)}
    # 3. changement de rythme pendant la fenêtre (ml.py, bibliothèque ruptures)
    for g in REG:
        if g.get("c") == e["c"] and e["t"] <= g.get("t", 0) <= e["end"]:
            return {"tag": "reg", "txt": "Changement de rythme à " + datetime.fromtimestamp(g["t"] / 1000, ZoneInfo("Europe/Paris")).strftime("%H:%M") + " : le marché est devenu %.1f fois plus %s pendant la fenêtre." % (g["ratio"] if g["ratio"] >= 1 else 1 / g["ratio"], "agité" if g["ratio"] >= 1 else "calme")}
    # 4. niveau ou volatilité mal estimés
    if pd == "flat" and od != "flat":
        return {"tag": "vol", "txt": "On attendait un prix calme, il a bougé jusqu'à un niveau : la volatilité était sous-estimée."}
    if od == "flat" and pd != "flat":
        return {"tag": "vol", "txt": "Le prix a moins bougé que prévu : la volatilité était surestimée."}
    if pd == od:
        lv = "la résistance" if pd == "up" else "le support"
        tenu = o in ("rej", "bnc")
        return {"tag": "lvl", "txt": lv[0].upper() + lv[1:] + (" a tenu" if tenu else " a cédé") + " alors qu'on attendait l'inverse."}
    return {"tag": "none", "txt": "Rien de notable trouvé pendant la fenêtre : le prix est parti " + ("vers le haut" if od == "up" else "vers le bas") + " sans raison visible."}


def bri(pr, o):
    return sum((pr.get(k, 0) - (1 if o == k else 0)) ** 2 for k in K5)


def mstats(rows, key):
    R_ = [r for r in rows if r.get(key)]
    n = len(R_)
    if not n:
        return {"n": 0}
    hit = sum(1 for r in R_ if max(r[key], key=r[key].get) == r["o"])
    return {"n": n, "hit": hit, "ci": wilson(hit, n), "brier": round(sum(bri(r[key], r["o"]) for r in R_) / n, 4)}


HZL = ("1h", "eod", "3j")
SWITCH = 1796256000000  # 3 déc. 2026, 0 h UTC


def ref_of(r):
    """Méthode affichée : méthode 1 pour tes figées, version du collecteur pour les siennes."""
    return r.get("m1") or r.get("col")


def methods_hz(fin):
    """Par horizon : méthode affichée, Chronos et mélange 50/50, sur les mêmes cas. Une méthode n'est proposée pour un
    horizon que si elle bat la méthode affichée sur au moins 100 cas, marge d'erreur entièrement du bon côté."""
    import calib
    out, prop = {}, {}
    for hz in HZL:
        R_ = [r for r in fin if r["hz"] == hz and ref_of(r) and r.get("chr")]
        d = {"n": len(R_), "chr": 0, "ref": 0, "eq": 0}
        mix = []
        for r in R_:
            a, b = ref_of(r).get(r["o"], 0), r["chr"].get(r["o"], 0)
            d["chr" if b > a + .02 else "ref" if a > b + .02 else "eq"] += 1
            mix.append({k: (ref_of(r)[k] + r["chr"][k]) / 2 for k in K5})
        best, pick = 0.0, None
        for mid, P_ in ([] if not R_ else [("ref", [ref_of(r) for r in R_]), ("chr", [r["chr"] for r in R_]), ("mix", mix)]):
            hit = sum(1 for q, r in zip(P_, R_) if max(q, key=q.get) == r["o"])
            x = {"n": len(R_), "hit": hit, "ci": wilson(hit, len(R_)), "brier": round(sum(bri(q, r["o"]) for q, r in zip(P_, R_)) / len(R_), 4)}
            if mid != "ref" and len(R_) >= 10:
                x["vs"] = calib.paired([bri(ref_of(r), r["o"]) for r in R_], [bri(q, r["o"]) for q, r in zip(P_, R_)])
                v = x["vs"]
                if v.get("better") and v.get("n", 0) >= 100 and (v.get("diff") or 0) < best:
                    best, pick = v["diff"], mid
            d[mid + "_s"] = x
        Q = [r for r in fin if r["hz"] == hz and ref_of(r) and r.get("rc")]
        if Q:
            hit = sum(1 for r in Q if max(r["rc"], key=r["rc"].get) == r["o"])
            hit0 = sum(1 for r in Q if max(ref_of(r), key=ref_of(r).get) == r["o"])
            x = {"n": len(Q), "hit": hit, "ci": wilson(hit, len(Q)), "hit_ref": hit0, "brier": round(sum(bri(r["rc"], r["o"]) for r in Q) / len(Q), 4),
                 "rc": sum(1 for r in Q if r["rc"].get(r["o"], 0) > ref_of(r).get(r["o"], 0) + .02), "ref": sum(1 for r in Q if ref_of(r).get(r["o"], 0) > r["rc"].get(r["o"], 0) + .02)}
            if len(Q) >= 10:
                x["vs"] = calib.paired([bri(ref_of(r), r["o"]) for r in Q], [bri(r["rc"], r["o"]) for r in Q])
            d["rc_s"] = x
        # base naïve (comparaison honnête) : fréquences des issues sur les cas déjà tranchés avant celui-ci, sans regarder l'avenir
        try:
            lag = {"1h": 3600000, "eod": 86400000, "3j": 3 * 86400000}[hz]
            A_ = sorted([r for r in fin if r["hz"] == hz and r.get("o") in K5], key=lambda r: r["t"])
            ts_ = [r["t"] for r in A_]
            NV = {}
            import bisect as _b
            cnt, done = {k: 0 for k in K5}, 0
            for r in A_:
                lim = _b.bisect_left(ts_, r["t"] - lag)
                while done < lim:
                    cnt[A_[done]["o"]] += 1; done += 1
                NV[id(r)] = {k: (cnt[k] + 1) / (done + 5) for k in K5}
            nv = {"n": len(A_), "m": {}}
            for mid, sel in (("ref", lambda r: ref_of(r)), ("rc", lambda r: r.get("rc")), ("chr", lambda r: r.get("chr")),
                             ("mix", lambda r: {k: (ref_of(r)[k] + r["chr"][k]) / 2 for k in K5} if ref_of(r) and r.get("chr") else None)):
                Z = [(r, sel(r)) for r in A_ if sel(r)]
                if len(Z) < 10:
                    continue
                v = calib.paired([bri(NV[id(r)], r["o"]) for r, _ in Z], [bri(q, r["o"]) for r, q in Z])
                v["brier_nv"] = round(sum(bri(NV[id(r)], r["o"]) for r, _ in Z) / len(Z), 4)
                v["brier"] = round(sum(bri(q, r["o"]) for r, q in Z) / len(Z), 4)
                v["hit_nv"] = sum(1 for r, _ in Z if max(NV[id(r)], key=NV[id(r)].get) == r["o"])
                v["hit"] = sum(1 for r, q in Z if max(q, key=q.get) == r["o"])
                # règle de décision fixée d'avance : 300 cas, marge d'erreur entièrement d'un côté
                v["verdict"] = ("en cours" if len(Z) < 300 else "meilleure que le hasard" if v.get("better")
                                else "pire que le hasard" if v.get("ci") and v["ci"][0] > 0 else "pas mieux que le hasard")
                nv["m"][mid] = v
            d["nv"] = nv
        except Exception as e_:
            d["nv"] = {"err": str(e_)[:120]}
        out[hz] = d
        if pick:
            prop[hz] = pick
    return out, prop


def cases(fin, per=150):
    """Cas par cas, les plus récents d'abord : ce qu'annonçaient la méthode affichée et Chronos, ce qui est arrivé."""
    out = {}
    for hz in HZL:
        R_ = sorted([r for r in fin if r["hz"] == hz and ref_of(r) and (r.get("chr") or r.get("rc"))], key=lambda r: -r["t"])[:per]
        L_ = []
        for r in R_:
            a, b = ref_of(r), (r.get("chr") or ref_of(r))
            ka, kb = max(a, key=a.get), max(b, key=b.get)
            pa, pb = a.get(r["o"], 0), b.get(r["o"], 0)
            w = "faux" if ka != r["o"] and kb != r["o"] else "chr" if pb > pa + .02 else "ref" if pa > pb + .02 else "eq"
            L_.append({"c": r["c"], "t": r["t"], "s": r["src"], "a": [ka, round(a[ka] * 100), round(pa * 100)],
                       "b": [kb, round(b[kb] * 100), round(pb * 100)] if r.get("chr") else None, "o": r["o"], "w": w if r.get("chr") else None,
                       "r": [max(r["rc"], key=r["rc"].get), round(max(r["rc"].values()) * 100), round(r["rc"].get(r["o"], 0) * 100)] if r.get("rc") else None})
        out[hz] = L_
    return out


def by_top(fin):
    """« Quand on annonce X en premier, ça arrive combien de fois ? » par méthode et par horizon."""
    out = {}
    for mid, src, key in (("m1", "toi", "m1"), ("col", "auto", "col"), ("chr", None, "chr"), ("aff", None, "aff"), ("rc", None, "rc")):
        for hz in HZL:
            rows = [dict(r, aff=ref_of(r)) for r in fin if (ref_of(r) if key == "aff" else r.get(key)) and r["hz"] == hz and (src is None or r["src"] == src)]
            if not rows:
                continue
            g = {}
            for r in rows:
                d = r[key]
                top = max(d, key=d.get)
                x = g.setdefault(top, {"n": 0, "hit": 0, "p": 0.0, "o": {}})
                x["n"] += 1
                x["hit"] += 1 if r["o"] == top else 0
                x["p"] += d[top]
                x["o"][r["o"]] = x["o"].get(r["o"], 0) + 1
            out.setdefault(mid, {})[hz] = {k: {"n": v["n"], "hit": v["hit"], "ci": wilson(v["hit"], v["n"]), "p": round(v["p"] / v["n"], 3), "o": v["o"]}
                                          for k, v in sorted(g.items(), key=lambda kv: -kv[1]["n"])}
    return out


def duel_chr(fin):
    """Méthode affichée (1 pour tes figées, collecteur pour les siennes) contre Chronos, cas par cas : qui donnait le plus
    de chances à ce qui est arrivé ? Et un mélange 50/50 des deux, en challenger."""
    out = {}
    for src, key, name in (("toi", "m1", "Méthode 1"), ("auto", "col", "Collecteur")):
        R_ = [r for r in fin if r["src"] == src and r.get(key) and r.get("chr")]
        if not R_:
            continue
        d = {"name": name, "n": len(R_), "chr": 0, "ref": 0, "eq": 0, "byhz": {}}
        for r in R_:
            a, b = r[key].get(r["o"], 0), r["chr"].get(r["o"], 0)
            w = "chr" if b > a + .02 else "ref" if a > b + .02 else "eq"
            d[w] += 1
            h = d["byhz"].setdefault(r["hz"], {"n": 0, "chr": 0, "ref": 0, "eq": 0})
            h["n"] += 1
            h[w] += 1
        mix = [{k: (r[key][k] + r["chr"][k]) / 2 for k in K5} for r in R_]
        d["mix"] = {"n": len(R_), "hit": sum(1 for m, r in zip(mix, R_) if max(m, key=m.get) == r["o"]),
                    "brier": round(sum(bri(m, r["o"]) for m, r in zip(mix, R_)) / len(R_), 4)}
        if len(R_) >= 10:
            import calib
            d["mix"]["vs"] = calib.paired([bri(r[key], r["o"]) for r in R_], [bri(m, r["o"]) for m, r in zip(mix, R_)])
        out[key] = d
    return out


def compare_methods(fin):
    """Toutes les méthodes notées sur les mêmes verdicts. Une méthode n'est proposée que si elle fait mieux que la
    méthode 1 sur les mêmes cas, avec un intervalle de confiance entièrement du bon côté (et assez de cas)."""
    import calib
    man = sorted([r for r in fin if r["src"] == "toi"], key=lambda r: r["t"])
    auto = sorted([r for r in fin if r["src"] == "auto"], key=lambda r: r["t"])
    for r in man:
        r["m1"] = r["pr"]
    for r in auto:
        r["col"] = r["pr"]
    out = []
    for mid, name, rows, key in (("m1", "Méthode 1", man, "m1"), ("m2", "Méthode 2 (FinTwitBERT)", man, "m2"),
                                 ("chr", "Chronos", man + auto, "chr"), ("col", "Collecteur (sans réseaux)", auto, "col")):
        st = mstats(rows, key)
        st.update(id=mid, name=name)
        if mid in ("m2", "chr"):
            P = [r for r in man if r.get(key) and r.get("m1")]
            if len(P) >= 10:
                st["vs"] = calib.paired([bri(r["m1"], r["o"]) for r in P], [bri(r[key], r["o"]) for r in P])
        out.append(st)
    # correction Venn-ABERS de la méthode 1, apprise sur les plus anciens, testée sur les plus récents
    cal = None
    pairs = [(r["m1"][k], 1 if r["o"] == k else 0) for r in man for k in K5]
    if len(man) >= 60:
        t = calib.split_test([a for a, _ in pairs], [b for _, b in pairs])
        if t:
            cal = dict(t, entries=len(man))
            if t["better"] and len(man) >= 300:
                cal["map"], cal["how"] = calib.va_fit([a for a, _ in pairs], [b for _, b in pairs])
    if cal:
        # notes ramenées à l'échelle des autres méthodes (somme sur les 5 issues = 5 fois la moyenne par issue)
        out.append({"id": "cal", "name": "Méthode 1 corrigée (Venn-ABERS)", "n": len(man), "brier_test": round(5 * cal["brier_cal"], 4),
                    "brier_ref": round(5 * cal["brier_raw"], 4), "vs": {"n": (cal.get("n_test") or 0) // 5, "diff": round(5 * (cal["brier_cal"] - cal["brier_raw"]), 4),
                                                                      "ci": [round(5 * x, 4) for x in (cal.get("ci") or [0, 0])], "better": bool(cal.get("map"))}})
    best, propose = 0.0, None
    for m in [m for m in out if m["id"] in ("m2", "chr", "cal")]:
        v = m.get("vs") or {}
        need = 300 if m["id"] == "cal" else 100
        if v.get("better") and (m["id"] == "cal" or v.get("n", 0) >= need) and (v.get("diff") or 0) < best:
            best, propose = v["diff"], m["id"]
    return out, (cal if cal and cal.get("map") else None), propose


def norm_dist(d):
    if not isinstance(d, dict):
        return None
    pr = {k: max(0.0, float(d.get(k) or 0)) for k in K5}
    t = sum(pr.values())
    return {k: v / t for k, v in pr.items()} if t > 0 else None


def norm_manual(r):
    sc = r.get("scen") or {}
    full = norm_dist(sc.get("full"))
    alt = r.get("alt") or {}
    base = norm_manual_L(r)
    base["pr"] = full or base["pr"]
    base["m2"] = norm_dist(alt.get("m2"))
    base["chr"] = norm_dist(alt.get("chr"))
    base["rc"] = norm_dist(alt.get("rc"))
    return base


def norm_manual_L(r):
    L = (r.get("scen") or {}).get("L") or []
    pr = {k: 0.0 for k in K5}
    for x in L:
        if x.get("k") in pr:
            pr[x["k"]] = float(x.get("pr") or 0) / 100
    miss = [k for k in K5 if pr[k] == 0]
    rest = max(0.0, 1 - sum(pr.values()))
    for k in miss:
        pr[k] = rest / len(miss) if miss else 0
    return {"id": r["id"], "src": "toi" if r.get("owner") != "collecteur" else "auto", "c": r["coin"], "t": r["at"], "end": r["end_t"], "px": r["px"], "up": r["up"], "dn": r["dn"],
            "rh": r.get("rh"), "sl": r.get("sl"), "pr": pr, "hz": r["hz"], "f": (r.get("scen") or {}).get("f") or {},
            "o": r.get("verdict"), "ctx": r.get("ctx")}


def main():
    F = json.load(open(FEED))
    L = json.load(open(LOG)) if os.path.exists(LOG) else {"log": []}
    log = L.get("log") or []
    try:
        alerts = (json.load(open(DST)).get("alerts") or []) if os.path.exists(DST) else []
    except Exception:
        alerts = []
    alerts = alerts + [a for a in (F.get("danger") or []) if isinstance(a, dict)]
    try:
        REG.extend((json.load(open(os.path.join(D, "ml_keep.json"))).get("reg_log")) or [])
    except Exception:
        pass
    errs = {}
    # projections figées à la main
    man = []
    try:
        man = sb_all("scen_freeze?owner=eq.analyserxxx&order=at.desc", 3000)
        man += sb_all("scen_freeze?owner=eq.collecteur&at=gt.%d&order=at.desc" % (NOW - 45 * 86400000), 8000)
    except Exception as ex:
        errs["supabase"] = str(ex)[:100]
    M0 = sorted([norm_manual(r) for r in man if r.get("up") is not None and r.get("dn") is not None], key=lambda e: e["t"])
    M, last = [], {}
    for e in M0:  # doublons (même actif, même horizon, figés à moins de 15 min d'écart) : on garde le premier
        k = (e["c"], e["hz"], e["src"])
        if k in last and e["t"] - last[k] < 15 * 60e3:
            continue
        last[k] = e["t"]
        M.append(e)
    solved = 0
    for e in M:
        if e["o"] or e["end"] > NOW - 5 * 60e3 or not budget(200):
            continue
        iv, ivms = IV.get(e["hz"], IV["3j"])
        try:
            o = outcome(e, candles(e["c"], iv, e["t"] - ivms, e["end"] + ivms), ivms)
            if o:
                e["o"] = o
                sb("PATCH", "scen_freeze?id=eq.%d" % e["id"], {"verdict": o, "verdict_at": NOW})
                solved += 1
        except Exception as ex:
            errs["m%s" % e["id"]] = str(ex)[:80]
    # journal automatique
    A = []
    for r in log:
        # depuis le 3 déc., les figées automatiques fin de journée / 3 jours vont dans Supabase : on ne compte plus le journal après cette date (pas de doublon)
        if "o" not in r or r.get("t", 0) >= SWITCH:
            continue
        A.append(r)
    try:
        CL = json.load(open(os.path.join(D, "ml_keep.json"))).get("chr_log") or {}
    except Exception:
        CL = {}
    allr = [dict(r, src="auto", hz=HZ_AUTO.get(r.get("hz"), r.get("hz")),
                 chr=norm_dist(r.get("pr_c") or CL.get("%s|%s|%s" % (r.get("c"), r.get("t"), r.get("hz_raw", r.get("hz")))))) for r in A] + [e for e in M if e["o"]]
    fin = [r for r in allr if r.get("o") and r["o"] != "amb"]
    # contexte des ratés (calculé une fois, gardé)
    ctx_new = 0
    for r in fin:
        top = max(r["pr"], key=r["pr"].get)
        if top == r["o"] or r.get("ctx") or not budget(240):
            continue
        try:
            r["ctx"] = context(r, F, alerts)
            ctx_new += 1
            if r.get("id") is not None:  # figée (à la main ou par le collecteur) : explication gardée dans la table
                sb("PATCH", "scen_freeze?id=eq.%d" % r["id"], {"ctx": r["ctx"]})
            else:
                for x in log:
                    if x["c"] == r["c"] and x["t"] == r["t"] and HZ_AUTO.get(x.get("hz"), x.get("hz")) == r["hz"]:
                        x["ctx"] = r["ctx"]
        except Exception as ex:
            errs["ctx"] = str(ex)[:80]
    json.dump({"log": log}, open(LOG, "w"), ensure_ascii=False, separators=(",", ":"))
    # résumé
    n = len(fin)
    hit = sum(1 for r in fin if max(r["pr"], key=r["pr"].get) == r["o"])
    br = [sum((r["pr"].get(k, 0) - (1 if r["o"] == k else 0)) ** 2 for k in K5) for r in fin]
    freq = {k: (sum(1 for r in fin if r["o"] == k) / n if n else 0) for k in K5}
    br0 = [sum((freq[k] - (1 if r["o"] == k else 0)) ** 2 for k in K5) for r in fin]
    B = [(.05, .15), (.15, .25), (.25, .35), (.35, .45), (.45, 1.01)]
    buckets = []
    for lo, hi in B:
        pts = [(r["pr"][k], 1 if r["o"] == k else 0) for r in fin for k in K5 if lo <= r["pr"].get(k, 0) < hi]
        buckets.append({"lo": lo, "hi": min(hi, 1), "n": len(pts), "exp": round(sum(p for p, _ in pts) / len(pts), 3) if pts else None,
                        "obs": round(sum(o for _, o in pts) / len(pts), 3) if pts else None})
    byhz = {}
    for h in ("1h", "eod", "3j"):
        R = [r for r in fin if r["hz"] == h]
        byhz[h] = {"n": len(R), "hit": sum(1 for r in R if max(r["pr"], key=r["pr"].get) == r["o"])}
    fac = []
    for k, w in W.items():
        ok = tot = 0
        for r in fin:
            v = (r.get("f") or {}).get(k)
            od = direction(r["o"])
            if v is None or abs(v) < .3 or od not in ("up", "dn"):
                continue
            tot += 1
            ok += 1 if ((w * v > 0) == (od == "up")) else 0
        fac.append({"k": k, "ok": ok, "n": tot})
    tags = {}
    misses = []
    for r in sorted(fin, key=lambda r: -r["end"]):
        top = max(r["pr"], key=r["pr"].get)
        if top == r["o"]:
            continue
        tg = (r.get("ctx") or {}).get("tag") or "none"
        tags[tg] = tags.get(tg, 0) + 1
        if len(misses) < 15:
            misses.append({"c": r["c"], "hz": r["hz"], "t": r["t"], "src": r["src"], "top": top, "topP": round(r["pr"][top] * 100),
                           "o": r["o"], "oP": round(r["pr"].get(r["o"], 0) * 100), "tag": tg, "txt": (r.get("ctx") or {}).get("txt") or ""})
    assets = {}
    for r in fin:
        a = assets.setdefault(r["c"], {"c": r["c"], "n": 0, "hit": 0})
        a["n"] += 1
        a["hit"] += 1 if max(r["pr"], key=r["pr"].get) == r["o"] else 0
    methods, cal, propose = compare_methods(fin)
    tops = by_top(fin)
    duel = duel_chr(fin)
    mhz, prop_hz = methods_hz(fin)
    cas = cases(fin)
    pend_auto = sum(1 for r in log if "o" not in r)
    pend_man = sum(1 for e in M if not e["o"])
    out = {"at": NOW, "n": n, "hit": hit, "ci": wilson(hit, n), "brier": round(sum(br) / n, 3) if n else None,
           "brier0": round(sum(br0) / n, 3) if n else None, "buckets": buckets, "byhz": byhz, "fac": fac, "tags": tags,
           "misses": misses, "assets": sorted(assets.values(), key=lambda a: -a["n"])[:60],
           "man": {"n": sum(1 for r in fin if r["src"] == "toi"), "pend": pend_man}, "pend": pend_auto + pend_man,
           "solved": solved, "ctx_new": ctx_new, "errors": errs, "methods": methods, "cal": cal, "propose": propose, "tops": tops, "duel": duel, "mhz": mhz, "prop_hz": prop_hz, "cases": cas,
           "note": "Mesure seulement : aucune règle n'est modifiée. Les explications des ratés sont des coïncidences, pas des preuves."}
    F = json.load(open(FEED))
    F["proba"] = out
    try:
        F["recale"] = json.load(open(os.path.join(D, "recale.json")))
    except Exception:
        pass
    json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
    print("probabilités : %d verdicts, %d justes, %d tranchés à la main ce passage, %d explications" % (n, hit, solved, ctx_new))


if __name__ == "__main__":
    main()
