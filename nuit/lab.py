"""Laboratoire de la mission de nuit (hors production). Bougies journalières, trades générés par règles écrites d'avance,
coûts réels d'un perp Hyperliquid, trois périodes, référence au hasard, registre de tous les essais."""
import json, gzip, glob, os, time, math
import numpy as np

D = "/home/claude/rs/data"
REG = "/home/claude/rs/trials.jsonl"
FEE_MKT = 0.00045 + 0.0002      # par ordre au marché (frais + glissement)
FEE_LMT = 0.00015               # par ordre limite
FUND_LONG = 0.0002              # payé par un long, par jour calendaire
FUND_SHORT = 0.0001             # reçu par un short, par jour calendaire (prudence : la moitié)
# périodes (année d'entrée) : apprentissage, validation, test final
PER = {"appr": (2005, 2016), "valid": (2017, 2021), "final": (2022, 2026)}


def per_of(day):
    y = 1970 + int(day // 365.2425)
    for k, (a, b) in PER.items():
        if a <= y <= b:
            return k
    return None


def load_daily(pattern="yf_*.json.gz", min_n=500):
    S = {}
    for f in sorted(glob.glob(os.path.join(D, pattern))):
        for k, v in json.load(gzip.open(f, "rt")).items():
            if len(v) >= min_n:
                a = np.array(v, dtype=float)
                # nettoyage : prix nuls ou sauts aberrants (>60 % sur une séance pour un indice/ETF) laissés tels quels mais signalés
                good = (a[:, 1] > 0) & (a[:, 2] > 0) & (a[:, 3] > 0) & (a[:, 4] > 0)
                a = a[good]
                S[k] = {"d": a[:, 0].astype(int), "o": a[:, 1], "h": a[:, 2], "l": a[:, 3], "c": a[:, 4], "v": a[:, 5]}
    for s, x in S.items():
        c = x["c"]
        pc = np.r_[c[0], c[:-1]]
        tr = np.maximum(x["h"] - x["l"], np.maximum(abs(x["h"] - pc), abs(x["l"] - pc)))
        atr = np.convolve(tr, np.ones(14) / 14, "full")[:len(tr)]
        atr[:14] = np.nan
        x["atr"] = np.r_[np.nan, atr[:-1]]          # connu à l'ouverture du jour i (jusqu'à la veille)
        x["atrc"] = atr                              # connu à la clôture du jour i
        x["ret"] = np.r_[np.nan, c[1:] / c[:-1] - 1]
    return S


def px_at(x, j, t):
    return x["o"][j] if t == "o" else x["c"][j]


ADJ = {("c", "c"): 0.0, ("o", "o"): 0.0, ("c", "o"): -0.73, ("o", "c"): 0.27}


def trades_from(S, sym, idx, side, entry="c", hold=1, exit_="c", stop_atr=None, tp_atr=None, fees=("mkt", "mkt")):
    """idx : jours de décision (tout est connu à la clôture du jour i). entry 'c' = clôture du jour i, 'o' = ouverture du jour i+1.
    Sortie au jour d'entrée + hold, à la clôture ('c') ou à l'ouverture ('o'). Stop / cible en ATR sur les extrêmes journaliers, stop prioritaire."""
    x = S[sym]
    n = len(x["c"])
    out = []
    for i in idx:
        j0 = i if entry == "c" else i + 1
        j1 = j0 + hold
        if j1 >= n or (j1 == j0 and not (entry == "o" and exit_ == "c")):
            continue
        e = px_at(x, j0, entry)
        px, jj = px_at(x, j1, exit_), j1
        a = x["atrc"][i]
        if (stop_atr or tp_atr) and a > 0:
            st = e - side * stop_atr * a if stop_atr else None
            tp = e + side * tp_atr * a if tp_atr else None
            for k in range(j0 + (1 if entry == "c" else 0), j1 + 1):
                if st is not None and ((x["l"][k] <= st) if side > 0 else (x["h"][k] >= st)):
                    px, jj = (min(st, x["o"][k]) if side > 0 else max(st, x["o"][k])) if k > j0 else st, k
                    break
                if tp is not None and ((x["h"][k] >= tp) if side > 0 else (x["l"][k] <= tp)):
                    px, jj = tp, k
                    break
        g = side * (px / e - 1)
        if not np.isfinite(g) or abs(g) > 0.6:      # division d'action non ajustée ou donnée aberrante
            continue
        cal = max(0.1, (x["d"][jj] - x["d"][j0]) + ADJ[(entry, exit_)])
        f = (FEE_MKT if fees[0] == "mkt" else FEE_LMT) + (FEE_MKT if fees[1] == "mkt" else FEE_LMT)
        fund = FUND_LONG * cal if side > 0 else -FUND_SHORT * cal
        out.append((sym, int(x["d"][i]), side, g, g - f - fund, j0, j1, entry, exit_, f + fund))
    return out


def rand_like(S, T, seed=7):
    """Référence : même marché, même année, même sens, même durée, mêmes types de prix et mêmes coûts."""
    rng = np.random.default_rng(seed)
    out = []
    for t in T:
        sym, day, side, g, net, j0, j1, et, xt, c = t
        x = S[sym]
        h = j1 - j0
        yr = day // 365
        cand = np.where((x["d"] // 365) == yr)[0]
        cand = cand[cand + h + 1 < len(x["c"])]
        if not len(cand):
            continue
        i = int(rng.choice(cand))
        gg = side * (px_at(x, i + h, xt) / px_at(x, i, et) - 1)
        if np.isfinite(gg) and abs(gg) < 0.6:
            out.append(gg - c)
    return np.array(out)


def boot(v, days, B=1000, seed=1):
    v = np.asarray(v)
    if len(v) < 20:
        return None
    ud, inv = np.unique(days, return_inverse=True)
    s = np.bincount(inv, weights=v)
    c = np.bincount(inv)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(ud), (B, len(ud)))
    m = s[idx].sum(1) / c[idx].sum(1)
    return [float(np.quantile(m, .025)), float(np.quantile(m, .975))]


def stat(T, S=None, with_rand=True):
    if len(T) < 20:
        return {"n": len(T)}
    net = np.array([t[4] for t in T])
    g = np.array([t[3] for t in T])
    days = np.array([t[1] for t in T])
    ci = boot(net, days)
    r = {"n": len(T), "net": round(float(net.mean()) * 100, 4), "brut": round(float(g.mean()) * 100, 4),
         "ci": [round(c * 100, 4) for c in ci] if ci else None, "gagn": round(float((net > 0).mean()), 3),
         "jours": int(len(np.unique(days)))}
    if with_rand and S is not None:
        rr = rand_like(S, T)
        if len(rr):
            r["hasard"] = round(float(rr.mean()) * 100, 4)
            r["vs_hasard"] = round(r["net"] - r["hasard"], 4)
    r["ok"] = bool(ci and ci[0] > 0 and r.get("vs_hasard", 1) > 0)
    return r


def split(T):
    P = {"appr": [], "valid": [], "final": []}
    for t in T:
        p = per_of(t[1])
        if p:
            P[p].append(t)
    return P


def evaluate(name, family, params, T, S, final=False):
    """Écrit un essai dans le registre. Le test final n'est calculé que si final=True (finalistes seulement)."""
    P = split(T)
    res = {"name": name, "family": family, "params": params, "appr": stat(P["appr"], S), "valid": stat(P["valid"], S)}
    if final:
        res["final"] = stat(P["final"], S)
    res["t"] = int(time.time())
    with open(REG, "a") as f:
        f.write(json.dumps(res, ensure_ascii=False) + "\n")
    return res


def short(r):
    def s(x):
        if not x or x.get("n", 0) < 20:
            return "n=%d" % (x or {}).get("n", 0)
        return "n=%d net=%+.3f%% [%s] hasard=%s %s" % (x["n"], x["net"], ",".join("%+.3f" % c for c in (x["ci"] or [])), x.get("hasard"), "OK" if x.get("ok") else "")
    out = "%-48s | A %s | V %s" % (r["name"][:48], s(r["appr"]), s(r["valid"]))
    if "final" in r:
        out += " | F " + s(r["final"])
    return out
