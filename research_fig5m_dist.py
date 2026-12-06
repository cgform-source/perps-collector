"""Test des figures en 5 min (règles écrites avant : identiques à 15 min / 1 h, research/patterns2.py et patterns3.py).
Dos rond : le prix revient-il à S + 0,3 ATR dans 1 h / 4 h, contre les rebonds qui font encore de nouveaux plus hauts.
Autres figures : le prix a-t-il bougé dans le sens attendu (au-delà de 0,13 % de frais) 1 h et 4 h après ? Référence : toutes les bougies.
Deux périodes : 1re et 2e moitié des ~17 jours disponibles.
Contrôle ajouté (3 déc., 18 h) : retour au creux par tranche d'écart au creux (0,8-1,5 / 1,5-2,5 / 2,5+ ATR).
Mêmes règles que le tableau de bord (figures chartistes). Données publiques Hyperliquid uniquement."""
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



IV, H, FEE = 300000, 3600000, 0.0013
now = int(time.time() * 1000)
DR, DRB, EV, BASE = [], [], [], []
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
    A = atr(b); W = 3
    PL = [i for i in range(W, n - W) if b[i][3] == min(y[3] for y in b[i - W:i + W + 1])]
    PH = [i for i in range(W, n - W) if b[i][2] == max(y[2] for y in b[i - W:i + W + 1])]
    last, lastd = {}, -99
    for j in range(60, n - 49):
        a_ = A[j - 1]
        if not a_:
            continue
        fwd = {"1h": b[j + 12][4] / b[j][4] - 1, "4h": b[j + 48][4] / b[j][4] - 1}
        if j % 4 == 0:
            BASE.append({"t": b[j][0], "f": fwd})
        for name, side in detect(b, A, j, PL, PH):
            if name == "dos_rond" or j - last.get(name, -99) < 12:
                continue
            last[name] = j
            EV.append({"t": b[j][0], "c": c, "p": name, "s": side, "f": fwd})
        k = bisect.bisect_left(PL, j - W) - 1
        if k < 0 or PL[k] < j - 40:
            continue
        p = PL[k]; S = b[p][3]
        seg = b[p:j + 1]
        im = p + max(range(len(seg)), key=lambda q: seg[q][2])
        if b[im][2] < S + 1.5 * a_ or b[j][4] <= S + .8 * a_:
            continue
        fut = b[j + 1:j + 49]
        rec = {"dist": (b[j][4] - S) / a_, "t": b[j][0], "r1": any(x[3] <= S + .3 * a_ for x in fut[:12]), "r4": any(x[3] <= S + .3 * a_ for x in fut)}
        rounded = j - im >= 3 and b[j][2] < b[j - 1][2] < b[j - 2][2]
        if rounded and j - lastd >= 12:
            lastd = j; DR.append(rec)
        elif not rounded and im == j and j % 6 == 0:
            DRB.append(rec)
    time.sleep(0.12)
ts = sorted(e["t"] for e in BASE); CUT = ts[len(ts) // 2]
DIST = {}
for P0, pf0 in (("A", lambda t: t < CUT), ("B", lambda t: t >= CUT)):
    for lo, hi in ((0.8, 1.5), (1.5, 2.5), (2.5, 99)):
        for nm, L in (("dos_rond", DR), ("sans", DRB)):
            z = [x for x in L if pf0(x["t"]) and lo <= x["dist"] < hi]
            if z:
                DIST["%s %s ecart %s-%s ATR" % (P0, nm, lo, hi)] = [len(z), round(100 * sum(x["r1"] for x in z) / len(z), 1), round(100 * sum(x["r4"] for x in z) / len(z), 1)]
OUT = {"distance": DIST, "marches": ncoin, "debut": ts[0], "coupure": CUT, "fin": ts[-1], "dos_rond": {}, "figures": {}}
for P, pf in (("A", lambda t: t < CUT), ("B", lambda t: t >= CUT)):
    d = [x for x in DR if pf(x["t"])]; bs = [x for x in DRB if pf(x["t"])]
    OUT["dos_rond"][P] = {"n": len(d), "retour_1h": round(100 * sum(x["r1"] for x in d) / max(1, len(d)), 1), "retour_4h": round(100 * sum(x["r4"] for x in d) / max(1, len(d)), 1),
                         "n_sans": len(bs), "sans_1h": round(100 * sum(x["r1"] for x in bs) / max(1, len(bs)), 1), "sans_4h": round(100 * sum(x["r4"] for x in bs) / max(1, len(bs)), 1)}
    B = [e for e in BASE if pf(e["t"])]
    for name in sorted({e["p"] for e in EV}):
        ev = [e for e in EV if e["p"] == name and pf(e["t"])]
        if not ev:
            continue
        s = ev[0]["s"]
        for hz in ("1h", "4h"):
            ok = sum(1 for e in ev if e["f"][hz] * s > FEE) / len(ev)
            bs_ = sum(1 for e in B if e["f"][hz] * s > FEE) / len(B)
            g = st.mean(e["f"][hz] * s - FEE for e in ev)
            OUT["figures"].setdefault(name, {}).setdefault(hz, {})[P] = [len(ev), round(100 * ok, 1), round(100 * bs_, 1), round(100 * g, 3)]
json.dump(OUT, open("research/fig5m_dist.json", "w"), indent=1)
print(json.dumps(OUT, indent=1))
