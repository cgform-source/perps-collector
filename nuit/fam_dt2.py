"""Lot 7 bis : ce que font les day traders gagnants, transformé en règle à nous et testé sur toutes les bougies 1 h Hyperliquid
(mai → décembre 2026, actions HIP-3 et cryptos). Apprentissage : 1re moitié, validation : 3e quart, test final : dernier quart (non calculé)."""
import json, glob, gzip, numpy as np
import lab

exec(open("fam_dt.py").read().split("print(len(F)")[0].split("W = set(")[0])
HH = {}
for f in glob.glob("/home/claude/rs/data/hl_*.json.gz"):
    HH.update(json.load(gzip.open(f, "rt"))["h"])
B = {}
for m, rows in HH.items():
    a = np.array(rows, dtype=float)
    if len(a) > 1500:
        x = {"t": (a[:, 0] // 3600000).astype(int), "o": a[:, 1], "h": a[:, 2], "l": a[:, 3], "c": a[:, 4], "v": a[:, 5]}
        tr = x["h"] - x["l"]
        x["atr"] = np.r_[np.full(24, np.nan), np.convolve(tr, np.ones(24) / 24, "valid")[:-1]]
        x["vm"] = np.r_[np.full(48, np.nan), np.convolve(x["v"], np.ones(48) / 48, "valid")[:-1]]
        B[m] = x
allt = sorted({int(t) for x in B.values() for t in x["t"]})
c1, c2 = allt[len(allt) // 2], allt[3 * len(allt) // 4]
per = lambda t: "appr" if t < c1 else "valid" if t < c2 else "final"
COST = 2 * lab.FEE_MKT
RES = []


def run(name, params, rule, hold, hours=None):
    P = {"appr": ([], []), "valid": ([], [])}
    for m, x in B.items():
        n = len(x["c"])
        i = 60
        while i < n - hold - 1:
            if hours is not None and int(x["t"][i] % 24) not in hours:
                i += 1
                continue
            s = rule(x, i)
            if s:
                p = per(int(x["t"][i]))
                if p != "final":
                    g = s * (x["c"][i + hold - 1] / x["o"][i] - 1)          # entrée à l'ouverture de l'heure i, sortie à la clôture de l'heure i+hold-1
                    P[p][0].append(g - COST - (lab.FUND_LONG if s > 0 else -lab.FUND_SHORT) * hold / 24)
                    P[p][1].append(int(x["t"][i]) // 24)
                i += hold
            else:
                i += 1
    out = {"name": name, "family": "daytraders", "params": params}
    for p in ("appr", "valid"):
        v, d = P[p]
        v = np.array(v)
        if len(v) < 30:
            out[p] = {"n": len(v)}
            continue
        ci = lab.boot(v, np.array(d))
        out[p] = {"n": len(v), "net": round(float(v.mean()) * 100, 4), "ci": [round(c * 100, 4) for c in ci], "gagn": round(float((v > 0).mean()), 3), "ok": bool(ci[0] > 0)}
    with open(lab.REG, "a") as f:
        f.write(json.dumps(out, ensure_ascii=False) + "\n")
    RES.append(out)
    s = lambda q: "n=%s net=%s ci=%s %s" % (q.get("n"), q.get("net"), q.get("ci"), "OK" if q.get("ok") else "")
    print("%-64s | A %s | V %s" % (name[:64], s(out["appr"]), s(out["valid"])), flush=True)


US = {13, 14, 15, 16, 17}
for vk in (1.5, 2.0, 3.0):
    for mk in (1.0, 2.0):
        for hold in (2, 4, 8):
            def mom(x, i, vk=vk, mk=mk):
                a = x["atr"][i]
                if not a > 0 or not x["vm"][i] > 0 or x["v"][i - 1] < vk * x["vm"][i]:
                    return 0
                r4 = (x["o"][i] - x["o"][i - 4]) / a
                return int(np.sign(r4)) if abs(r4) >= mk else 0
            run("D1 volume > %g× et mouvement 4 h > %g ATR : suivre %d h (heures US)" % (vk, mk, hold), {"vk": vk, "mk": mk, "hold": hold}, mom, hold, US)
            run("D1 volume > %g× et mouvement 4 h > %g ATR : suivre %d h (toutes heures)" % (vk, mk, hold), {"vk": vk, "mk": mk, "hold": hold}, mom, hold, None)
for vk in (1.5, 2.0):
    for hold in (2, 4, 8):
        def brk(x, i, vk=vk):
            if not x["vm"][i] > 0 or x["v"][i - 1] < vk * x["vm"][i]:
                return 0
            hi, lo = x["h"][i - 25:i - 1].max(), x["l"][i - 25:i - 1].min()
            if x["c"][i - 1] > hi:
                return 1
            if x["c"][i - 1] < lo:
                return -1
            return 0
        run("D2 clôture au-delà de l'extrême 24 h avec volume > %g× : suivre %d h" % (vk, hold), {"vk": vk, "hold": hold}, brk, hold, None)
json.dump(RES, open("/home/claude/rs/res_fam_dt2.json", "w"), ensure_ascii=False)
print("essais :", len(RES), "| passent les deux :", sum(1 for r in RES if r["appr"].get("ok") and r["valid"].get("ok")))
