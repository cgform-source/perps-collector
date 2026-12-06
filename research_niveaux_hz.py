"""Niveaux adaptés à l'horizon (demande de Luc, 3 déc.) — règles écrites AVANT de lancer.
Question : les supports / résistances tirés d'unités de temps adaptées à l'horizon de la projection tiennent-ils mieux que ceux
du tableau de bord actuel (creux et sommets 4 h + journaliers, trader.levels) ? Et déplacer le support vers un creux récent aide-t-il ?

Ensembles de niveaux, calculés à l'instant t avec seulement des pivots déjà confirmés (pivot = plus haut / plus bas de 2 bougies
avant et 2 après, connu 2 bougies plus tard), regroupés comme trader.levels (tolérance max(0,45 ATR 4 h ; 0,2 % du prix), poids ≥ 1,6) :
 - ACTUEL : pivots 4 h (180 dernières bougies, poids 1) + journaliers (150, poids 1,6)
 - HORIZON : horizon 1 h -> 5 min (288 bougies, poids 1) + 15 min (96, poids 1,6)
             horizon 6 h (fin de journée) -> 15 min (192, poids 1) + 1 h (120, poids 1,6)
             horizon 72 h (3 jours) -> 1 h (240, poids 1) + 4 h (180, poids 1,6)
 - DÉPLACÉ : ACTUEL, mais si le plus bas des N dernières bougies d'évaluation est sous le support, à moins de 1,5 ATR 4 h, et que le
             prix est remonté d'au moins 1,5 ATR 4 h depuis, le support est déplacé au milieu entre l'ancien niveau et ce creux
             (miroir pour la résistance). N = 96 (5 min), 64 (15 min), 72 (1 h).
 - TÉMOIN : niveau au hasard (graine fixe), à une distance du prix égale à celle du niveau ACTUEL × [0,6 ; 1,4],
            à plus de 0,5 ATR 4 h de tous les niveaux réels.
 - 2e passage (après le 1er résultat : témoin trop loin, donc pas comparable) : un témoin par ensemble (T_ACTUEL, T_HORIZON) à la même
   distance que le niveau réel × [0,8 ; 1,2], à plus de 0,4 ATR 4 h de ce niveau ; marchés gardés dès 60 jours d'historique.
Zone = niveau ± 0,2 ATR 4 h (même largeur pour tous). Seul le plus proche support et la plus proche résistance comptent.
Évaluation sur les bougies 5 min (1 h), 15 min (6 h), 1 h (72 h), un point de départ toutes les 30 min / 1 h / 2 h.
 - contact : le prix entre dans la zone avant la fin de l'horizon
 - tient : après le contact, le prix repart de m au-delà de la zone côté d'arrivée AVANT de passer de m de l'autre côté
   (m = 0,35 / 0,5 / 1 ATR 4 h) ; cède : l'inverse ; ni l'un ni l'autre : indécis
 - endroit du retournement : pour les contacts qui tiennent, le prix s'est-il retourné DANS la zone (pas au-delà) ?
Deux périodes : 1re et 2e moitié de chaque fenêtre."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, time, bisect, random, urllib.request

URL = "https://api.hyperliquid.xyz/info"
H = 3600000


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


def get(c, iv, ms, n=5000):
    now = int(time.time() * 1000)
    d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": iv, "startTime": now - n * ms, "endTime": now}})
    return [[int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])] for k in d][:-1]


def agg4(b1):
    out = {}
    for x in b1:
        k = x[0] // (4 * H) * (4 * H)
        if k not in out:
            out[k] = [k, x[1], x[2], x[3], x[4]]
        else:
            o = out[k]; o[2] = max(o[2], x[2]); o[3] = min(o[3], x[3]); o[4] = x[4]
    return [out[k] for k in sorted(out)]


def atr(b, n=14):
    out, a = [], None
    for i in range(len(b)):
        tr = b[i][2] - b[i][3] if i == 0 else max(b[i][2] - b[i][3], abs(b[i][2] - b[i - 1][4]), abs(b[i][3] - b[i - 1][4]))
        a = tr if a is None else (a * (n - 1) + tr) / n
        out.append(a)
    return out


def pivots(b, ms, w=2):
    """(instant où le pivot est connu, instant du pivot, prix)"""
    P = []
    for i in range(w, len(b) - w):
        if all(b[i][2] >= b[j][2] for j in range(i - w, i + w + 1)):
            P.append((b[i + w][0] + ms, b[i][0], b[i][2]))
        if all(b[i][3] <= b[j][3] for j in range(i - w, i + w + 1)):
            P.append((b[i + w][0] + ms, b[i][0], b[i][3]))
    P.sort()
    return P


def pts_at(P, t, look_ms):
    k = bisect.bisect_right(P, (t, 1e18, 1e18))
    return [p for kn, tp, p in P[:k] if tp >= t - look_ms]


def cluster(pw, px, a4):
    pw = sorted(pw)
    cl = []
    tol = max(a4 * 0.45, px * 0.002)
    for p, w in pw:
        if cl and p - cl[-1][0] / cl[-1][1] <= tol:
            cl[-1][0] += p * w; cl[-1][1] += w
        else:
            cl.append([p * w, w])
    lv = [z[0] / z[1] for z in cl if z[1] >= 1.6]
    s = [p for p in lv if p < px * .999]
    r = [p for p in lv if p > px * 1.001]
    return (max(s) if s else None), (min(r) if r else None)


SETS = {"1h": (("5m", 288, 1.0), ("15m", 96, 1.6)), "6h": (("15m", 192, 1.0), ("1h", 120, 1.6)), "72h": (("1h", 240, 1.0), ("4h", 180, 1.6))}
MS = {"5m": 300000, "15m": 900000, "1h": H, "4h": 4 * H, "1d": 24 * H}
EVAL = {"1h": ("5m", 12, 6, .35, 96), "6h": ("15m", 24, 4, .5, 64), "72h": ("1h", 72, 2, 1.0, 72)}

REC = []
ncoin = 0
for c in coins():
    try:
        S = {"5m": get(c, "5m", MS["5m"]), "15m": get(c, "15m", MS["15m"]), "1h": get(c, "1h", MS["1h"]), "1d": get(c, "1d", MS["1d"], 400)}
    except Exception as e:
        print(c, e); continue
    if len(S["5m"]) < 1500 or len(S["15m"]) < 1000 or len(S["1h"]) < 500 or len(S["1d"]) < 60:
        continue
    S["4h"] = agg4(S["1h"])
    ncoin += 1
    P = {k: pivots(v, MS[k]) for k, v in S.items()}
    A4 = atr(S["4h"]); T4 = [x[0] + 4 * H for x in S["4h"]]
    rnd = random.Random(sum(ord(ch) * (q + 1) for q, ch in enumerate(c)))
    for hz, (etf, nb, step, mk, nlow) in EVAL.items():
        b = S[etf]
        for j in range(nlow, len(b) - nb - 1, step):
            t = b[j][0] + MS[etf]  # instant : clôture de la bougie j
            k4 = bisect.bisect_right(T4, t) - 1
            if k4 < 20:
                continue
            a4 = A4[k4]; px = b[j][4]
            if not a4:
                continue
            cur = cluster([(p, 1.0) for p in pts_at(P["4h"], t, 180 * 4 * H)] + [(p, 1.6) for p in pts_at(P["1d"], t, 150 * 24 * H)], px, a4)
            (f1, n1, w1), (f2, n2, w2) = SETS[hz]
            hzs = cluster([(p, w1) for p in pts_at(P[f1], t, n1 * MS[f1])] + [(p, w2) for p in pts_at(P[f2], t, n2 * MS[f2])], px, a4)
            lowN = min(x[3] for x in b[j - nlow + 1:j + 1]); highN = max(x[2] for x in b[j - nlow + 1:j + 1])
            mv = list(cur)
            if cur[0] is not None and lowN < cur[0] - .2 * a4 and cur[0] - lowN <= 1.5 * a4 and px - lowN >= 1.5 * a4:
                mv[0] = (cur[0] + lowN) / 2
            if cur[1] is not None and highN > cur[1] + .2 * a4 and highN - cur[1] <= 1.5 * a4 and highN - px >= 1.5 * a4:
                mv[1] = (cur[1] + highN) / 2
            allreal = [v for v in list(cur) + list(hzs) + mv if v is not None]
            tem = [None, None]
            for sd in (0, 1):
                if cur[sd] is None:
                    continue
                d = abs(px - cur[sd])
                for _ in range(30):
                    z = px - d * rnd.uniform(.6, 1.4) if sd == 0 else px + d * rnd.uniform(.6, 1.4)
                    if all(abs(z - v) > .5 * a4 for v in allreal):
                        tem[sd] = z; break
            def plac(L):
                out = [None, None]
                for sd in (0, 1):
                    if L[sd] is None:
                        continue
                    d = abs(px - L[sd])
                    for _ in range(30):
                        z = px - d * rnd.uniform(.8, 1.2) if sd == 0 else px + d * rnd.uniform(.8, 1.2)
                        if abs(z - L[sd]) > .4 * a4 and ((sd == 0 and z < px) or (sd == 1 and z > px)):
                            out[sd] = z; break
                return out
            tA, tH = plac(cur), plac(hzs)
            fut = b[j + 1:j + 1 + nb]
            m = mk * a4
            for nm, lv in (("ACTUEL", cur), ("HORIZON", hzs), ("DEPLACE", mv), ("T_ACTUEL", tA), ("T_HORIZON", tH)):
                for sd in (0, 1):
                    L = lv[sd]
                    if L is None:
                        continue
                    lo, hi = L - .2 * a4, L + .2 * a4
                    touch = None
                    for q, x in enumerate(fut):
                        if (sd == 0 and x[3] <= hi) or (sd == 1 and x[2] >= lo):
                            touch = q; break
                    res = "aucun"; inside = None
                    if touch is not None:
                        res = "indecis"; ext = None
                        for x in fut[touch:]:
                            if sd == 0:
                                ext = x[3] if ext is None else min(ext, x[3])
                                if x[3] <= lo - m and x[2] >= hi + m:
                                    res = "indecis"; break
                                if x[3] <= lo - m:
                                    res = "cede"; break
                                if x[2] >= hi + m:
                                    res = "tient"; inside = ext >= lo; break
                            else:
                                ext = x[2] if ext is None else max(ext, x[2])
                                if x[2] >= hi + m and x[3] <= lo - m:
                                    res = "indecis"; break
                                if x[2] >= hi + m:
                                    res = "cede"; break
                                if x[3] <= lo - m:
                                    res = "tient"; inside = ext <= hi; break
                    REC.append((hz, nm, sd, t, round(abs(px - L) / a4, 2), res, inside))
    time.sleep(0.1)
    print(c, len(REC), flush=True)

OUT = {"marches": ncoin, "res": {}}
for hz in EVAL:
    ts = sorted(r[3] for r in REC if r[0] == hz)
    if not ts:
        continue
    cut = ts[len(ts) // 2]
    for P_, pf in (("A", lambda t: t < cut), ("B", lambda t: t >= cut)):
        for nm in ("ACTUEL", "HORIZON", "DEPLACE", "T_ACTUEL", "T_HORIZON"):
            for sd, sdn in ((0, "support"), (1, "resistance")):
                rr = [r for r in REC if r[0] == hz and r[1] == nm and r[2] == sd and pf(r[3])]
                if not rr:
                    continue
                tc = [r for r in rr if r[5] != "aucun"]
                ti = sum(1 for r in tc if r[5] == "tient"); ce = sum(1 for r in tc if r[5] == "cede")
                ins = [r[6] for r in tc if r[5] == "tient"]
                ds = sorted(r[4] for r in rr)
                OUT["res"]["%s %s %s %s" % (hz, P_, nm, sdn)] = {"n": len(rr), "dist_med_atr4h": ds[len(ds) // 2], "contact": round(100 * len(tc) / len(rr), 1),
                                                                  "tient_sur_decides": round(100 * ti / max(1, ti + ce), 1), "n_decides": ti + ce,
                                                                  "retournement_dans_zone": round(100 * sum(ins) / max(1, len(ins)), 1)}
json.dump(OUT, open("research/niveaux_hz.json", "w"), indent=1)
for k, v in OUT["res"].items():
    print(k, v)
