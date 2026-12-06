"""Zones intra-journée touchées plusieurs fois (5 min) — règles écrites AVANT de lancer (4 déc., demande de Luc).
À la clôture de la bougie j-1, avec seulement les 144 bougies passées (12 h) :
 - creux = bougie dont le plus bas est le plus bas des 3 bougies avant et des 3 après (donc connu 3 bougies plus tard)
 - SUPPORT = au moins 3 creux dont les plus bas tiennent dans 0,6 ATR ; zone = [plus bas, plus haut] de ces creux
 - RÉSISTANCE = miroir avec les sommets
 - TÉMOIN A : niveau d'un creux (ou sommet) isolé, touché une seule fois (aucun autre creux à moins de 0,6 ATR)
 - TÉMOIN B : niveau tiré au hasard (graine fixe) entre le plus bas et le plus haut des 12 h, à plus de 1 ATR de tout creux/sommet
Retour sur la zone (bougie j) : les 6 clôtures précédentes au-dessus du haut de zone + 0,3 ATR (support) et le plus bas de j touche le haut de zone + 0,1 ATR ; miroir pour une résistance.
Un seul signal par niveau toutes les 12 bougies.
Mesures sur l'heure suivante (12 bougies), départ = clôture de j :
 - rebond : le prix va 1 ATR dans le sens du rebond AVANT d'aller 1 ATR dans l'autre sens (aucun des deux = « rien », exclu du taux)
 - cassure : une clôture à plus de 0,3 ATR au-delà de la zone (sous le bas d'un support)
 - trade dans le sens du rebond, clôture j -> clôture j+12, frais 0,13 %
Comparaison : zones (≥ 3 contacts) contre témoins A et B. Deux périodes : 1re et 2e moitié des ~17 jours. Actions du dex xyz (50 plus gros volumes)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, time, random, urllib.request, math
URL = "https://api.hyperliquid.xyz/info"
def post(b, k=0):
    try:
        r = urllib.request.Request(URL, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(r, timeout=25))
    except Exception as e:
        if k < 5 and ("429" in str(e) or "timed out" in str(e)): time.sleep(4 * (k + 1)); return post(b, k + 1)
        raise
def atr(b, n=14):
    out, a = [], None
    for i in range(len(b)):
        tr = b[i][2] - b[i][3] if i == 0 else max(b[i][2] - b[i][3], abs(b[i][2] - b[i - 1][4]), abs(b[i][3] - b[i - 1][4]))
        a = tr if a is None else (a * (n - 1) + tr) / n
        out.append(a)
    return out
def wil(k, n, z=1.645):
    if not n: return (0, 0, 0)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (p, c - h, c + h)
IV, FEE, W, L = 300000, 0.0013, 3, 144
x = post({"type": "metaAndAssetCtxs", "dex": "xyz"})
coins = [u["name"] for u, c in sorted(zip(x[0]["universe"], x[1]), key=lambda t: -float(t[1].get("dayNtlVlm") or 0)) if not u.get("isDelisted")][:50]
now = int(time.time() * 1000); EV = []; ncoin = 0; t0all = None
for c in coins:
    time.sleep(.4)
    try: d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "5m", "startTime": now - 5000 * IV, "endTime": now}})
    except Exception as e: print(c, e); continue
    b = [[int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])] for k in d][:-1]
    n = len(b)
    if n < 1500: continue
    ncoin += 1; A = atr(b); rnd = random.Random(sum(ord(ch) * (q + 1) for q, ch in enumerate(c)))
    sl = [i for i in range(W, n - W) if b[i][3] == min(y[3] for y in b[i - W:i + W + 1])]
    sh = [i for i in range(W, n - W) if b[i][2] == max(y[2] for y in b[i - W:i + W + 1])]
    last = {}
    for j in range(L + 10, n - 13):
        a = A[j - 1]
        if a <= 0: continue
        lo12 = min(y[3] for y in b[j - L:j]); hi12 = max(y[2] for y in b[j - L:j])
        lows = [b[i][3] for i in sl if j - L <= i <= j - 1 - W]; highs = [b[i][2] for i in sh if j - L <= i <= j - 1 - W]
        lev = []
        for side, pts in ((1, lows), (-1, highs)):
            ps = sorted(pts); used = set()
            for q, p in enumerate(ps):
                cl = [v for v in ps if abs(v - p) <= .6 * a]
                if len(cl) >= 3:
                    key = (side, round(min(cl) / a)); 
                    if key in used: continue
                    used.add(key); lev.append(("zone", side, min(cl), max(cl)))
                elif len(cl) == 1: lev.append(("temoinA", side, p, p))
        allp = lows + highs
        for _ in range(2):
            r = lo12 + rnd.random() * (hi12 - lo12)
            if all(abs(r - v) > a for v in allp): lev.append(("temoinB", 1 if r < b[j - 1][4] else -1, r, r))
        for kind, side, zb, zt in lev:
            k = (kind, side, round(zb / (a * .5)))
            if j - last.get(k, -99) < 12: continue
            prev = [y[4] for y in b[j - 6:j]]
            if side == 1:
                if not (all(p > zt + .3 * a for p in prev) and b[j][3] <= zt + .1 * a): continue
            else:
                if not (all(p < zb - .3 * a for p in prev) and b[j][2] >= zb - .1 * a): continue
            last[k] = j; c0 = b[j][4]; res = None; brk = False
            for y in b[j + 1:j + 13]:
                if side == 1:
                    if y[4] < zb - .3 * a: brk = True
                    up, dn = y[2] >= c0 + a, y[3] <= c0 - a
                else:
                    if y[4] > zt + .3 * a: brk = True
                    up, dn = y[3] <= c0 - a, y[2] >= c0 + a
                if res is None and (up or dn): res = "rebond" if up and not dn else ("contre" if dn and not up else "les2")
            pnl = side * (b[j + 12][4] / c0 - 1) - FEE
            EV.append((b[j][0], c, kind, side, res, brk, pnl))
print("marchés", ncoin, "événements", len(EV))
ts = sorted(e[0] for e in EV); mid = ts[len(ts) // 2] if ts else 0
for per, f in (("tout", lambda e: True), ("1re moitié", lambda e: e[0] < mid), ("2e moitié", lambda e: e[0] >= mid)):
    print("==", per)
    for kind in ("zone", "temoinA", "temoinB"):
        E = [e for e in EV if e[2] == kind and f(e)]
        dec = [e for e in E if e[4] in ("rebond", "contre")]
        rb = sum(e[4] == "rebond" for e in dec); p, lo, hi = wil(rb, len(dec))
        bk = sum(e[5] for e in E); q, ql, qh = wil(bk, len(E))
        g = sum(e[6] for e in E) / len(E) * 100 if E else 0
        days = len(set((e[1], e[0] // 86400000) for e in E))
        print(f"{kind:8s} n={len(E):5d} (jours×marchés {days}) rebond d'abord {p*100:5.1f} % [{lo*100:4.1f}-{hi*100:4.1f}] sur {len(dec)} · cassure {q*100:5.1f} % [{ql*100:4.1f}-{qh*100:4.1f}] · trade 1 h {g:+.3f} %")
# détail zones par nombre de contacts n'est pas mesuré ici (règle figée : ≥ 3)
E = [e for e in EV if e[2] == "zone"]
for s, nm in ((1, "supports"), (-1, "résistances")):
    S = [e for e in E if e[3] == s]; dec = [e for e in S if e[4] in ("rebond", "contre")]; rb = sum(e[4] == "rebond" for e in dec); p, lo, hi = wil(rb, len(dec))
    print(f"zones {nm}: n={len(S)} rebond d'abord {p*100:.1f} % [{lo*100:.1f}-{hi*100:.1f}] · trade 1 h {sum(e[6] for e in S)/max(1,len(S))*100:+.3f} %")
