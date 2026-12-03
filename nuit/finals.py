"""Finalistes : test final ouvert UNE fois, robustesse, statistiques de portefeuille, contrôle sur les vrais perps HIP-3.
Finalistes (passent apprentissage ET validation) :
  F3a chute 5 j > 4 ATR au-dessus MM200, achat 5 j · actions      F3b idem · sous-jacents HIP-3
  F4  RSI2 < 5 au-dessus MM200, sortie > MM5 · sous-jacents HIP-3
  P4a long 10 séances avant les résultats · actions               P4b idem · sous-jacents HIP-3"""
import json, gzip, glob, numpy as np, datetime as dt
from collections import defaultdict
import lab

S = lab.load_daily("yf_*.json.gz")
TF = lab.trades_from
HIP3 = set(json.load(open("/home/claude/rs/hip3_under.json")))
ETF = {"SPY", "QQQ", "IWM", "DIA", "GLD", "SLV", "USO", "UNG", "TLT", "SMH", "SOXX", "XLK", "XLF", "XLE", "XLV", "EWY", "EWJ", "FXI", "ARKK", "SOXL", "IBIT"}
IDX = {"^GSPC", "^NDX", "^RUT", "GC=F", "SI=F", "CL=F", "BZ=F", "NG=F", "HG=F", "BTC-USD", "ETH-USD", "SOL-USD"}
STK = sorted(s for s in S if s not in ETF and s not in IDX and not s.startswith("^") and "=" not in s and "-USD" not in s and "." not in s)
H3 = sorted(HIP3 & set(S))


def sma(c, n):
    out = np.full(len(c), np.nan)
    cs = np.cumsum(np.r_[0, c])
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def rsi(c, n=2):
    d = np.diff(c, prepend=c[0])
    up, dn = np.maximum(d, 0), np.maximum(-d, 0)
    a = 1 / n
    ru, rd = np.zeros(len(c)), np.zeros(len(c))
    for i in range(1, len(c)):
        ru[i] = ru[i - 1] * (1 - a) + up[i] * a
        rd[i] = rd[i - 1] * (1 - a) + dn[i] * a
    return 100 - 100 / (1 + ru / np.maximum(rd, 1e-12))


def g3(s, x):
    c = x["c"]
    drop = np.r_[np.full(5, np.nan), c[5:] - c[:-5]] < -4 * x["atrc"]
    drop &= c > sma(c, 200)
    idx = np.where(drop)[0]
    return TF(S, s, idx[idx > 220], 1, "c", 5, "c")


def g4(s, x):
    c = x["c"]
    r2, m200, m5 = rsi(c, 2), sma(c, 200), sma(c, 5)
    out, i = [], 220
    while i < len(c) - 11:
        if r2[i] < 5 and c[i] > m200[i]:
            j = i + 1
            while j < i + 10 and c[j] <= m5[j]:
                j += 1
            out += TF(S, s, [i], 1, "c", j - i, "c")
            i = j + 1
        else:
            i += 1
    return out


E = {}
for f in glob.glob("/home/claude/rs/data/earn_*.json.gz"):
    E.update(json.load(gzip.open(f, "rt")))
pos = {s: {int(d): i for i, d in enumerate(x["d"])} for s, x in S.items()}
EVI = defaultdict(list)
for d, rows in E.items():
    dd = (dt.date.fromisoformat(d) - dt.date(1970, 1, 1)).days
    for r in rows or []:
        if r[0] in S and dd in pos[r[0]]:
            EVI[r[0]].append(pos[r[0]][dd])


def gp4(s, x):
    return TF(S, s, [i - 11 for i in EVI.get(s, []) if i - 11 > 220 and i + 1 < len(x["c"])], 1, "c", 10, "c")


P_STK = {"appr": (2005, 2016), "valid": (2017, 2021), "final": (2022, 2026)}
P_ERN = {"appr": (2015, 2019), "valid": (2020, 2022), "final": (2023, 2026)}
FIN = [("F3a chute 5 j > 4 ATR au-dessus MM200, achat 5 j · actions", g3, STK, P_STK),
       ("F3b chute 5 j > 4 ATR au-dessus MM200, achat 5 j · sous-jacents HIP-3", g3, H3, P_STK),
       ("F4 RSI2 < 5 au-dessus MM200, sortie > MM5 · sous-jacents HIP-3", g4, H3, P_STK),
       ("P4a long 10 séances avant les résultats · actions", gp4, STK, P_ERN),
       ("P4b long 10 séances avant les résultats · sous-jacents HIP-3", gp4, H3, P_ERN),
       ("contrôle ETF/indices : F3 chute 5 j > 4 ATR au-dessus MM200, 5 j", g3, sorted((ETF | IDX) & set(S)), P_STK),
       ("contrôle ETF/indices : F4 RSI2 < 5", g4, sorted((ETF | IDX) & set(S)), P_STK)]


def portfolio(T, slots=5, cap=5000.0, lev=1.0):
    """Portefeuille exécutable à la main : au plus `slots` positions à la fois, chacune cap*lev/slots ; signaux pris dans l'ordre, ignorés si plein."""
    T = sorted(T, key=lambda t: (t[1], t[0]))
    busy, pnl = [], defaultdict(float)
    taken = 0
    for t in T:
        d0, d1 = int(t[1]), int(t[1]) + int(round((t[6] - t[5]) * 7 / 5)) + 1   # durée en jours calendaires approx.
        busy = [b for b in busy if b > d0]
        if len(busy) >= slots:
            continue
        busy.append(d1)
        taken += 1
        pnl[d1] += cap * lev / slots * t[4]
    if not pnl:
        return {}
    days = np.arange(min(pnl), max(pnl) + 1)
    daily = np.array([pnl.get(int(d), 0.0) for d in days])
    eq = cap + np.cumsum(daily)
    dd = float(np.max(np.maximum.accumulate(eq) - eq))
    wk = defaultdict(float)
    for d, v in pnl.items():
        wk[(d + 3) // 7] += v
    wv = np.array([wk.get(w, 0.0) for w in range((int(days[0]) + 3) // 7, (int(days[-1]) + 3) // 7 + 1)])
    act = wv[wv != 0]
    streak = cur = 0
    for v in act:
        cur = cur + 1 if v < 0 else 0
        streak = max(streak, cur)
    mo = defaultdict(float)
    for d, v in pnl.items():
        t = dt.date(1970, 1, 1) + dt.timedelta(days=int(d))
        mo[(t.year, t.month)] += v
    mv = np.array(list(mo.values()))
    return {"trades_pris": taken, "trades_sem": round(taken / max(1, len(wv)), 2), "usd_jour": round(float(daily.sum() / len(days)), 2),
            "sem_gagnantes": round(float((act > 0).mean()), 2) if len(act) else None, "pire_serie_sem_perdantes": streak,
            "pire_baisse_usd": round(dd, 0), "pire_baisse_pct": round(dd / cap * 100, 1), "mois_positifs": round(float((mv > 0).mean()), 2)}


OUT = []
for name, gen, U, P in FIN:
    lab.PER = P
    T = []
    for s in U:
        try:
            T += gen(s, S[s])
        except Exception:
            pass
    r = lab.evaluate(name, "finaliste", {"periodes": P}, T, S, final=True)
    print(lab.short(r), flush=True)
    Tf = [t for t in T if lab.per_of(t[1]) == "final"]
    rob = {}
    if len(Tf) >= 20:
        net = np.array([t[4] for t in Tf])
        byday = defaultdict(float)
        bysym = defaultdict(float)
        for t in Tf:
            byday[t[1]] += t[4]
            bysym[t[0]] += t[4]
        bd, bs = max(byday, key=byday.get), max(bysym, key=bysym.get)
        rob["sans_meilleur_jour"] = round(float(np.mean([t[4] for t in Tf if t[1] != bd])) * 100, 3)
        rob["sans_meilleur_actif"] = round(float(np.mean([t[4] for t in Tf if t[0] != bs])) * 100, 3) if len({t[0] for t in Tf}) > 1 else None
        rob["meilleur_actif"] = bs
        by_y = defaultdict(list)
        for t in Tf:
            by_y[1970 + int(t[1] // 365.2425)].append(t[4])
        rob["par_annee"] = {y: round(float(np.mean(v)) * 100, 3) for y, v in sorted(by_y.items())}
        rob["portefeuille_final_5_places"] = portfolio(Tf)
        rob["portefeuille_final_5_places_levier2"] = portfolio(Tf, lev=2.0)
        rob["portefeuille_toutes_periodes"] = portfolio(T)
    r["robustesse"] = rob
    print("   ", json.dumps(rob, ensure_ascii=False), flush=True)
    OUT.append(r)
json.dump(OUT, open("/home/claude/rs/res_finals.json", "w"), ensure_ascii=False, default=str)
