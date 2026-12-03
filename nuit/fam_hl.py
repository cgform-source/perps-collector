"""Lot 5 : propre à Hyperliquid. Funding réel heure par heure, bougies journalières depuis l'ouverture de chaque marché.
Périodes : apprentissage avant le 1er mai 2026, validation mai-août 2026, test final septembre-décembre 2026 (non calculé ici)."""
import json, gzip, glob, numpy as np, datetime as dt
import lab

M, D, F, HH = {}, {}, {}, {}
for f in glob.glob("/home/claude/rs/data/hl_*.json.gz"):
    j = json.load(gzip.open(f, "rt"))
    M.update(j["meta"]); D.update(j["d"]); F.update(j["f"]); HH.update(j["h"])
DAY = 86400000
C1 = int(dt.datetime(2026, 5, 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
C2 = int(dt.datetime(2026, 9, 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
per = lambda t: "appr" if t < C1 else "valid" if t < C2 else "final"
FD = {}
for k, v in F.items():
    a = np.array(v, dtype=float)
    if len(a) < 300:
        continue
    day = (a[:, 0] // DAY).astype(int)
    s = {}
    for d_, r_ in zip(day, a[:, 1]):
        s[d_] = s.get(d_, 0.0) + r_
    FD[k] = s
PX = {}
for k, v in D.items():
    a = np.array(v, dtype=float)
    if len(a) < 40:
        continue
    PX[k] = {int(t // DAY): (o, c) for t, o, h, l, c, vv in a}
mk = sorted(set(FD) & set(PX))
print(len(mk), "marchés avec funding et prix", flush=True)
REG = []


def stat(v, days):
    v = np.array(v)
    if len(v) < 20:
        return {"n": len(v)}
    ci = lab.boot(v, np.array(days))
    return {"n": len(v), "net": round(float(v.mean()) * 100, 4), "ci": [round(c * 100, 4) for c in ci], "gagn": round(float((v > 0).mean()), 3), "ok": bool(ci[0] > 0)}


def record(name, params, rows, pf=None):
    pf = pf or (lambda d: per(d * DAY))
    out = {"name": name, "family": "hyperliquid", "params": params}
    for p in ("appr", "valid"):
        sel = [r for r in rows if pf(r[0]) == p]
        out[p] = stat([r[1] for r in sel], [r[0] for r in sel])
        if sel:
            out[p]["funding_part"] = round(float(np.mean([r[2] for r in sel])) * 100, 4)
    with open(lab.REG, "a") as f:
        f.write(json.dumps(out, ensure_ascii=False) + "\n")
    REG.append(out)
    s = lambda x: "n=%s net=%s ci=%s dont funding=%s %s" % (x.get("n"), x.get("net"), x.get("ci"), x.get("funding_part"), "OK" if x.get("ok") else "")
    print("%-62s | A %s | V %s" % (name[:62], s(out["appr"]), s(out["valid"])), flush=True)


# H0 : le funding élevé de la semaine passée reste-t-il élevé la semaine suivante ?
xs, ys = [], []
for k in mk:
    ds = sorted(FD[k])
    for i in range(14, len(ds) - 7, 7):
        a = sum(FD[k].get(ds[i] - j, 0) for j in range(1, 8))
        b = sum(FD[k].get(ds[i] + j, 0) for j in range(0, 7))
        xs.append(a); ys.append(b)
print("H0 persistance du funding sur 7 jours : corrélation", round(float(np.corrcoef(xs, ys)[0, 1]), 3), "sur", len(xs), "semaines-marché", flush=True)


def carry(univ, k, h, side_mode, min_days=20):
    """Chaque jour multiple de h : classe les marchés de l'univers par funding des 7 derniers jours ;
    side_mode 'short_haut' : short des k plus hauts ; 'long_bas' : long des k plus bas ; 'neutre' : les deux à moitié."""
    rows = []
    alld = sorted({d for m in univ for d in PX[m]})
    for d in alld[min_days::h]:
        cand = []
        for m in univ:
            if d not in PX[m] or (d + h) not in PX[m] or (d - min_days) not in PX[m]:
                continue
            f7 = sum(FD[m].get(d - j, 0) for j in range(1, 8))
            cand.append((f7, m))
        if len(cand) < 2 * k + 2:
            continue
        cand.sort()
        legs = []
        if side_mode in ("short_haut", "neutre"):
            legs += [(m, -1) for _, m in cand[-k:]]
        if side_mode in ("long_bas", "neutre"):
            legs += [(m, 1) for _, m in cand[:k]]
        tot, fu = 0.0, 0.0
        for m, s in legs:
            e = PX[m][d][0]                  # ouverture du jour d (00 h UTC)
            x = PX[m][d + h][0]
            pr = s * (x / e - 1)
            fr = -s * sum(FD[m].get(d + j, 0) for j in range(0, h))     # un short reçoit le funding positif
            tot += pr + fr - 2 * lab.FEE_MKT
            fu += fr
        rows.append((d, tot / len(legs), fu / len(legs)))
    return rows


H3 = [m for m in mk if m.startswith("xyz:")]
CR = [m for m in mk if not m.startswith("xyz:")]
for nm, U in (("HIP-3", H3), ("crypto", CR), ("tous", mk)):
    for k in (3, 5):
        for h in (7, 14):
            for sm in ("short_haut", "long_bas", "neutre"):
                record("H1 funding : %s, %d marchés, %d j · %s" % (sm, k, h, nm), {"k": k, "h": h, "mode": sm}, carry(U, k, h, sm))

# H2 : week-end des perps d'actions. Mouvement du perp pendant la fermeture (vendredi 21 h -> dimanche 23 h UTC) ;
# on joue contre ce mouvement de dimanche 23 h à lundi 15 h UTC (après l'ouverture de New York).
def hourly(m):
    a = np.array(HH.get(m) or [], dtype=float)
    return {int(t // 3600000): (o, c) for t, o, h, l, c, v in a} if len(a) else {}


rows = {}
for m in H3:
    hh = hourly(m)
    if len(hh) < 1000:
        continue
    for hk in hh:
        t = dt.datetime.fromtimestamp(hk * 3600, dt.timezone.utc)
        if t.weekday() == 6 and t.hour == 23:
            fri = hk - 50          # vendredi 21 h UTC
            mon = hk + 16          # lundi 15 h UTC
            if fri in hh and mon in hh:
                w = hh[hk][0] / hh[fri][0] - 1
                after = hh[mon][0] / hh[hk][0] - 1
                rows.setdefault(m, []).append((hk // 24, w, after))
alld = sorted(d for L in rows.values() for d, _, _ in L)
q1, q2 = alld[len(alld) // 2], alld[3 * len(alld) // 4]
PF = lambda d: "appr" if d < q1 else "valid" if d < q2 else "final"
print("H2/H3 : bougies horaires du", dt.date.fromordinal(dt.date(1970, 1, 1).toordinal() + alld[0]), "au", dt.date.fromordinal(dt.date(1970, 1, 1).toordinal() + alld[-1]), flush=True)
for th in (0.01, 0.02, 0.03):
    for side in (-1, 1):
        R = []
        for m, L in rows.items():
            for d, w, a in L:
                if abs(w) >= th:
                    s = side * np.sign(w)
                    R.append((d, s * a - 2 * lab.FEE_MKT, 0.0))
        record("H2 week-end du perp > %g %% : %s jusqu'à lundi 15 h UTC" % (th * 100, "contrer" if side < 0 else "suivre"), {"th": th, "side": side}, R, PF)

# H3 : nuits de semaine : mouvement du perp de 21 h à 13 h UTC (bourse fermée), joué jusqu'à 15 h UTC
rows2 = []
for m in H3:
    hh = hourly(m)
    for hk in hh:
        t = dt.datetime.fromtimestamp(hk * 3600, dt.timezone.utc)
        if t.weekday() in (1, 2, 3, 4) and t.hour == 13:
            a0, b0 = hk - 16, hk + 2
            if a0 in hh and b0 in hh:
                rows2.append((hk // 24, hh[hk][0] / hh[a0][0] - 1, hh[b0][0] / hh[hk][0] - 1))
for th in (0.01, 0.02):
    for side in (-1, 1):
        R = [(d, side * np.sign(w) * a - 2 * lab.FEE_MKT, 0.0) for d, w, a in rows2 if abs(w) >= th]
        record("H3 nuit du perp > %g %% : %s de 13 h à 15 h UTC" % (th * 100, "contrer" if side < 0 else "suivre"), {"th": th, "side": side}, R, PF)
json.dump(REG, open("/home/claude/rs/res_fam_hl.json", "w"), ensure_ascii=False)
print("essais :", len(REG), "| passent les deux :", sum(1 for r in REG if r["appr"].get("ok") and r["valid"].get("ok")))
