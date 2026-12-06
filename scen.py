"""Scénarios du graphique : journal et mesure de justesse (mode mesure, ne change aucune règle).

Chaque jour, pour chaque actif et deux horizons (fin de journée, 3 jours), on note les probabilités
que le graphique affiche (même formule que la page, sans l'avis des réseaux qui n'existe que dans
le navigateur). Quand l'horizon est passé, on regarde ce qui s'est réellement produit sur les bougies
1 h d'Hyperliquid et on mesure la justesse :
- par tranche de probabilité annoncée : combien de fois c'est arrivé (avec intervalle de confiance),
- score de Brier comparé à une référence naïve (fréquences observées), avec intervalle par rééchantillonnage.
Sortie : feed["scen_cal"] et data/scen_log.json.
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, math, os, random, time, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FEED, LOG = os.path.join(D, "feed.json"), os.path.join(D, "scen_log.json")
NOW = int(time.time() * 1000)
KEEP_D = 90
K5 = ("rej", "bo", "bnc", "bd", "rng")
UA = {"User-Agent": "perps-collector"}


def clamp(v, a, b):
    return max(a, min(b, v))


def Phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def sigm(x):
    return 1 / (1 + math.exp(-x))


def factors(P, danger, coin):
    x = P.get("x") or {}
    tf = x.get("tf") or {}
    tr = w = 0.0
    for k, q in (("1h", .15), ("4h", .35), ("1j", .35), ("1s", .15)):
        if tf.get(k) is not None:
            tr += q * tf[k]
            w += q
    trend = tr / w if w else 0.0
    rsi = (x.get("rsi") or {}).get("4h")
    mom = clamp((rsi - 50) / 25, -1, 1) if rsi is not None else 0.0
    fund = x.get("fund")
    crowd = clamp(fund / 30, -1, 1) if isinstance(fund, (int, float)) else 0.0
    bk = x.get("book")
    book = clamp((bk - 1) * 2, -1, 1) if isinstance(bk, (int, float)) else 0.0
    news = 0.0
    for d in danger or []:
        if d and d.get("coin") == coin and d.get("active") and NOW - (d.get("last") or d.get("first") or 0) < 24 * 3600e3:
            news = clamp(news + (d.get("dir") or -1), -1, 1)
    return dict(trend=trend, mom=mom, crowd=crowd, sent=0.0, book=book, news=news)


def levels(P, px, a4):
    L = (P.get("x") or {}).get("lv") or {}

    def band(b):
        return {"lo": min(b), "hi": max(b), "p": (b[0] + b[1]) / 2}

    def cnt(p, arr):
        for q in arr or []:
            if abs(q[0] / p - 1) < .006:
                return q[1]
        return None
    S = [band(b) for b in P.get("sup") or [] if (b[0] + b[1]) / 2 < px]
    R = [band(b) for b in P.get("res") or [] if (b[0] + b[1]) / 2 > px]
    for q in L.get("sup") or []:
        if q[0] < px and not any(abs(b["p"] / q[0] - 1) < .006 for b in S):
            S.append({"lo": q[0] - a4 * .1, "hi": q[0] + a4 * .1, "p": q[0]})
    for q in L.get("res") or []:
        if q[0] > px and not any(abs(b["p"] / q[0] - 1) < .006 for b in R):
            R.append({"lo": q[0] - a4 * .1, "hi": q[0] + a4 * .1, "p": q[0]})
    S.sort(key=lambda b: -b["p"])
    R.sort(key=lambda b: b["p"])
    for b in S:
        b["n"] = cnt(b["p"], L.get("sup"))
    for b in R:
        b["n"] = cnt(b["p"], L.get("res"))
    return S, R


def hold(b, kind, P, f):
    h = .5
    ob = P.get("obst")
    if ob and ob.get("hold") is not None and ob.get("p") and abs(ob["p"] / b["p"] - 1) < .012:
        h = ob["hold"] / 100
    elif b.get("n") is not None:
        h = .5 + (.05 if b["n"] <= 2 else -.05 if b["n"] >= 5 else 0)
    sg = 1 if kind == "sup" else -1
    h += sg * (.07 * f["trend"] + .03 * f["mom"] - .05 * f["crowd"] + .03 * f["sent"] + .06 * f["news"] + .02 * f["book"])
    return clamp(h, .15, .85)


def build(P, coin, danger, now, end):
    px = P.get("px")
    if not px:
        return None
    a4 = P.get("atr4h") or px * .01
    H = (end - now) / 3600e3
    sig = a4 * math.sqrt(H / 4)
    et = P.get("earn_t")
    if isinstance(et, (int, float)) and now < et < end:
        sig *= 1.3
    f = factors(P, danger, coin)
    S, R = levels(P, px, a4)
    S1, R1 = (S[0] if S else None), (R[0] if R else None)
    up = R1["lo"] if R1 else px + 1.3 * sig
    dn = S1["hi"] if S1 else px - 1.3 * sig
    dR, dS = max(up - px, a4 * .05), max(px - dn, a4 * .05)
    pR = clamp(2 * (1 - Phi(dR / sig)), .02, .97)
    pS = clamp(2 * (1 - Phi(dS / sig)), .02, .97)
    none = clamp((1 - pR) * (1 - pS), .03, .9)
    pu = clamp(sigm(1.2 * f["trend"] + .5 * f["mom"] + .3 * f["sent"] + .6 * f["news"] + .2 * f["book"] - .3 * f["crowd"]), .2, .8)
    share = pu * pR / (pu * pR + (1 - pu) * pS)
    U, Dn = (1 - none) * share, (1 - none) * (1 - share)
    pr = {k: 0.0 for k in K5}
    if R1:
        h = hold(R1, "res", P, f)
        pr["rej"], pr["bo"] = U * h, U * (1 - h)
    else:
        pr["bo"] = U
    if S1:
        h = hold(S1, "sup", P, f)
        pr["bnc"], pr["bd"] = Dn * h, Dn * (1 - h)
    else:
        pr["bd"] = Dn
    pr["rng"] = none
    tot = sum(pr.values()) or 1
    pr = {k: round(v / tot, 3) for k, v in pr.items()}
    return {"c": coin, "t": now, "end": end, "px": px, "up": round(up, 6), "dn": round(dn, 6),
            "rh": round(R1["hi"], 6) if R1 else None, "sl": round(S1["lo"], 6) if S1 else None, "pr": pr, "sig": round(sig, 6),
            "f": {k: round(v, 3) for k, v in f.items()} | {"dR": round(dR / sig, 3), "dS": round(dS / sig, 3)}}



# ---------------- challenger : volatilité GARCH(1,1) (bibliothèque arch, installée seulement le jour où l'on note)
_ARCH = None
_FIT = {}


def arch_mod():
    global _ARCH
    if _ARCH is None:
        try:
            import arch  # noqa
            _ARCH = arch
        except Exception:
            import subprocess, sys
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "arch"], timeout=240)
            try:
                import arch  # noqa
                _ARCH = arch
            except Exception:
                _ARCH = False
    return _ARCH


def sig_garch(coin, px, hours):
    """Écart type attendu du prix sur l'horizon, selon un GARCH(1,1) ajusté sur 30 jours de bougies 1 h."""
    A = arch_mod()
    if not A:
        return None
    try:
        res = _FIT.get(coin)
        if res is None:
            cs = candles(coin, NOW - 30 * 86400e3, NOW)
            cl = [k[4] for k in cs if k[4] > 0]
            if len(cl) < 300:
                _FIT[coin] = False
                return None
            r = [100 * math.log(cl[i] / cl[i - 1]) for i in range(1, len(cl))]
            res = A.arch_model(r, vol="GARCH", p=1, q=1, mean="Zero", rescale=False).fit(disp="off", show_warning=False)
            _FIT[coin] = res
            time.sleep(0.2)
        if not res:
            return None
        h = max(1, int(round(hours)))
        v = res.forecast(horizon=h, reindex=False).variance.values[-1]
        return round(px * math.sqrt(float(sum(v))) / 100, 6)
    except Exception:
        return None

def end_of(hz, now):
    if hz == "3 jours":
        return now + 72 * 3600e3
    p = datetime.fromtimestamp(now / 1000, PARIS)
    e = p.replace(hour=22, minute=0, second=0, microsecond=0)
    if e - p < timedelta(hours=1):
        e += timedelta(days=1)
    return int(e.timestamp() * 1000)


def candles(coin, a, b):
    body = json.dumps({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1h", "startTime": int(a), "endTime": int(b)}}).encode()
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=body, headers={**UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        d = json.loads(r.read())
    return [(int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])) for k in d]


def outcome(e, cs):
    cs = [k for k in cs if k[0] + 3600e3 > e["t"] and k[0] < e["end"]]
    if len(cs) < 2:
        return None
    for k in cs:
        hu, hd = k[2] >= e["up"], k[3] <= e["dn"]
        if hu and hd:
            return "amb"
        if hu or hd:
            last = cs[-1][4]
            if hu:
                return "bo" if e["rh"] is None or last > e["rh"] else "rej"
            return "bd" if e["sl"] is None or last < e["sl"] else "bnc"
    return "rng"


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def brier(rows, base):
    return sum(sum((r["pr"].get(k, 0) - (1 if r["o"] == k else 0)) ** 2 for k in K5) for r in rows) / len(rows), \
        sum(sum((base[k] - (1 if r["o"] == k else 0)) ** 2 for k in K5) for r in rows) / len(rows)


def calib(log):
    res = [r for r in log if r.get("o") in K5]
    amb = sum(1 for r in log if r.get("o") == "amb")
    out = {"at": NOW, "n": len(res), "amb": amb, "min": 50,
           "note": "Mesure faite sans l'avis des réseaux (calculé seulement dans le navigateur). Les fenêtres de 3 jours se chevauchent : l'intervalle est un peu optimiste."}
    if not res:
        return out
    base = {k: sum(1 for r in res if r["o"] == k) / len(res) for k in K5}
    b, b0 = brier(res, base)
    out["freq"] = {k: round(v, 3) for k, v in base.items()}
    out["brier"], out["brier_ref"] = round(b, 4), round(b0, 4)
    rnd = random.Random(7)
    sk = []
    for _ in range(300):
        s = [res[rnd.randrange(len(res))] for _ in res]
        bb, bb0 = brier(s, base)
        sk.append(1 - bb / bb0 if bb0 else 0)
    sk.sort()
    out["skill"] = round(1 - b / b0, 3) if b0 else None
    out["skill_ci"] = [round(sk[int(.025 * len(sk))], 3), round(sk[int(.975 * len(sk)) - 1], 3)]
    out["verdict"] = "indéterminé" if len(res) < out["min"] else ("mieux que la référence" if out["skill_ci"][0] > 0 else "moins bien que la référence" if out["skill_ci"][1] < 0 else "indéterminé")
    B = []
    for lo in range(0, 100, 20):
        pairs = [(r["pr"].get(k, 0), r["o"] == k) for r in res for k in K5 if lo / 100 <= r["pr"].get(k, 0) < (lo + 20) / 100 or (lo == 80 and r["pr"].get(k, 0) == 1)]
        n = len(pairs)
        hit = sum(1 for p, h in pairs if h)
        B.append({"lo": lo, "hi": lo + 20, "n": n, "annonce": round(sum(p for p, _ in pairs) / n, 3) if n else None,
                  "arrive": round(hit / n, 3) if n else None, "ci": wilson(hit, n)})
    out["buckets"] = B
    out["range"] = rng(log)
    try:
        out["river"] = river_test(log)
    except Exception as e:
        out["river"] = {"erreur": str(e)[:100]}
    return out


def river_test(log):
    """Auto-apprentissage en challenger (bibliothèque river) : un modèle apprend, annonce après annonce et dans l'ordre du
    temps, si le prix touche d'abord le haut ou le bas, à partir des mêmes facteurs que le moteur. On compare sa justesse
    à celle du moteur sur les mêmes cas (prédire puis apprendre : il ne voit jamais la réponse avant de prédire).
    Un détecteur de dérive (ADWIN) signale quand le marché change de comportement. Rien n'est remplacé en production."""
    try:
        from river import compose, linear_model, preprocessing, drift, optim
    except Exception:
        import subprocess, sys
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "river"], timeout=240)
        from river import compose, linear_model, preprocessing, drift, optim
    R = sorted([r for r in log if r.get("o") in ("bo", "rej", "bnc", "bd") and r.get("f")], key=lambda r: r["end"])
    m = compose.Pipeline(preprocessing.StandardScaler(), linear_model.LogisticRegression(optimizer=optim.SGD(.05)))
    ad = drift.ADWIN()
    ll_e = ll_r = 0.0
    ok_e = ok_r = 0
    drifts = []
    for r in R:
        x = {k: float(v) for k, v in r["f"].items() if isinstance(v, (int, float))}
        y = r["o"] in ("bo", "rej")
        pe = (r["pr"].get("bo", 0) + r["pr"].get("rej", 0)) / max(1e-6, 1 - r["pr"].get("rng", 0))
        pe = min(.99, max(.01, pe))
        pr_ = m.predict_proba_one(x).get(True, .5)
        pr_ = min(.99, max(.01, pr_))
        ll_e += -math.log(pe if y else 1 - pe)
        ll_r += -math.log(pr_ if y else 1 - pr_)
        ok_e += (pe >= .5) == y
        ok_r += (pr_ >= .5) == y
        ad.update(int((pr_ >= .5) != y))
        if ad.drift_detected:
            drifts.append(r["end"])
        m.learn_one(x, y)
    n = len(R)
    if not n:
        return {"n": 0}
    lr = m["LogisticRegression"]
    w = {k: round(float(v), 3) for k, v in lr.weights.items()}
    return {"n": n, "acc_moteur": round(ok_e / n, 3), "acc_river": round(ok_r / n, 3), "ci_moteur": wilson(ok_e, n), "ci_river": wilson(ok_r, n),
            "logloss_moteur": round(ll_e / n, 4), "logloss_river": round(ll_r / n, 4), "poids": w, "derives": len(drifts), "derniere_derive": drifts[-1] if drifts else None,
            "verdict": "indéterminé" if n < 100 else ("river meilleur" if ll_r < ll_e * .97 else "moteur meilleur ou égal")}


def rng(log):
    """Challenger « fourchette » : part des cas où le prix final reste dans ±1 écart type (cible 68 %),
    pour la formule actuelle (ATR) et pour GARCH ; plus le multiplicateur qui donnerait 80 % (méthode conforme)."""
    R = [r for r in log if r.get("close") and r.get("sig")]
    o = {"n": len(R), "cible": .68}
    for key, name in (("sig", "atr"), ("sig_g", "garch")):
        z = sorted(abs(r["close"] - r["px"]) / r[key] for r in R if r.get(key))
        if not z:
            continue
        k = sum(1 for x in z if x <= 1)
        o[name] = {"n": len(z), "dans_1": round(k / len(z), 3), "ci": wilson(k, len(z)), "k80": round(z[min(len(z) - 1, int(math.ceil(.8 * (len(z) + 1))) - 1)], 2)}
    return o


def main():
    F = json.load(open(FEED))
    by = ((F.get("proj") or {}).get("by")) or {}
    danger = F.get("danger") or []
    L = json.load(open(LOG)) if os.path.exists(LOG) else {"log": []}
    log = [r for r in L.get("log") or [] if NOW - r["t"] < KEEP_D * 86400e3]
    p = datetime.fromtimestamp(NOW / 1000, PARIS)
    day = p.strftime("%Y-%m-%d")
    have = {(r["c"], r["hz"], r["day"]) for r in log}
    added = 0
    if p.weekday() < 5 and 9 <= p.hour < 21:
        for c, P in by.items():
            for hz in ("fin de journée", "3 jours"):
                if (c, hz, day) in have:
                    continue
                try:
                    e = build(P, c, danger, NOW, end_of(hz, NOW))
                except Exception:
                    e = None
                if e:
                    e.update(hz=hz, day=day)
                    try:
                        if not os.environ.get("SCEN_NO_GARCH"):
                            e["sig_g"] = sig_garch(c, e["px"], (e["end"] - NOW) / 3600e3)
                    except Exception:
                        pass
                    log.append(e)
                    added += 1
    # résolution des horizons échus
    todo = {}
    for r in log:
        if "o" not in r and r["end"] < NOW - 3600e3:
            todo.setdefault(r["c"], []).append(r)
    solved, errs = 0, {}
    for c, rs in list(todo.items())[:60]:
        try:
            cs = candles(c, min(r["t"] for r in rs) - 3600e3, max(r["end"] for r in rs) + 3600e3)
            for r in rs:
                o = outcome(r, cs)
                if o:
                    r["o"] = o
                    ins = [k for k in cs if k[0] < r["end"]]
                    if ins:
                        r["close"] = ins[-1][4]
                    solved += 1
            time.sleep(0.25)
        except Exception as ex:
            errs[c] = str(ex)[:80]
    L = {"log": log}
    json.dump(L, open(LOG, "w"), ensure_ascii=False, separators=(",", ":"))
    cal = calib(log)
    cal.update(added=added, solved=solved, pending=sum(1 for r in log if "o" not in r), errors=errs)
    F = json.load(open(FEED))
    F["scen_cal"] = cal
    json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
    print("scénarios : +%d notés, %d vérifiés, %d mesurés au total" % (added, solved, cal["n"]))


if __name__ == "__main__":
    main()


# ---------------- Méthode recalée (rejeu de 7 mois, paramètres dans data/recale.json) ----------------
def _sg(x):
    return 1 / (1 + math.exp(-x))


def build_rc(P, coin, danger, now, end, hz, prm=None):
    """Mêmes niveaux et facteurs que build(), avec les réglages mesurés au rejeu : agitation réduite pour toucher un
    niveau, côté appris (la tendance n'y joue presque pas), tenue réelle des niveaux. Retourne {issue: probabilité}."""
    if prm is None:
        try:
            prm = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "recale.json")))
        except Exception:
            return None
    q = (prm.get("hz") or {}).get(hz)
    e = build(P, coin, danger, now, end)
    if not q or not e:
        return None
    px = e["px"]
    a4 = P.get("atr4h") or px * .01
    S, R = levels(P, px, a4)
    S1, R1 = (S[0] if S else None), (R[0] if R else None)
    f, k = e["f"], q["k"]
    pR = clamp(2 * (1 - Phi(f["dR"] / k)), .02, .97)
    pS = clamp(2 * (1 - Phi(f["dS"] / k)), .02, .97)
    none = clamp((1 - pR) * (1 - pS), .01, .97)
    s = q["side"]
    sh = _sg(s[0] + s[1] * math.log(pR / pS) + s[2] * f["trend"] + s[3] * f["mom"] + s[4] * f["crowd"])
    U, Dn = (1 - none) * sh, (1 - none) * (1 - sh)

    def hold_(b, side):
        if not b:
            return 0.0
        w = q["hR" if side == "R" else "hS"]
        g = 1 if side == "S" else -1
        n = b.get("n")
        x = [g * f["trend"], g * f["mom"], g * f["crowd"], 1 if n is None else 0, min(n or 0, 8), (b["hi"] - b["lo"]) / e["sig"]]
        return _sg(w[0] + sum(a * v for a, v in zip(w[1:], x)))
    hR, hS = hold_(R1, "R"), hold_(S1, "S")
    pr = {"rej": U * hR, "bo": U * (1 - hR), "bnc": Dn * hS, "bd": Dn * (1 - hS), "rng": none}
    t = sum(pr.values()) or 1
    return {kk: round(v / t, 3) for kk, v in pr.items()}
