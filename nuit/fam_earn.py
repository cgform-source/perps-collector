"""Lot 6 (P2, écart à l'ouverture, abandonné : heure de publication absente avant 2026)
Lot 6 : autour des résultats d'entreprise (calendrier Nasdaq depuis 2015 : date, avant ou après séance, BPA, prévision, surprise).
Jour de réaction : le jour même si publication avant l'ouverture, le lendemain si après la clôture. Règles écrites avant."""
import json, gzip, glob, numpy as np, datetime as dt
import lab

S = lab.load_daily("yf_*.json.gz")
lab.PER = {"appr": (2015, 2019), "valid": (2020, 2022), "final": (2023, 2026)}
HIP3 = set(json.load(open("/home/claude/rs/hip3_under.json")))
E = {}
for f in glob.glob("/home/claude/rs/data/earn_*.json.gz"):
    E.update(json.load(gzip.open(f, "rt")))
EV = []   # (sym, reaction index, surprise %)
pos = {s: {int(d): i for i, d in enumerate(x["d"])} for s, x in S.items()}


def num(v):
    try:
        v = str(v).replace("$", "").replace(",", "").strip()
        neg = v.startswith("(")
        v = float(v.strip("()"))
        return -v if neg else v
    except Exception:
        return None


for d, rows in E.items():
    if not rows:
        continue
    dd = (dt.date.fromisoformat(d) - dt.date(1970, 1, 1)).days
    for r in rows:
        sym, tm = r[0], r[1]
        if sym not in S:
            continue
        i = pos[sym].get(dd)
        if i is None:
            continue
        # heure de publication rarement fournie dans l'historique : on travaille sur 2 séances (jour J et J+1),
        # toute décision est prise à la clôture de J+1, quand la réaction est connue quel que soit l'horaire
        j = i + 1
        if j < 220 or j + 21 >= len(S[sym]["c"]):
            continue
        EV.append((sym, j, num(r[4]), i))
print("événements :", len(EV), "actions :", len({e[0] for e in EV}), flush=True)
U = {"actions": None, "sous-jacents HIP-3": HIP3}
RES = []
TF = lab.trades_from


def run(name, gen, univ):
    T = []
    for sym, j, sp, tm in EV:
        if U[univ] is not None and sym not in U[univ]:
            continue
        x = S[sym]
        i = tm
        gap = np.nan
        day = (x["c"][j] - x["c"][i - 1]) / x["atr"][i] if x["atr"][i] > 0 else np.nan
        T += gen(sym, x, j, gap, day, sp) or []
    r = lab.evaluate(name + " · " + univ, "resultats", {"univers": univ}, T, S)
    RES.append(r)
    print(lab.short(r), flush=True)


for univ in U:
    for g in (1.0, 2.0):
        for h in (5, 10, 20):
            run("P1 réaction > %g ATR : suivre %d j (entrée clôture)" % (g, h), lambda s, x, j, gap, day, sp, g=g, h=h: TF(S, s, [j], int(np.sign(day)), "c", h, "c") if abs(day) >= g else [], univ)
    for th in (5.0, 15.0):
        for h in (10, 20):
            run("P3 surprise > %g %% et jour dans le même sens : suivre %d j" % (th, h),
                lambda s, x, j, gap, day, sp, th=th, h=h: TF(S, s, [j], int(np.sign(sp)), "c", h, "c") if sp is not None and abs(sp) >= th and np.sign(sp) == np.sign(day) else [], univ)
    for h in (5, 10):
        run("P4 avant les résultats : long %d séances, sortie à la clôture de la veille de l'annonce" % h, lambda s, x, j, gap, day, sp, h=h: TF(S, s, [j - 2 - h], 1, "c", h, "c"), univ)
    run("P5 réaction > 3 ATR : contrer 5 j", lambda s, x, j, gap, day, sp: TF(S, s, [j], -int(np.sign(day)), "c", 5, "c") if abs(day) >= 3 else [], univ)
json.dump(RES, open("/home/claude/rs/res_fam_earn.json", "w"), ensure_ascii=False)
print("essais :", len(RES), "| passent les deux :", sum(1 for r in RES if r["appr"].get("ok") and r["valid"].get("ok")))
