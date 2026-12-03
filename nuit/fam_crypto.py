"""Lot 3 : crypto sur des années (archives publiques Binance, bougies 1 h depuis 2018), coûts Hyperliquid.
Périodes : apprentissage 2018-2021, validation 2022-2023, test final 2024-2026 (non calculé ici)."""
import json, gzip, glob, numpy as np, datetime as dt
import lab

lab.PER = {"appr": (2018, 2021), "valid": (2022, 2023), "final": (2024, 2026)}
lab.FUND_LONG, lab.FUND_SHORT = 0.0003, 0.00015     # funding crypto typique (0,01 % / 8 h payé par les longs), moitié reçue en short
K, FR = {}, {}
for f in glob.glob("/home/claude/rs/data/bn_*.json.gz"):
    j = json.load(gzip.open(f, "rt"))
    K.update(j["k"])
    FR.update(j["f"])
S = {}
H = {}
for s, rows in K.items():
    a = np.array(sorted(rows), dtype=float)
    if len(a) < 5000:
        continue
    H[s] = a
    day = (a[:, 0] // 86400000).astype(int)
    u, st = np.unique(day, return_index=True)
    en = np.r_[st[1:], len(a)]
    o = a[st, 1]
    h = np.array([a[i:j, 2].max() for i, j in zip(st, en)])
    l = np.array([a[i:j, 3].min() for i, j in zip(st, en)])
    c = a[en - 1, 4]
    v = np.array([a[i:j, 5].sum() for i, j in zip(st, en)])
    S[s] = {"d": u, "o": o, "h": h, "l": l, "c": c, "v": v}
for s, x in S.items():
    c = x["c"]
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(x["h"] - x["l"], np.maximum(abs(x["h"] - pc), abs(x["l"] - pc)))
    atr = np.convolve(tr, np.ones(14) / 14, "full")[:len(tr)]
    atr[:14] = np.nan
    x["atrc"], x["atr"], x["ret"] = atr, np.r_[np.nan, atr[:-1]], np.r_[np.nan, c[1:] / c[:-1] - 1]
print({s: len(x["c"]) for s, x in S.items()})
SY = sorted(S)
RES = []
TF = lab.trades_from


def run(name, fam, params, gen):
    if 'SKIP' in globals() and SKIP and name[:2] in ('C1', 'C2', 'C3', 'C4'):
        return
    T = []
    for s in SY:
        T += gen(s, S[s])
    r = lab.evaluate(name + " · crypto", fam, params, T, S)
    RES.append(r)
    print(lab.short(r), flush=True)


def sma(c, n):
    out = np.full(len(c), np.nan)
    cs = np.cumsum(np.r_[0, c])
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


import sys
SKIP = len(sys.argv) > 1
# C1 suivre la tendance : clôture au-dessus de la moyenne n -> long h jours (entrées espacées de h)
for n in (20, 50, 100, 200):
    for h in (5, 10, 20):
        for side in (1, -1):
            def g(s, x, n=n, h=h, side=side):
                c = x["c"]
                m = sma(c, n)
                cond = (c > m) if side > 0 else (c < m)
                out, i = [], 210
                while i < len(c) - h - 1:
                    if cond[i]:
                        out += TF(S, s, [i], side, "c", h, "c")
                        i += h
                    else:
                        i += 1
                return out
            run("C1 %s au-%s de la moyenne %d j, %d j" % ("long" if side > 0 else "short", "dessus" if side > 0 else "dessous", n, h), "tendance", {"n": n, "h": h, "side": side}, g)
# C2 cassure du plus haut / plus bas de n jours
for n in (10, 20, 55):
    for h in (5, 10, 20):
        def g2(s, x, n=n, h=h):
            c = x["c"]
            out = []
            for i in range(max(n, 30), len(c) - h - 1):
                if c[i] > x["h"][i - n:i].max():
                    out += TF(S, s, [i], 1, "c", h, "c")
                elif c[i] < x["l"][i - n:i].min():
                    out += TF(S, s, [i], -1, "c", h, "c")
            return out
        run("C2 cassure %d j, suivre %d j" % (n, h), "tendance", {"n": n, "h": h}, g2)
# C3 retour après grosse chute / grosse hausse quotidienne
for k in (2.0, 3.0):
    for h in (1, 3, 5):
        run("C3 jour en baisse > %g ATR : achat %d j" % (k, h), "retour", {"k": k, "h": h},
            lambda s, x, k=k, h=h: TF(S, s, np.where((x["c"] - np.r_[np.nan, x["c"][:-1]]) < -k * x["atrc"])[0], 1, "c", h, "c"))
        run("C3 jour en hausse > %g ATR : short %d j" % (k, h), "retour", {"k": k, "h": h},
            lambda s, x, k=k, h=h: TF(S, s, np.where((x["c"] - np.r_[np.nan, x["c"][:-1]]) > k * x["atrc"])[0], -1, "c", h, "c"))
# C4 week-end : long ou short du vendredi soir au dimanche soir (UTC)
for side in (1, -1):
    run("C4 week-end %s" % ("long" if side > 0 else "short"), "calendrier", {"side": side},
        lambda s, x, side=side: TF(S, s, np.where(((x["d"] + 3) % 7) == 4)[0], side, "c", 2, "c"))


# C5 funding extrême (historique Binance) : short quand le funding des 3 derniers jours est dans les 10 % les plus hauts (calculé sur le passé), long dans les 10 % les plus bas
def fund_daily(s, x):
    f = np.array(FR.get(s) or [], dtype=float)
    if not len(f):
        return None
    day = (f[:, 0] // 86400000).astype(int)
    m = {}
    for d_, r_ in zip(day, f[:, 1]):
        m[d_] = m.get(d_, 0) + r_
    v = np.array([m.get(d_, np.nan) for d_ in x["d"]])
    return v


for h in (1, 3, 7):
    def g5(s, x, h=h, side=-1):
        v = fund_daily(s, x)
        if v is None:
            return []
        f3 = np.convolve(np.nan_to_num(v), np.ones(3), "full")[:len(v)]
        out = []
        for i in range(400, len(v) - h - 1):
            hist = f3[i - 365:i]
            if side < 0 and f3[i] > np.quantile(hist, .9):
                out += TF(S, s, [i], -1, "c", h, "c")
            if side > 0 and f3[i] < np.quantile(hist, .1):
                out += TF(S, s, [i], 1, "c", h, "c")
        return out
    run("C5 funding 3 j dans les 10 %% hauts : short %d j" % h, "funding", {"h": h}, g5)
    run("C5 funding 3 j dans les 10 %% bas : long %d j" % h, "funding", {"h": h}, lambda s, x, h=h: g5(s, x, h, 1))

# C6 heures de la journée : choisies sur l'apprentissage, jugées sur la validation (rendement moyen de chaque heure UTC)
HR = {}
for s, a in H.items():
    t = (a[:, 0] // 1000).astype(int)
    r = a[:, 4] / a[:, 1] - 1
    yr = np.array([dt.datetime.utcfromtimestamp(v).year for v in t[::24]]).repeat(24)[:len(t)]
    hr = (t // 3600) % 24
    for per, (y0, y1) in lab.PER.items():
        if per == "final":
            continue
        m = (yr >= y0) & (yr <= y1)
        HR.setdefault(per, []).append(np.array([np.nanmean(r[m & (hr == k)]) for k in range(24)]))
ha, hv = np.mean(HR["appr"], 0), np.mean(HR["valid"], 0)
best = np.argsort(-ha)[:3]
worst = np.argsort(ha)[:3]
cost = 2 * lab.FEE_MKT
print("C6 heures les meilleures (apprentissage) :", [(int(k), round(ha[k] * 100, 3), round(hv[k] * 100, 3)) for k in best], "coût aller-retour", cost * 100)
print("C6 heures les pires (apprentissage) :", [(int(k), round(ha[k] * 100, 3), round(hv[k] * 100, 3)) for k in worst])
with open(lab.REG, "a") as f:
    f.write(json.dumps({"name": "C6 heures UTC crypto (3 meilleures, 3 pires)", "family": "heures", "appr": {"best": [float(ha[k]) for k in best]}, "valid": {"best": [float(hv[k]) for k in best]}}) + "\n")
json.dump(RES, open("/home/claude/rs/res_fam_crypto.json", "w"), ensure_ascii=False)
print("essais :", len(RES) + 1, "| passent les deux :", sum(1 for r in RES if r["appr"].get("ok") and r["valid"].get("ok")))
