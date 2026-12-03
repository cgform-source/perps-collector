"""Lot 2 : classements entre actions (momentum, retour à la moyenne), portefeuilles long/short neutres au marché.
Rééquilibrage mensuel ou hebdomadaire, coûts d'un perp (0,13 % aller-retour par jambe, funding). Règles écrites avant."""
import json, numpy as np, datetime as dt
import lab

S = lab.load_daily("yf_*.json.gz")
ETF = {"SPY", "QQQ", "IWM", "DIA", "GLD", "SLV", "USO", "UNG", "TLT", "SMH", "SOXX", "XLK", "XLF", "XLE", "XLV", "EWY", "EWJ", "FXI", "ARKK", "SOXL", "IBIT"}
STK = sorted(s for s in S if s not in ETF and not s.startswith("^") and "=" not in s and "-USD" not in s and "." not in s)
HIP3 = set(json.load(open("/home/claude/rs/hip3_under.json"))) & set(STK)
# grille commune de jours de bourse (SPY)
G = S["SPY"]["d"]
G = G[G >= int((2004 - 1970) * 365.25)]
idx = {d: i for i, d in enumerate(G)}
P = np.full((len(G), len(STK)), np.nan)
for k, s in enumerate(STK):
    x = S[s]
    for d, c in zip(x["d"], x["c"]):
        i = idx.get(d)
        if i is not None:
            P[i, k] = c
dates = [dt.date(1970, 1, 1) + dt.timedelta(int(d)) for d in G]
REG = []


def series_eval(name, fam, params, r, rdates, hold_days):
    """r : rendements nets par période (fraction). Statistiques par période d'apprentissage / validation."""
    r = np.asarray(r)
    out = {"name": name, "family": fam, "params": params}
    for per, (a, b) in lab.PER.items():
        if per == "final":
            continue
        m = np.array([a <= d.year <= b for d in rdates])
        v = r[m]
        v = v[np.isfinite(v)]
        if len(v) < 12:
            out[per] = {"n": len(v)}
            continue
        rng = np.random.default_rng(1)
        bs = [rng.choice(v, len(v)).mean() for _ in range(2000)]
        ci = [float(np.quantile(bs, .025)), float(np.quantile(bs, .975))]
        out[per] = {"n": int(len(v)), "net": round(float(v.mean()) * 100, 4), "ci": [round(c * 100, 4) for c in ci],
                    "gagn": round(float((v > 0).mean()), 3), "ok": bool(ci[0] > 0)}
    with open(lab.REG, "a") as f:
        f.write(json.dumps(dict(out, kind="serie"), ensure_ascii=False) + "\n")
    REG.append(out)
    s = lambda x: "n=%s net=%s ci=%s %s" % (x.get("n"), x.get("net"), x.get("ci"), "OK" if x.get("ok") else "")
    print("%-60s | A %s | V %s" % (name[:60], s(out["appr"]), s(out["valid"])), flush=True)
    return out


def rebal_points(freq):
    if freq == "M":
        return [i for i in range(1, len(dates)) if dates[i].month != dates[i - 1].month]   # première séance du mois
    return [i for i in range(1, len(dates)) if dates[i].weekday() < dates[i - 1].weekday()]  # première séance de la semaine


def run_xs(name, score_fn, freq, q=0.1, mode="ls", univ=None, cost_leg=0.0013):
    R = rebal_points(freq)
    cols = np.arange(len(STK)) if univ is None else np.array([k for k, s in enumerate(STK) if s in univ])
    out, od = [], []
    hold_cal = 30 if freq == "M" else 7
    for a, b in zip(R[:-1], R[1:]):
        sc = score_fn(a)          # score connu à la clôture de la séance a-1 (veille du rééquilibrage)
        if sc is None:
            continue
        sc = sc[cols]
        ok = np.isfinite(sc) & np.isfinite(P[a - 1, cols]) & np.isfinite(P[b - 1, cols])
        if ok.sum() < 20:
            continue
        c = cols[ok]
        s = sc[ok]
        k = max(2, int(len(s) * q))
        order = np.argsort(s)
        lo, hi = c[order[:k]], c[order[-k:]]
        rl = np.nanmean(P[b - 1, hi] / P[a - 1, hi] - 1)    # entrée clôture a-1, sortie clôture b-1
        rs = np.nanmean(P[b - 1, lo] / P[a - 1, lo] - 1)
        fl = lab.FUND_LONG * hold_cal
        fs = lab.FUND_SHORT * hold_cal
        if mode == "ls":
            r = 0.5 * (rl - cost_leg - fl) + 0.5 * (-rs - cost_leg + fs)
        elif mode == "long":
            r = rl - cost_leg - fl
        else:   # long du bas (retour à la moyenne) / short du haut
            r = 0.5 * (rs - cost_leg - fl) + 0.5 * (-rl - cost_leg + fs)
        out.append(r)
        od.append(dates[a])
    return series_eval(name, "classement", {"freq": freq, "q": q, "mode": mode}, out, od, hold_cal)


def ret_lag(a, n, skip=0):
    """rendement de la séance a-1-skip*21 vers a-1-n*21 (mois de 21 séances)"""
    i1, i0 = a - 1 - skip, a - 1 - n
    if i0 < 0:
        return None
    return P[i1] / P[i0] - 1


for univ, U in (("actions", None), ("sous-jacents HIP-3", HIP3)):
    run_xs("Momentum 12-1 mois, long/short déciles · " + univ, lambda a: ret_lag(a, 252, 21), "M", univ=U)
    run_xs("Momentum 6-1 mois, long/short déciles · " + univ, lambda a: ret_lag(a, 126, 21), "M", univ=U)
    run_xs("Momentum 3 mois, long/short déciles · " + univ, lambda a: ret_lag(a, 63, 0), "M", univ=U)
    run_xs("Momentum 12-1 mois, long du décile haut seul · " + univ, lambda a: ret_lag(a, 252, 21), "M", mode="long", univ=U)
    run_xs("Retour 1 mois : long perdants / short gagnants · " + univ, lambda a: ret_lag(a, 21, 0), "M", mode="rev", univ=U)
    run_xs("Retour 1 semaine : long perdants / short gagnants · " + univ, lambda a: ret_lag(a, 5, 0), "W", mode="rev", univ=U)
    run_xs("Retour 1 semaine, quintiles · " + univ, lambda a: ret_lag(a, 5, 0), "W", q=0.2, mode="rev", univ=U)

    def hi52(a):
        if a < 253:
            return None
        return P[a - 1] / np.nanmax(P[a - 253:a], axis=0)
    run_xs("Proche du plus haut 52 semaines, long/short · " + univ, hi52, "M", univ=U)

    def lowvol(a):
        if a < 64:
            return None
        r = P[a - 63:a, :][1:] / P[a - 63:a, :][:-1] - 1
        return -np.nanstd(r, axis=0)
    run_xs("Faible volatilité contre forte, long/short · " + univ, lowvol, "M", univ=U)

json.dump(REG, open("/home/claude/rs/res_fam_xs.json", "w"), ensure_ascii=False)
print("essais :", len(REG), "| passent les deux :", sum(1 for r in REG if r["appr"].get("ok") and r["valid"].get("ok")))
