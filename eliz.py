"""Stratégie EliZ en test fictif en direct (demande de Luc, 3 déc. 2026). Aucun ordre réel : seulement des positions fictives notées.
Règle (version 4B de la recherche) : un niveau parmi range du lundi, plus haut/bas de la semaine précédente, ouverture du mois,
plus haut/bas du mois précédent, ouverture de l'année, chiffre rond ; une bougie 1 h passe au-delà pour la première fois depuis 24 h
(balayage), puis une bougie 1 h clôture de nouveau de l'autre côté dans les 6 h (reprise) : entrée fictive à cette clôture.
Stop : extrême du balayage ± 0,1 ATR (24 h). Risque accepté 0,25 % à 3 %. 50 % au niveau suivant (au moins 1 R), stop au point mort,
reste au niveau d'après (plafond 5 R), sortie forcée après 72 h. Une position à la fois par marché. Résultats en R, frais de 0,13 % aller-retour déduits.
Backtest BTC 2018-2026 : −0,26 R par trade en moyenne (le déclencheur seul perd) ; ce suivi sert à mesurer en direct, pas à trader.
Lit data/eliz_state.json, écrit data/eliz.json (pour le dashboard) et data/eliz_state.json. Tourne au plus une fois par heure."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, math, datetime as dt
import trader

ST, OUT = "data/eliz_state.json", "data/eliz.json"
NOW = int(time.time() * 1000)
FEE = 0.0013
try:
    S = json.load(open(ST))
except Exception:
    S = {}
S.setdefault("open", {})
S.setdefault("closed", [])
S.setdefault("d1", {})
S.setdefault("seen", {})
if NOW - S.get("last", 0) < 55 * 60000:
    print("eliz : moins d'une heure depuis le dernier passage, rien à faire")
    raise SystemExit(0)


def hl(fn, *a, gap=1.5):
    for k in range(2):
        try:
            r = fn(*a)
            time.sleep(gap)
            return r
        except Exception:
            time.sleep(5)
    return None


try:
    UNI = list((json.load(open("data/feed.json")).get("proj") or {}).get("by", {}).keys())[:50]
except Exception:
    UNI = []
if not UNI:
    UNI = trader.CRYPTO_MAJ + ["xyz:" + s for s in trader.STOCKS + trader.OTHERS]


def rstep(p):
    return 10 ** (math.floor(math.log10(p)) - 1) if p > 0 else 1


def levels(d1, h1, t_ms):
    """Niveaux connus à l'instant t_ms (bougies journalières terminées + lundi en cours)."""
    day = t_ms // 86400000
    date = dt.date(1970, 1, 1) + dt.timedelta(days=int(day))
    wd = date.weekday()
    D = {k["t"] // 86400000: k for k in d1 if k["t"] // 86400000 < day}
    L = []
    mon = day - wd
    if wd >= 1:
        mh = [k for k in h1 if mon * 86400000 <= k["t"] < (mon + 1) * 86400000]
        if len(mh) >= 20:
            L += [max(k["h"] for k in mh), min(k["l"] for k in mh)]
    pw = [D[x] for x in range(mon - 7, mon) if x in D]
    if pw:
        L += [max(k["h"] for k in pw), min(k["l"] for k in pw)]
    m0 = (dt.date(date.year, date.month, 1) - dt.date(1970, 1, 1)).days
    if m0 in D:
        L.append(D[m0]["o"])
    pmd = (date.replace(day=1) - dt.timedelta(days=1))
    pm0 = (pmd.replace(day=1) - dt.date(1970, 1, 1)).days
    pm = [D[x] for x in range(pm0, m0) if x in D]
    if pm:
        L += [max(k["h"] for k in pm), min(k["l"] for k in pm)]
    return L


def atr24(h1, j):
    tr = [max(h1[k]["h"], h1[k - 1]["c"]) - min(h1[k]["l"], h1[k - 1]["c"]) for k in range(max(1, j - 23), j + 1)]
    return sum(tr) / len(tr) if tr else 0


def manage(p, h1):
    """Avance une position ouverte avec les bougies 1 h terminées depuis sa dernière mise à jour."""
    s, e, risk = p["side"], p["e"], abs(p["e"] - p["sl0"])
    for k in h1:
        if k["t"] <= p["upd"] or k["t"] + 3600000 > NOW:
            continue
        p["upd"] = k["t"]
        hi, lo = k["h"], k["l"]
        hit_sl = lo <= p["sl"] if s > 0 else hi >= p["sl"]
        if hit_sl:
            p["R"] = round(p.get("Rp", 0) + (0.5 if p["half"] else 1) * s * (p["sl"] - e) / risk, 3)
            p["why"] = "point mort" if p["half"] else "stop"
            return True
        if not p["half"] and ((hi >= p["t1"]) if s > 0 else (lo <= p["t1"])):
            p["half"], p["Rp"], p["sl"] = True, round(0.5 * abs(p["t1"] - e) / risk, 3), e
        if p["half"] and ((hi >= p["t2"]) if s > 0 else (lo <= p["t2"])):
            p["R"] = round(p["Rp"] + 0.5 * abs(p["t2"] - e) / risk, 3)
            p["why"] = "cible 2"
            return True
        if k["t"] - p["t"] >= 72 * 3600000:
            p["R"] = round(p.get("Rp", 0) + (0.5 if p["half"] else 1) * s * (k["c"] - e) / risk, 3)
            p["why"] = "72 h"
            return True
    return False


new = 0
for c in UNI:
    try:
        dc = S["d1"].get(c)
        if not dc or NOW - dc.get("at", 0) > 6 * 3600000:
            d1 = hl(trader.candles, c, "1d", 70)
            if d1:
                S["d1"][c] = {"at": NOW, "k": [[k["t"], k["o"], k["h"], k["l"], k["c"]] for k in d1]}
        y = dt.datetime.fromtimestamp(NOW / 1000, dt.timezone.utc).year
        yo = S.setdefault("yo", {}).get(c)
        if not yo or yo.get("y") != y:
            t0 = int(dt.datetime(y, 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
            r = hl(trader.post, {"type": "candleSnapshot", "req": {"coin": c, "interval": "1d", "startTime": t0, "endTime": t0 + 3 * 86400000}})
            S["yo"][c] = {"y": y, "o": float(r[0]["o"]) if r and int(r[0]["t"]) < t0 + 86400000 else None}
        d1 = [{"t": x[0], "o": x[1], "h": x[2], "l": x[3], "c": x[4]} for x in (S["d1"].get(c) or {}).get("k", [])]
        h1 = hl(trader.candles, c, "1h", 9)
        if not h1 or len(h1) < 60 or len(d1) < 30:
            continue
        h1 = [k for k in h1 if k["t"] + 3600000 <= NOW]          # bougies terminées seulement
        # 1) positions ouvertes
        p = S["open"].get(c)
        if p and manage(p, h1):
            p["net"] = round(p["R"] - FEE / (abs(p["e"] - p["sl0"]) / p["e"]), 3)
            p["end"] = NOW
            S["closed"].append(p)
            del S["open"][c]
            p = None
        if p:
            continue
        # 2) nouveau déclencheur : reprise sur la DERNIÈRE bougie terminée, balayage dans les 6 h qui précèdent
        j = len(h1) - 1
        e = h1[j]["c"]
        L = levels(d1, h1, h1[j]["t"])
        if (S.get("yo", {}).get(c) or {}).get("o"):
            L.append(S["yo"][c]["o"])
        stp = rstep(e)
        L += [k * stp for k in range(int(e * 0.9 // stp), int(e * 1.1 // stp) + 2)]
        L = sorted(set(round(x, 8) for x in L))
        done = False
        for side in (1, -1):
            for Lv in L:
                for i in range(max(25, j - 6), j + 1):
                    sw = (h1[i]["l"] < Lv < h1[i - 1]["l"]) if side > 0 else (h1[i]["h"] > Lv > h1[i - 1]["h"])
                    if not sw:
                        continue
                    first = all(k["l"] > Lv * 1.0005 for k in h1[i - 24:i]) if side > 0 else all(k["h"] < Lv * 0.9995 for k in h1[i - 24:i])
                    if not first:
                        continue
                    # la reprise doit être la première clôture de l'autre côté, et sur la dernière bougie
                    rec = [m for m in range(i, j + 1) if (h1[m]["c"] > Lv if side > 0 else h1[m]["c"] < Lv)]
                    if not rec or rec[0] != j:
                        continue
                    ext = min(k["l"] for k in h1[i:j + 1]) if side > 0 else max(k["h"] for k in h1[i:j + 1])
                    sl = ext - side * 0.1 * atr24(h1, j)
                    risk = abs(e - sl)
                    if not 0.0025 <= risk / e <= 0.03:
                        continue
                    nxt = sorted([x for x in L if (x - e) * side > risk], key=lambda x: abs(x - e))
                    t1 = nxt[0] if nxt else e + side * risk
                    t2 = nxt[1] if len(nxt) > 1 else e + side * 2 * risk
                    t2 = e + side * min(abs(t2 - e), 5 * risk)
                    if abs(t2 - e) <= abs(t1 - e):
                        t2 = e + side * abs(t1 - e) * 1.5
                    sid = "%s:%d:%d" % (c, h1[j]["t"], side)
                    if sid in S["seen"]:
                        continue
                    S["seen"][sid] = NOW
                    S["open"][c] = {"id": sid, "c": c, "side": side, "lvl": Lv, "t": h1[j]["t"] + 3600000, "e": e, "sl0": sl, "sl": sl,
                                    "t1": t1, "t2": t2, "half": False, "upd": h1[j]["t"], "risk": round(risk / e * 100, 2)}
                    new += 1
                    done = True
                    break
                if done:
                    break
            if done:
                break
    except Exception as ex:
        print("eliz :", c, "erreur", str(ex)[:80])

S["last"] = NOW
S["seen"] = {k: v for k, v in S["seen"].items() if NOW - v < 10 * 86400000}
S["closed"] = S["closed"][-2000:]
cl = S["closed"]


def agg(L):
    if not L:
        return {"n": 0}
    v = [x["net"] for x in L]
    return {"n": len(v), "net": round(sum(v) / len(v), 3), "sum": round(sum(v), 2), "win": round(sum(1 for x in v if x > 0) / len(v), 3)}


cls = lambda c: "crypto" if ":" not in c else ("indice/matière" if c.split(":")[-1] in trader.NOT_STOCK else "action")
out = {"at": NOW, "since": S.setdefault("since", NOW), "open": list(S["open"].values()), "closed": cl[-200:], "all": agg(cl),
       "by_class": {k: agg([x for x in cl if cls(x["c"]) == k]) for k in ("crypto", "action", "indice/matière")},
       "by_side": {"long": agg([x for x in cl if x["side"] > 0]), "short": agg([x for x in cl if x["side"] < 0])},
       "backtest": {"btc_2018_2026": {"n": 1661, "net": -0.263, "par_semaine": 5.0}},
       "note": "Test fictif de la règle d'EliZ (balayage d'un niveau puis reprise en clôture 1 h). Le backtest perd en moyenne : ce suivi mesure, il ne conseille pas."}
json.dump(S, open(ST, "w"), separators=(",", ":"))
json.dump(out, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
print("eliz : %d marchés, %d nouvelles positions, %d ouvertes, %d terminées" % (len(UNI), new, len(S["open"]), len(cl)))
