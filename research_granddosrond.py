"""GRAND dos rond (5 min), forme tracée par Luc le 3 déc. — règles écrites AVANT de lancer.
 - support S = plus bas des 100 dernières bougies (≈ 8 h), atteint il y a 20 à 100 bougies (indice p)
 - rebond : le plus haut depuis p dépasse S + 3 ATR
 - arrondi : parabole ajustée sur les clôtures de p à j, courbure < 0, R² ≥ 0,6, sommet de la parabole entre 40 % et 90 % de la durée,
   clôture ≤ sommet de la parabole − 0,5 ATR (le prix commence à redescendre), clôture > S + 1,5 ATR (pas encore revenu au support)
 - témoin : mêmes conditions de support et de rebond, mais le prix fait encore un nouveau plus haut (pas d'arrondi)
 - mesures : le prix touche-t-il S + 0,3 ATR dans 1 h / 4 h ? la clôture 1 h / 4 h plus tard est-elle plus basse de plus de 0,13 % ?
 - contrôle de distance (ajouté après le 1er résultat) : mêmes comparaisons par tranche d'écart au support (1,5-3 / 3-5 / 5+ ATR)
 - un signal au plus toutes les 12 bougies par marché ; deux périodes : 1re et 2e moitié des ~17 jours."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass


import json, time, bisect, urllib.request, statistics as st
import numpy as np
URL = "https://api.hyperliquid.xyz/info"


def post(b):
    r = urllib.request.Request(URL, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=20))


def atr(b, n=14):
    out, a = [], None
    for i in range(len(b)):
        tr = b[i][2] - b[i][3] if i == 0 else max(b[i][2] - b[i][3], abs(b[i][2] - b[i - 1][4]), abs(b[i][3] - b[i - 1][4]))
        a = tr if a is None else (a * (n - 1) + tr) / n
        out.append(a)
    return out


def detect(b, A, j, PL, PH):
    """Signaux à la clôture de la bougie j (uniquement avec l'information disponible à ce moment)."""
    a = A[j - 1]
    out = []
    c = b[j][4]
    cl = [x[4] for x in b[j - 29:j + 1]]
    W = 3
    lows = PL[:bisect.bisect_left(PL, j - W + 1)][-4:]
    highs = PH[:bisect.bisect_left(PH, j - W + 1)][-4:]
    # 1 sommet arrondi
    x = np.arange(30)
    k2, k1, k0 = np.polyfit(x, cl, 2)
    fit = k2 * x * x + k1 * x + k0
    ss = ((np.array(cl) - np.mean(cl)) ** 2).sum()
    if k2 < 0 and ss > 0:
        r2 = 1 - ((np.array(cl) - fit) ** 2).sum() / ss
        xv = -k1 / (2 * k2)
        top = k2 * xv * xv + k1 * xv + k0
        if 8 <= xv <= 22 and r2 >= .7 and max(cl) - min(cl) >= 2 * a and c <= top - a:
            out.append(("sommet_arrondi", -1))
    # 2 rebond du chat mort
    if lows:
        p = lows[-1]
        if j - p <= 30:
            pre = b[max(0, p - 24):p + 1]
            hi0 = max(y[2] for y in pre)
            drop = hi0 - b[p][3]
            if drop >= 4 * a:
                reb = max(y[2] for y in b[p:j + 1])
                fr = (reb - b[p][3]) / drop
                if .3 <= fr <= .7 and c < b[p][3] + (reb - b[p][3]) / 2 and b[j - 1][4] >= b[p][3] + (reb - b[p][3]) / 2:
                    out.append(("chat_mort", -1))
    # 3 drapeau baissier
    for L in range(5, 21):
        s0 = j - L
        if s0 - 10 < 0:
            break
        mast_hi = max(y[2] for y in b[s0 - 10:s0 + 1])
        mast_lo = b[s0][3]
        mast = mast_hi - mast_lo
        if mast < 3 * a:
            continue
        seg = [y[4] for y in b[s0:j]]
        if len(seg) >= 5 and np.polyfit(np.arange(len(seg)), seg, 1)[0] > 0 and max(y[2] for y in b[s0:j]) < mast_lo + .5 * mast:
            if c < min(y[3] for y in b[j - 5:j]):
                out.append(("drapeau_baissier", -1))
        break
    # 4 biseau ascendant
    if len(highs) >= 2 and len(lows) >= 2:
        h1, h2, l1, l2 = highs[-2], highs[-1], lows[-2], lows[-1]
        if b[h2][2] > b[h1][2] and b[l2][3] > b[l1][3] and h2 != h1 and l2 != l1:
            sh = (b[h2][2] - b[h1][2]) / (h2 - h1)
            sl = (b[l2][3] - b[l1][3]) / (l2 - l1)
            if sl > sh > 0:
                lj = b[l2][3] + sl * (j - l2)
                if c < lj - .2 * a and b[j - 1][4] >= lj - .2 * a:
                    out.append(("biseau_ascendant", -1))
    # 5 double sommet / 7 double creux
    if len(highs) >= 2:
        h1, h2 = highs[-2], highs[-1]
        if h2 - h1 >= 5 and abs(b[h2][2] - b[h1][2]) <= .5 * a:
            neck = min(y[3] for y in b[h1:h2 + 1])
            if max(b[h1][2], b[h2][2]) - neck >= 1.5 * a and c < neck and b[j - 1][4] >= neck:
                out.append(("double_sommet", -1))
    if len(lows) >= 2:
        l1, l2 = lows[-2], lows[-1]
        if l2 - l1 >= 5 and abs(b[l2][3] - b[l1][3]) <= .5 * a:
            neck = max(y[2] for y in b[l1:l2 + 1])
            if neck - min(b[l1][3], b[l2][3]) >= 1.5 * a and c > neck and b[j - 1][4] <= neck:
                out.append(("double_creux", 1))
    # 6 épaule-tête-épaule
    if len(highs) >= 3:
        e1, t_, e2 = highs[-3], highs[-2], highs[-1]
        H1, HT, H2 = b[e1][2], b[t_][2], b[e2][2]
        if HT >= max(H1, H2) + .5 * a and abs(H1 - H2) <= a:
            neck = min(min(y[3] for y in b[e1:t_ + 1]), min(y[3] for y in b[t_:e2 + 1]))
            if c < neck and b[j - 1][4] >= neck:
                out.append(("ete", -1))
    # 0 dos rond
    if lows:
        p = lows[-1]
        if j - p <= 40:
            seg = b[p:j + 1]
            im = p + max(range(len(seg)), key=lambda q: seg[q][2])
            mh = b[im][2]
            if mh >= b[p][3] + 1.5 * a and c > b[p][3] + .8 * a and j - im >= 3 and b[j][2] < b[j - 1][2] < b[j - 2][2]:
                out.append(("dos_rond", -1))
    return out




def coins():
    out = []
    m = post({"type": "metaAndAssetCtxs"})
    out += [(u["name"], float(c.get("dayNtlVlm") or 0)) for u, c in zip(m[0]["universe"], m[1]) if not u.get("isDelisted")]
    out = sorted(out, key=lambda x: -x[1])[:40]
    try:
        x = post({"type": "metaAndAssetCtxs", "dex": "xyz"})
        out += [(u["name"], float(c.get("dayNtlVlm") or 0)) for u, c in zip(x[0]["universe"], x[1]) if not u.get("isDelisted")]
    except Exception as e:
        print("xyz", e)
    return [c for c, _ in out]




IV, FEE = 300000, 0.0013
now = int(time.time() * 1000)
DR, TB = [], []
ncoin = 0
for c in coins():
    try:
        d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "5m", "startTime": now - 5000 * IV, "endTime": now}})
    except Exception as e:
        print(c, e); continue
    b = [[int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])] for k in d][:-1]
    n = len(b)
    if n < 1500:
        continue
    ncoin += 1
    A = atr(b)
    last = -99
    for j in range(120, n - 49):
        a_ = A[j - 1]
        if not a_:
            continue
        w = b[j - 100:j + 1]
        p = j - 100 + min(range(len(w)), key=lambda q: w[q][3])
        if not (20 <= j - p <= 100):
            continue
        S = b[p][3]
        seg = b[p:j + 1]
        im = p + max(range(len(seg)), key=lambda q: seg[q][2])
        if b[im][2] < S + 3 * a_ or b[j][4] <= S + 1.5 * a_:
            continue
        fut = b[j + 1:j + 49]
        rec = {"t": b[j][0], "r1": any(x[3] <= S + .3 * a_ for x in fut[:12]), "r4": any(x[3] <= S + .3 * a_ for x in fut),
               "d1": b[j + 12][4] / b[j][4] - 1 < -FEE, "d4": b[j + 48][4] / b[j][4] - 1 < -FEE, "dist": (b[j][4] - S) / a_}
        if im == j:
            if j % 6 == 0:
                TB.append(rec)
            continue
        if j - last < 12:
            continue
        cl = [x[4] for x in seg]; m = len(cl)
        x = np.arange(m)
        k2, k1, k0 = np.polyfit(x, cl, 2)
        if k2 >= 0:
            continue
        fit = k2 * x * x + k1 * x + k0
        ss = float(np.sum((np.array(cl) - np.mean(cl)) ** 2))
        if ss <= 0 or 1 - float(np.sum((np.array(cl) - fit) ** 2)) / ss < .6:
            continue
        xv = -k1 / (2 * k2)
        if not (.4 * (m - 1) <= xv <= .9 * (m - 1)):
            continue
        if b[j][4] > k2 * xv * xv + k1 * xv + k0 - .5 * a_:
            continue
        last = j
        DR.append(rec)
    time.sleep(0.12)
ts = sorted(e["t"] for e in DR + TB); CUT = ts[len(ts) // 2]
OUT = {"marches": ncoin, "coupure": CUT, "res": {}}
for P, pf in (("A", lambda t: t < CUT), ("B", lambda t: t >= CUT)):
    for nm, L in (("grand_dos_rond", DR), ("temoin_nouveau_plus_haut", TB)):
        e = [x for x in L if pf(x["t"])]
        if e:
            OUT["res"][P + " " + nm] = {"n": len(e), **{k: round(100 * sum(x[k] for x in e) / len(e), 1) for k in ("r1", "r4", "d1", "d4")}}
            for lo, hi in ((1.5, 3), (3, 5), (5, 99)):
                z = [x for x in e if lo <= x["dist"] < hi]
                if z:
                    OUT["res"]["%s %s ecart %s-%s ATR" % (P, nm, lo, hi)] = {"n": len(z), **{k: round(100 * sum(x[k] for x in z) / len(z), 1) for k in ("r1", "r4", "d1", "d4")}}
json.dump(OUT, open("research/granddosrond.json", "w"), indent=1)
for k, v in OUT["res"].items():
    print(k, v)
