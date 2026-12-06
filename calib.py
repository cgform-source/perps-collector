"""Correction des probabilités (Venn-ABERS) et comparaison honnête de deux séries de probabilités.

- va_fit(p, y) : apprend la correction sur des couples (probabilité annoncée, arrivé 0/1) ;
  renvoie une table [[p, p_corrigé], ...] tous les 5 points, facile à appliquer dans la page.
- split_test(p, y) : apprend sur les 70 % les plus anciens, teste sur les 30 % les plus récents :
  score de Brier brut contre corrigé, avec un intervalle de confiance (rééchantillonnage). La correction n'est
  « meilleure » que si tout l'intervalle de la différence est en dessous de zéro.
- paired(a, b) : même chose pour comparer deux méthodes sur les mêmes cas.
Si la bibliothèque venn-abers n'est pas installée, on se rabat sur la régression isotonique de scikit-learn.
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import random

GRID = [i / 20 for i in range(21)]


def _fit(p, y):
    import numpy as np
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    y = np.asarray(y, int)
    try:
        from venn_abers import VennAbers
        va = VennAbers()
        va.fit(np.c_[1 - p, p], y)
        return lambda q: va.predict_proba(np.c_[1 - np.asarray(q, float), np.asarray(q, float)])[0][:, 1], "Venn-ABERS"
    except Exception:
        from sklearn.isotonic import IsotonicRegression
        ir = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(p, y)
        return lambda q: ir.predict(np.asarray(q, float)), "isotonique"


def va_fit(p, y):
    f, how = _fit(p, y)
    out = f(GRID)
    return [[round(g, 2), round(float(v), 3)] for g, v in zip(GRID, out)], how


def apply_map(m, q):
    if q <= m[0][0]:
        return m[0][1]
    for (a, va), (b, vb) in zip(m, m[1:]):
        if q <= b:
            return va + (vb - va) * (q - a) / (b - a)
    return m[-1][1]


def _boot(d, n=1000, seed=7):
    rnd = random.Random(seed)
    k = len(d)
    if not k:
        return None
    ms = sorted(sum(d[rnd.randrange(k)] for _ in range(k)) / k for _ in range(n))
    return [round(ms[int(.025 * n)], 4), round(ms[int(.975 * n)], 4)]


def split_test(p, y, frac=.7):
    n = len(p)
    cut = int(n * frac)
    if cut < 30 or n - cut < 20:
        return None
    f, how = _fit(p[:cut], y[:cut])
    pt, yt = p[cut:], y[cut:]
    pc = [float(v) for v in f(pt)]
    d = [(c - t) ** 2 - (r - t) ** 2 for r, c, t in zip(pt, pc, yt)]
    raw = sum((r - t) ** 2 for r, t in zip(pt, yt)) / len(pt)
    cal = sum((c - t) ** 2 for c, t in zip(pc, yt)) / len(pt)
    ci = _boot(d)
    return {"n_test": len(pt), "brier_raw": round(raw, 4), "brier_cal": round(cal, 4), "ci": ci, "how": how,
            "better": bool(ci and ci[1] < 0)}


def paired(a, b):
    """a, b : listes de scores de Brier par cas (mêmes cas, même ordre). Différence b - a ; b meilleur si tout < 0."""
    d = [y - x for x, y in zip(a, b)]
    ci = _boot(d)
    return {"n": len(d), "diff": round(sum(d) / len(d), 4) if d else None, "ci": ci, "better": bool(ci and ci[1] < 0)}
