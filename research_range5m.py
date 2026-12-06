"""Trader le couloir entre les niveaux auto 5 min (question de Luc, 3 déc.) — règles écrites AVANT de lancer.
Niveaux auto = même calcul que le tableau de bord (autoLevels) sur les 150 dernières bougies 5 min closes :
pivots (plus haut / plus bas de 3 bougies avant et 3 après), regroupés si écart ≤ 0,6 ATR 14, gardés s'ils ont au moins 2 points ;
S = le plus proche sous le prix, R = le plus proche au-dessus.
Couloir valable si largeur (R − S) ≥ 0,4 % du prix (≈ 3 fois les frais) et le prix entre S et R.
Ordres (une position à la fois par marché, niveaux recalculés à chaque bougie tant qu'aucune position n'est ouverte) :
 - achat à cours limité à S + 10 % de la largeur (rempli si le plus bas de la bougie suivante l'atteint) ; vente à R − 10 % ; stop à S − 25 %
 - vente à découvert symétrique depuis R (entrée R − 10 %, objectif S + 10 %, stop R + 25 %)
 - sortie forcée après 2 h ; si stop et objectif dans la même bougie, on compte le stop
Frais : 0,13 % aller-retour (prudent) et 0,07 % (ordres limites). Résultats en % du prix (sans levier).
Deux périodes : 1re et 2e moitié des ~17 jours ; détail pour xyz:GOOGL et pour les 10 marchés au couloir le plus large en moyenne."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, time, urllib.request, statistics as st

URL = "https://api.hyperliquid.xyz/info"
IV = 300000


def post(b):
    r = urllib.request.Request(URL, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=25))


def coins():
    out = []
    m = post({"type": "metaAndAssetCtxs"})
    out += sorted([(u["name"], float(c.get("dayNtlVlm") or 0)) for u, c in zip(m[0]["universe"], m[1]) if not u.get("isDelisted")], key=lambda x: -x[1])[:30]
    try:
        x = post({"type": "metaAndAssetCtxs", "dex": "xyz"})
        out += sorted([(u["name"], float(c.get("dayNtlVlm") or 0)) for u, c in zip(x[0]["universe"], x[1]) if not u.get("isDelisted")], key=lambda x: -x[1])[:50]
    except Exception as e:
        print("xyz", e)
    return [c for c, _ in out]


def atr(b, n=14):
    out, a = [], None
    for i in range(len(b)):
        tr = b[i][2] - b[i][3] if i == 0 else max(b[i][2] - b[i][3], abs(b[i][2] - b[i - 1][4]), abs(b[i][3] - b[i - 1][4]))
        a = tr if a is None else (a * (n - 1) + tr) / n
        out.append(a)
    return out


def levels(w, a, px):
    piv = []
    for i in range(3, len(w) - 3):
        if all(w[j][2] <= w[i][2] for j in range(i - 3, i + 4)):
            piv.append(w[i][2])
        if all(w[j][3] >= w[i][3] for j in range(i - 3, i + 4)):
            piv.append(w[i][3])
    piv.sort()
    cl = []
    for v in piv:
        if cl and v - cl[-1][0] / cl[-1][1] <= a * .6:
            cl[-1][0] += v; cl[-1][1] += 1
        else:
            cl.append([v, 1])
    lv = [z[0] / z[1] for z in cl if z[1] >= 2]
    s = [v for v in lv if v < px]; r = [v for v in lv if v > px]
    return (max(s) if s else None), (min(r) if r else None)


now = int(time.time() * 1000)
TR = []
WID = {}
for c in coins():
    try:
        d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "5m", "startTime": now - 5000 * IV, "endTime": now}})
    except Exception as e:
        print(c, e); continue
    b = [[int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])] for k in d][:-1]
    if len(b) < 1000:
        continue
    A = atr(b)
    j = 160
    wl = []
    while j < len(b) - 25:
        px = b[j][4]
        S, R = levels(b[j - 149:j + 1], A[j], px)
        if S is None or R is None or (R - S) / px < .004:
            j += 1; continue
        W = R - S
        wl.append(W / px)
        eL, eS = S + .1 * W, R - .1 * W
        fill = None
        x = b[j + 1]
        if x[3] <= eL:
            fill = ("long", eL, R - .1 * W, S - .25 * W)
        elif x[2] >= eS:
            fill = ("short", eS, S + .1 * W, R + .25 * W)
        if not fill:
            j += 1; continue
        side, en, tp, sl = fill
        out, k = None, j + 1
        for k in range(j + 1, min(len(b), j + 1 + 24)):
            y = b[k]
            hit_sl = y[3] <= sl if side == "long" else y[2] >= sl
            hit_tp = y[2] >= tp if side == "long" else y[3] <= tp
            if hit_sl:
                out = ("stop", sl); break
            if hit_tp and k > j + 1:
                out = ("objectif", tp); break
        if not out:
            out = ("temps", b[k][4])
        g = (out[1] / en - 1) * (1 if side == "long" else -1)
        TR.append({"c": c, "t": b[j][0], "side": side, "res": out[0], "g": g, "w": W / px})
        j = k + 1
    if wl:
        WID[c] = st.mean(wl)
    time.sleep(0.1)
    print(c, len(TR), flush=True)

ts = sorted(x["t"] for x in TR); CUT = ts[len(ts) // 2]


def summ(L):
    if not L:
        return None
    o = {"n": len(L), "gagnants_pct": round(100 * sum(1 for x in L if x["g"] > .0013) / len(L), 1)}
    for fee in (.0013, .0007):
        o["net_moyen_pct_frais_%s" % fee] = round(100 * st.mean(x["g"] - fee for x in L), 3)
    o["sorties"] = {r: sum(1 for x in L if x["res"] == r) for r in ("objectif", "stop", "temps")}
    o["largeur_moy_pct"] = round(100 * st.mean(x["w"] for x in L), 2)
    return o


top = [c for c, _ in sorted(WID.items(), key=lambda x: -x[1])[:10]]
OUT = {"tous": {P: summ([x for x in TR if (x["t"] < CUT) == (P == "A")]) for P in ("A", "B")},
       "GOOGL": {P: summ([x for x in TR if x["c"] == "xyz:GOOGL" and (x["t"] < CUT) == (P == "A")]) for P in ("A", "B")},
       "GOOGL_aujourdhui": summ([x for x in TR if x["c"] == "xyz:GOOGL" and x["t"] >= now - 12 * 3600000]),
       "top10_largeur": {"marches": top, **{P: summ([x for x in TR if x["c"] in top and (x["t"] < CUT) == (P == "A")]) for P in ("A", "B")}}}
json.dump(OUT, open("research/range5m.json", "w"), indent=1)
print(json.dumps(OUT, indent=1))
