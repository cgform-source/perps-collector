"""Lot 4 : dans la journée, vraies actions sous-jacentes des perps HIP-3 (bougies 1 h Yahoo, ~2 ans).
Périodes : apprentissage = 12 premiers mois, validation = 6 mois suivants, test final = 6 derniers mois (non calculé ici)."""
import json, gzip, glob, numpy as np, datetime as dt
from zoneinfo import ZoneInfo
import lab

NY = ZoneInfo("America/New_York")
H = {}
for f in glob.glob("/home/claude/rs/data/yfh_*.json.gz"):
    H.update(json.load(gzip.open(f, "rt")))
DAYS = {}   # sym -> liste de journées : [date, o(9h30), barres...]
for s, rows in H.items():
    if s.endswith(("=X", "=F")) or s.startswith("^") or s in ("DX-Y.NYB",) or "." in s:
        continue
    by = {}
    for t, o, h, l, c, v in rows:
        d = dt.datetime.fromtimestamp(t, NY)
        if not (9 <= d.hour < 16):
            continue
        by.setdefault(d.date(), []).append((d.hour + d.minute / 60, o, h, l, c, v))
    L = []
    for d in sorted(by):
        b = sorted(by[d])
        if len(b) >= 6 and abs(b[0][0] - 9.5) < 0.01:
            L.append((d, np.array(b)))
    if len(L) > 300:
        DAYS[s] = L
allD = sorted({d for L in DAYS.values() for d, _ in L})
cut1, cut2 = allD[int(len(allD) * 0.5)], allD[int(len(allD) * 0.75)]
print(len(DAYS), "actions", allD[0], cut1, cut2, allD[-1], flush=True)
COST = 2 * lab.FEE_MKT
RES = []


def per(d):
    return "appr" if d < cut1 else "valid" if d < cut2 else "final"


def stat(v, days):
    v = np.array(v)
    if len(v) < 30:
        return {"n": len(v)}
    ci = lab.boot(v, np.array([d.toordinal() for d in days]))
    return {"n": len(v), "net": round(float(v.mean()) * 100, 4), "ci": [round(c * 100, 4) for c in ci], "gagn": round(float((v > 0).mean()), 3), "ok": bool(ci[0] > 0)}


def run(name, fam, params, fn):
    """fn(sym, jour, barres, atr_journalier, prev_close) -> liste de rendements bruts (signés)"""
    P = {"appr": ([], []), "valid": ([], [])}
    R = {"appr": [], "valid": []}
    for s, L in DAYS.items():
        rng = [b[:, 2].max() - b[:, 3].min() for _, b in L]
        for k in range(15, len(L)):
            d, b = L[k]
            p = per(d)
            if p == "final":
                continue
            a = float(np.mean(rng[k - 14:k]))
            pc = L[k - 1][1][-1, 4]
            for g in fn(s, d, b, a, pc) or []:
                P[p][0].append(g - COST)
                P[p][1].append(d)
                R[p].append(g)
    out = {"name": name, "family": fam, "params": params, "appr": stat(*P["appr"]), "valid": stat(*P["valid"])}
    for k in ("appr", "valid"):
        if out[k].get("n", 0) >= 30:
            out[k]["brut"] = round(float(np.mean(R[k])) * 100, 4)
    with open(lab.REG, "a") as f:
        f.write(json.dumps(out, ensure_ascii=False) + "\n")
    RES.append(out)
    s = lambda x: "n=%s net=%s brut=%s ci=%s %s" % (x.get("n"), x.get("net"), x.get("brut"), x.get("ci"), "OK" if x.get("ok") else "")
    print("%-58s | A %s | V %s" % (name[:58], s(out["appr"]), s(out["valid"])), flush=True)


# I1 : la première heure donne le sens du reste de la journée ?
for k in (0.25, 0.5, 1.0):
    for side in (1, -1):
        def i1(s, d, b, a, pc, k=k, side=side):
            m = b[0, 4] - b[0, 1]
            if abs(m) < k * a:
                return []
            return [side * np.sign(m) * (b[-1, 4] / b[0, 4] - 1)]
        run("I1 1re heure > %g ATR : %s jusqu'à la clôture" % (k, "suivre" if side > 0 else "contrer"), "intraday", {"k": k, "side": side}, i1)
# I2 : le mouvement jusqu'à 15 h donne le sens de la dernière heure ?
for k in (0.5, 1.0):
    for side in (1, -1):
        def i2(s, d, b, a, pc, k=k, side=side):
            j = [i for i in range(len(b)) if abs(b[i, 0] - 15.5) < 0.01]
            if not j:
                return []
            j = j[0]
            m = b[j - 1, 4] - pc
            if abs(m) < k * a:
                return []
            return [side * np.sign(m) * (b[j, 4] / b[j - 1, 4] - 1)]
        run("I2 jour > %g ATR à 15 h 30 : %s la dernière demi-heure" % (k, "suivre" if side > 0 else "contrer"), "intraday", {"k": k, "side": side}, i2)
# I3 : écart d'ouverture puis 1re heure contre l'écart -> suivre la 1re heure ?
for g in (0.5, 1.0):
    for side in (1, -1):
        def i3(s, d, b, a, pc, g=g, side=side):
            gp = b[0, 1] - pc
            m = b[0, 4] - b[0, 1]
            if abs(gp) < g * a or np.sign(m) == np.sign(gp) or abs(m) < 0.2 * a:
                return []
            return [side * np.sign(m) * (b[-1, 4] / b[0, 4] - 1)]
        run("I3 écart > %g ATR puis 1re heure contraire : %s" % (g, "suivre la 1re heure" if side > 0 else "suivre l'écart"), "intraday", {"g": g, "side": side}, i3)
# I4 : écart d'ouverture seul, entrée à 10 h 30 (après la volatilité de l'ouverture)
for g in (0.5, 1.0, 2.0):
    for side in (1, -1):
        def i4(s, d, b, a, pc, g=g, side=side):
            gp = b[0, 1] - pc
            if abs(gp) < g * a:
                return []
            return [side * np.sign(gp) * (b[-1, 4] / b[0, 4] - 1)]
        run("I4 écart > %g ATR, entrée 10 h 30 : %s l'écart" % (g, "suivre" if side > 0 else "contrer"), "intraday", {"g": g, "side": side}, i4)
# I5 : cassure du range de la 1re heure (entrée au prix de cassure, sortie clôture, stop de l'autre côté du range)
for side in (1, -1):
    def i5(s, d, b, a, pc, side=side):
        hi, lo = b[0, 2], b[0, 3]
        if hi - lo < 0.1 * a:
            return []
        for i in range(1, len(b)):
            if b[i, 2] > hi and b[i, 3] < lo:
                return []
            if b[i, 2] > hi:
                e = hi
                sl = lo
                ex = sl if b[i + 1:, 3].min(initial=1e18) <= sl else b[-1, 4]
                return [side * (ex / e - 1)]
            if b[i, 3] < lo:
                e = lo
                sl = hi
                ex = sl if b[i + 1:, 2].max(initial=-1) >= sl else b[-1, 4]
                return [side * (e / ex - 1)]
        return []
    run("I5 cassure du range de la 1re heure : %s" % ("suivre" if side > 0 else "contrer"), "intraday", {"side": side}, i5)
json.dump(RES, open("/home/claude/rs/res_fam_intra.json", "w"), ensure_ascii=False)
print("essais :", len(RES), "| passent les deux :", sum(1 for r in RES if r["appr"].get("ok") and r["valid"].get("ok")))
