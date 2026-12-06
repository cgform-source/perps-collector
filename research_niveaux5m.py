"""Milieu du range et prix le plus traité (5 min) — règles écrites AVANT de lancer (3 déc., demande de Luc).
Niveaux, calculés seulement avec les 288 bougies passées (24 h) avant la bougie j :
 - MID = (plus haut + plus bas) / 2 des 24 h ; on exige une amplitude ≥ 6 ATR (un vrai range)
 - POC = prix le plus traité : volume des 24 h réparti par prix typique (h+l+c)/3 dans 40 cases entre le plus bas et le plus haut ; centre de la case la plus chargée,
   gardé seulement s'il est à plus de 1 ATR des bornes
 - TÉMOIN : 2 niveaux tirés au hasard (graine fixe) entre 20 % et 80 % du range, à plus de 1 ATR de MID et du POC
Arrivée par en dessous : les 6 clôtures précédentes sous le niveau − 0,3 ATR, et le plus haut de la bougie j atteint le niveau − 0,1 ATR.
Arrivée par au-dessus : miroir. Un seul signal par niveau toutes les 12 bougies.
Mesures sur l'heure suivante (12 bougies) :
 - rejet : le prix repart de 1 ATR du côté d'où il venait AVANT d'aller 1 ATR de l'autre côté (aucun des deux = « rien »)
 - sens : la clôture 1 h plus tard est revenue du côté d'arrivée de plus de 0,13 % (frais), par rapport à la clôture de j
 - gain moyen d'un trade « contre » le niveau (short si arrivée par en dessous, long si par au-dessus), clôture j -> clôture j+12, frais 0,13 %
Comparaison : MID et POC contre TÉMOIN. Deux périodes : 1re et 2e moitié des ~17 jours."""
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




import random
IV, FEE = 300000, 0.0013
now = int(time.time() * 1000)
EV = []
ncoin = 0
for c in coins():
    try:
        d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "5m", "startTime": now - 5000 * IV, "endTime": now}})
    except Exception as e:
        print(c, e); continue
    b = [[int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"]), float(k["v"])] for k in d][:-1]
    n = len(b)
    if n < 1500:
        continue
    ncoin += 1
    A = atr(b)
    rnd = random.Random(sum(ord(ch) * (q + 1) for q, ch in enumerate(c)))
    last = {}
    lv_cache = None
    for j in range(300, n - 13):
        a_ = A[j - 1]
        if not a_:
            continue
        if j % 6 == 0 or lv_cache is None:
            w = b[j - 288:j]
            hi, lo = max(x[2] for x in w), min(x[3] for x in w)
            lv_cache = None
            if hi - lo >= 6 * a_:
                mid = (hi + lo) / 2
                bins = [0.0] * 40
                for x in w:
                    tp = (x[2] + x[3] + x[4]) / 3
                    bins[min(39, int((tp - lo) / (hi - lo) * 40))] += x[5]
                k = max(range(40), key=lambda q: bins[q])
                poc = lo + (k + .5) * (hi - lo) / 40
                lv = {"MID": mid}
                if poc - lo > a_ and hi - poc > a_:
                    lv["POC"] = poc
                tem = []
                for _ in range(40):
                    if len(tem) == 2:
                        break
                    z = lo + (hi - lo) * rnd.uniform(.2, .8)
                    if all(abs(z - v) > a_ for v in list(lv.values()) + tem):
                        tem.append(z)
                for q, z in enumerate(tem):
                    lv["TEM%d" % q] = z
                lv_cache = lv
        if not lv_cache:
            continue
        for name, L in lv_cache.items():
            if j - last.get(name, -99) < 12:
                continue
            prev = b[j - 6:j]
            side = 0
            if all(x[4] < L - .3 * a_ for x in prev) and b[j][2] >= L - .1 * a_:
                side = 1   # arrive par en dessous
            elif all(x[4] > L + .3 * a_ for x in prev) and b[j][3] <= L + .1 * a_:
                side = -1  # arrive par au-dessus
            if not side:
                continue
            last[name] = j
            fut = b[j + 1:j + 13]
            res = "rien"
            for x in fut:
                back = (x[3] <= L - a_) if side == 1 else (x[2] >= L + a_)
                thru = (x[2] >= L + a_) if side == 1 else (x[3] <= L - a_)
                if back and thru:
                    res = "les deux"; break
                if back:
                    res = "rejet"; break
                if thru:
                    res = "traverse"; break
            r = b[j + 12][4] / b[j][4] - 1
            EV.append({"t": b[j][0], "c": c, "lv": "TEM" if name.startswith("TEM") else name, "side": side, "res": res, "g": -side * r - FEE})
    time.sleep(0.12)
ts = sorted(e["t"] for e in EV); CUT = ts[len(ts) // 2]
OUT = {"marches": ncoin, "n": len(EV), "coupure": CUT, "res": {}}
for P, pf in (("A", lambda t: t < CUT), ("B", lambda t: t >= CUT)):
    for lvn in ("MID", "POC", "TEM"):
        for sd, sdn in ((1, "par_dessous"), (-1, "par_dessus"), (0, "tous")):
            e = [x for x in EV if x["lv"] == lvn and pf(x["t"]) and (sd == 0 or x["side"] == sd)]
            if not e:
                continue
            nr = sum(1 for x in e if x["res"] == "rejet"); nt = sum(1 for x in e if x["res"] == "traverse")
            OUT["res"]["%s %s %s" % (P, lvn, sdn)] = {"n": len(e), "rejet": round(100 * nr / len(e), 1), "traverse": round(100 * nt / len(e), 1),
                                                       "rejet_sur_decides": round(100 * nr / max(1, nr + nt), 1),
                                                       "sens_ok": round(100 * sum(1 for x in e if x["g"] > 0) / len(e), 1),
                                                       "gain_moy_pct": round(100 * st.mean(x["g"] for x in e), 3)}
json.dump(OUT, open("research/niveaux5m.json", "w"), indent=1)
for k, v in OUT["res"].items():
    print(k, v)
