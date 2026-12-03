"""Lot 1 de la nuit : règles sur bougies journalières de vraies actions, ETF, indices et matières (2005 → 2026).
Toutes les règles et leurs réglages sont écrits ici AVANT de lancer. Le test final (2022-2026) n'est pas calculé ici."""
import json, sys, numpy as np
import lab

S = lab.load_daily("yf_*.json.gz")
ETF = {"SPY", "QQQ", "IWM", "DIA", "GLD", "SLV", "USO", "UNG", "TLT", "SMH", "SOXX", "XLK", "XLF", "XLE", "XLV", "EWY", "EWJ", "FXI", "ARKK", "SOXL", "IBIT"}
IDX = {"^GSPC", "^NDX", "^RUT", "GC=F", "SI=F", "CL=F", "BZ=F", "NG=F", "HG=F", "BTC-USD", "ETH-USD", "SOL-USD"}
HIP3 = set(json.load(open("/home/claude/rs/hip3_under.json"))) if len(sys.argv) < 2 else set()
STK = {s for s in S if s not in ETF and s not in IDX and not s.startswith("^") and "=" not in s and "-USD" not in s and "." not in s}
U = {"actions": sorted(STK), "etf_indices": sorted((ETF | IDX) & set(S)), "sous-jacents HIP-3": sorted(HIP3 & set(S))}
print({k: len(v) for k, v in U.items()}, flush=True)
RES = []


def run(name, fam, params, gen, univ):
    T = []
    for s in U[univ]:
        try:
            T += gen(s, S[s])
        except Exception as e:
            pass
    r = lab.evaluate("%s · %s" % (name, univ), fam, dict(params, univers=univ), T, S)
    RES.append(r)
    print(lab.short(r), flush=True)


def sma(c, n):
    out = np.full(len(c), np.nan)
    cs = np.cumsum(np.r_[0, c])
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def rsi(c, n=2):
    d = np.diff(c, prepend=c[0])
    up, dn = np.maximum(d, 0), np.maximum(-d, 0)
    au, ad = np.zeros(len(c)), np.zeros(len(c))
    for i in range(1, len(c)):
        au[i] = (au[i - 1] * (n - 1) + up[i]) / n
        ad[i] = (ad[i - 1] * (n - 1) + dn[i]) / n
    return 100 - 100 / (1 + au / np.maximum(ad, 1e-12))


def rolling_max(c, n):
    from numpy.lib.stride_tricks import sliding_window_view as sw
    out = np.full(len(c), np.nan)
    if len(c) >= n:
        out[n - 1:] = sw(c, n).max(1)
    return out


def rolling_min(c, n):
    from numpy.lib.stride_tricks import sliding_window_view as sw
    out = np.full(len(c), np.nan)
    if len(c) >= n:
        out[n - 1:] = sw(c, n).min(1)
    return out


TF = lab.trades_from
UNIVS = ["actions", "etf_indices", "sous-jacents HIP-3"]

# ---------- F1 : la nuit (clôture -> ouverture suivante)
for univ in UNIVS:
    run("F1 nuit, toujours long", "nuit", {}, lambda s, x: TF(S, s, np.arange(220, len(x["c"]) - 2), 1, "c", 1, "o"), univ)
    run("F1 nuit long après séance en baisse > 1 ATR", "nuit", {"k": 1}, lambda s, x: TF(S, s, np.where((x["c"] - x["o"]) < -1.0 * x["atrc"])[0], 1, "c", 1, "o"), univ)
    run("F1 nuit long après séance en baisse > 2 ATR", "nuit", {"k": 2}, lambda s, x: TF(S, s, np.where((x["c"] - x["o"]) < -2.0 * x["atrc"])[0], 1, "c", 1, "o"), univ)
    run("F1 nuit short après séance en hausse > 2 ATR", "nuit", {"k": 2}, lambda s, x: TF(S, s, np.where((x["c"] - x["o"]) > 2.0 * x["atrc"])[0], -1, "c", 1, "o"), univ)
    run("F1 nuit du vendredi (week-end) long", "nuit", {}, lambda s, x: TF(S, s, np.where(((x["d"] + 3) % 7) == 4)[0], 1, "c", 1, "o"), univ)

# ---------- F2 : la séance (ouverture -> clôture) après un écart d'ouverture
for univ in UNIVS:
    for g in (1.0, 2.0):
        def gap(s, x, g=g, side=-1, sign=1):
            gp = np.r_[np.nan, (x["o"][1:] - x["c"][:-1])] / x["atr"]
            idx = np.where(sign * gp > g)[0] - 1     # décision : connue à l'ouverture du jour i+1 ; entrée 'o' = ouverture i+1
            return TF(S, s, idx[idx > 220], side, "o", 0, "c")
        run("F2 écart haussier > %g ATR : vendre l'ouverture" % g, "ecart", {"g": g}, lambda s, x, g=g: gap(s, x, g, -1, 1), univ)
        run("F2 écart haussier > %g ATR : acheter l'ouverture" % g, "ecart", {"g": g}, lambda s, x, g=g: gap(s, x, g, 1, 1), univ)
        run("F2 écart baissier > %g ATR : acheter l'ouverture" % g, "ecart", {"g": g}, lambda s, x, g=g: gap(s, x, g, 1, -1), univ)
        run("F2 écart baissier > %g ATR : vendre l'ouverture" % g, "ecart", {"g": g}, lambda s, x, g=g: gap(s, x, g, -1, -1), univ)

# ---------- F3 : retour à la moyenne après une chute (quelques jours)
for univ in UNIVS:
    for n, k in ((1, 2.0), (3, 3.0), (5, 4.0)):
        for h in (1, 3, 5, 10):
            for filt in ("aucun", "au-dessus MM200"):
                def g3(s, x, n=n, k=k, h=h, filt=filt):
                    c = x["c"]
                    drop = np.r_[np.full(n, np.nan), c[n:] - c[:-n]] < -k * x["atrc"]
                    if filt != "aucun":
                        drop &= c > sma(c, 200)
                    idx = np.where(drop)[0]
                    idx = idx[idx > 220]
                    return TF(S, s, idx, 1, "c", h, "c")
                run("F3 chute %d j > %g ATR, achat, %d j, %s" % (n, k, h, filt), "retour", {"n": n, "k": k, "h": h, "f": filt}, g3, univ)

# ---------- F4 : RSI(2) très bas au-dessus de la MM200, sortie au-dessus de la MM5 (max 10 jours)
for univ in UNIVS:
    for th in (5, 10):
        def g4(s, x, th=th):
            c = x["c"]
            r2, m200, m5 = rsi(c, 2), sma(c, 200), sma(c, 5)
            out, i = [], 220
            while i < len(c) - 11:
                if r2[i] < th and c[i] > m200[i]:
                    j = i + 1
                    while j < i + 10 and c[j] <= m5[j]:
                        j += 1
                    out += TF(S, s, [i], 1, "c", j - i, "c")
                    i = j + 1
                else:
                    i += 1
            return out
        run("F4 RSI2 < %d au-dessus MM200, sortie > MM5" % th, "rsi2", {"th": th}, g4, univ)

# ---------- F5 : suivre la tendance (cassure du plus haut de n jours, sortie après h jours)
for univ in UNIVS:
    for n in (20, 55, 252):
        for h in (10, 20, 40):
            def g5(s, x, n=n, h=h):
                c = x["c"]
                mx = rolling_max(c, n)
                idx = np.where((c >= mx) & (np.r_[np.nan, mx[:-1]] > np.r_[np.nan, c[:-1]]))[0]
                return TF(S, s, idx[idx > 260], 1, "c", h, "c")
            run("F5 nouveau plus haut %d j, long %d j" % (n, h), "tendance", {"n": n, "h": h}, g5, univ)
            def g5b(s, x, n=n, h=h):
                c = x["c"]
                mn = rolling_min(c, n)
                idx = np.where((c <= mn) & (np.r_[np.nan, mn[:-1]] < np.r_[np.nan, c[:-1]]))[0]
                return TF(S, s, idx[idx > 260], -1, "c", h, "c")
            run("F5 nouveau plus bas %d j, short %d j" % (n, h), "tendance", {"n": n, "h": h}, g5b, univ)


# ---------- F6 : tournant du mois (entrée clôture de l'avant-dernière séance, sortie clôture de la 3e séance)
def month_idx(x):
    m = ((x["d"] / 365.2425 * 12)).astype(int)  # mois approximatif, recalé ci-dessous par dates réelles
    import datetime as dt
    mm = np.array([(dt.date(1970, 1, 1) + dt.timedelta(int(v))).month for v in x["d"]])
    last = np.where(mm[1:] != mm[:-1])[0]      # dernière séance du mois
    return last


for univ in UNIVS:
    for (a, b) in ((1, 3), (0, 3), (1, 1), (3, 0)):
        def g6(s, x, a=a, b=b):
            L = month_idx(x)
            idx = L - a
            idx = idx[(idx > 220) & (idx + a + b < len(x["c"]))]
            out = []
            for i in idx:
                out += TF(S, s, [i], 1, "c", a + b if a + b > 0 else 1, "c")
            return out
        run("F6 tournant du mois : %d séance(s) avant, %d après" % (a, b), "calendrier", {"a": a, "b": b}, g6, univ)


# ---------- F7 : veille de jour férié (séance suivie d'une fermeture de plus de 3 jours calendaires hors week-end)
for univ in UNIVS:
    def g7(s, x):
        d = x["d"]
        gap = np.r_[d[1:] - d[:-1], 1]
        wd = (d + 3) % 7  # 0 = lundi
        idx = np.where(((gap >= 2) & (wd != 4)) | ((gap >= 4) & (wd == 4)))[0]
        return TF(S, s, idx[idx > 220], 1, "c", 1, "c")
    run("F7 veille de jour férié, long 1 séance", "calendrier", {}, g7, univ)


# ---------- F8 : semaine de l'échéance des options (3e vendredi), long du lundi au vendredi
def third_friday_weeks(x):
    import datetime as dt
    D = [dt.date(1970, 1, 1) + dt.timedelta(int(v)) for v in x["d"]]
    idx = []
    for i, d in enumerate(D):
        if d.weekday() == 4 and 15 <= d.day <= 21:
            k = i
            while k > 0 and (D[i] - D[k - 1]).days <= 4:
                k -= 1
            if k - 1 > 220:
                idx.append((k - 1, i - (k - 1)))
    return idx


for univ in UNIVS:
    def g8(s, x):
        out = []
        for i, h in third_friday_weeks(x):
            out += TF(S, s, [i], 1, "c", h, "c")
        return out
    run("F8 semaine d'échéance des options, long", "calendrier", {}, g8, univ)


# ---------- F9 : pic de peur (VIX > 1,2 × sa moyenne 10 j) : achat, sortie après h jours
if "^VIX" in S:
    V = S["^VIX"]
    vmap = dict(zip(V["d"], V["c"] / sma(V["c"], 10)))
    for univ in UNIVS:
        for th in (1.15, 1.3):
            for h in (3, 5, 10):
                def g9(s, x, th=th, h=h):
                    r = np.array([vmap.get(d, np.nan) for d in x["d"]])
                    idx = np.where(r > th)[0]
                    idx = idx[idx > 220]
                    # une seule entrée par épisode : jours séparés d'au moins h
                    keep, last = [], -999
                    for i in idx:
                        if i - last > h:
                            keep.append(i)
                            last = i
                    return TF(S, s, keep, 1, "c", h, "c")
                run("F9 VIX > %.2f × moyenne 10 j, long %d j" % (th, h), "peur", {"th": th, "h": h}, g9, univ)

# ---------- F10 : journée étroite (NR7) puis cassure le lendemain, dans le sens de la cassure, sortie clôture
for univ in UNIVS:
    def g10(s, x):
        rng = x["h"] - x["l"]
        from numpy.lib.stride_tricks import sliding_window_view as sw
        nr7 = np.r_[np.full(6, False), sw(rng, 7).argmin(1) == 6]
        out = []
        for i in np.where(nr7)[0]:
            if i < 220 or i + 2 >= len(x["c"]):
                continue
            # le lendemain : on ne sait pas dans quel sens ça casse à l'ouverture -> entrée à la clôture du jour de cassure
            j = i + 1
            if x["c"][j] > x["h"][i]:
                out += TF(S, s, [j], 1, "c", 3, "c")
            elif x["c"][j] < x["l"][i]:
                out += TF(S, s, [j], -1, "c", 3, "c")
        return out
    run("F10 NR7 puis clôture au-delà, suivre 3 j", "range", {}, g10, univ)

json.dump(RES, open("/home/claude/rs/res_fam_daily.json", "w"), ensure_ascii=False)
print("essais :", len(RES), "| passent apprentissage ET validation :", sum(1 for r in RES if r["appr"].get("ok") and r["valid"].get("ok")))
