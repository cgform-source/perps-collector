"""Setups graphiques sur bougies journalières : 5 figures haussières et 3 baissières.

Les mêmes règles servent au laboratoire (historique des vraies actions, setups_lab.py) et à la détection en direct
(bougies jour des perps, setups.py). Règles écrites avant toute mesure ; aucun seuil n'est ajusté sur le résultat.

Une barre = [jour, ouverture, haut, bas, clôture, volume]. detect(kind, S, e) regarde la structure jusqu'à la barre e
(comprise, barres terminées) et renvoie le niveau de cassure attendu à la barre suivante, l'invalidation et le dessin.
"""
import bisect

KINDS = {
    "base": ("Cassure de base serrée", 1),
    "pull": ("Repli sur support en tendance haussière", 1),
    "bflag": ("Drapeau haussier", 1),
    "asc": ("Triangle ascendant", 1),
    "cup": ("Tasse avec anse", 1),
    "dtop": ("Double sommet", -1),
    "desc": ("Triangle descendant", -1),
    "sflag": ("Drapeau baissier", -1),
}
K = 3  # une pointe (sommet ou creux) est confirmée 3 barres après


class Series:
    def __init__(self, bars):
        self.t = [b[0] for b in bars]
        self.o = [float(b[1]) for b in bars]
        self.h = [float(b[2]) for b in bars]
        self.l = [float(b[3]) for b in bars]
        self.c = [float(b[4]) for b in bars]
        self.v = [float(b[5] or 0) for b in bars]
        n = self.n = len(bars)
        a, A = None, []
        for i in range(n):
            tr = self.h[i] - self.l[i] if i == 0 else max(self.h[i] - self.l[i], abs(self.h[i] - self.c[i - 1]), abs(self.l[i] - self.c[i - 1]))
            a = tr if a is None else (a * 19 + tr) / 20
            A.append(a)
        self.atr = A
        self.s50, self.s200 = _sma(self.c, 50), _sma(self.c, 200)
        self.ph = [i for i in range(K, n - K) if self.h[i] > max(self.h[i - K:i]) and self.h[i] >= max(self.h[i + 1:i + K + 1])]
        self.pl = [i for i in range(K, n - K) if self.l[i] < min(self.l[i - K:i]) and self.l[i] <= min(self.l[i + 1:i + K + 1])]

    def piv(self, arr, a, e):
        """pointes d'indice dans [a, e], confirmées au plus tard à la barre e (pas de regard vers le futur)"""
        lo, hi = bisect.bisect_left(arr, a), bisect.bisect_right(arr, e - K)
        return arr[lo:hi]


def _sma(x, n):
    out, s = [None] * len(x), 0.0
    for i, v in enumerate(x):
        s += v
        if i >= n:
            s -= x[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def _fit(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    d = sum((x - mx) ** 2 for x in xs) or 1e-9
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / d
    return b, my - b * mx


def _tri(S, e, up):
    """triangle ascendant (up=True : plafond plat, creux montants) ou descendant (plancher plat, sommets descendants)"""
    A = S.atr[e]
    flat, other = (S.ph, S.pl) if up else (S.pl, S.ph)
    F = S.piv(flat, e - 100, e)
    if len(F) < 3:
        return None
    val = S.h if up else S.l
    oth = S.l if up else S.h
    lastF = F[-6:]
    R = max(val[j] for j in lastF) if up else min(val[j] for j in lastF)
    tol = 0.75 * A
    T = [j for j in lastF if abs(val[j] - R) <= tol]
    if len(T) < 3 or T[-1] - T[0] < 15 or e - T[-1] > 30:
        return None
    for j in range(T[0], e + 1):  # pas encore cassé
        if (up and S.c[j] > R + 0.2 * A) or (not up and S.c[j] < R - 0.2 * A):
            return None
    O = S.piv(other, T[0], e)
    if len(O) < 2:
        return None
    jm = min(O, key=lambda j: oth[j]) if up else max(O, key=lambda j: oth[j])
    O = [j for j in O if j >= jm]
    if len(O) < 2:
        return None
    ov = [oth[j] for j in O]
    if (up and ov[-1] < ov[0] + 0.5 * A) or (not up and ov[-1] > ov[0] - 0.5 * A):
        return None
    depth = (R - ov[0]) if up else (ov[0] - R)
    if depth < 2.5 * A:
        return None
    j0, j1 = O[0], O[-1]
    sl = (ov[-1] - ov[0]) / max(1, j1 - j0)
    line = lambda j: ov[0] + sl * (j - j0)
    for j in range(j0, e + 1):
        if (up and S.c[j] < line(j) - 0.3 * A) or (not up and S.c[j] > line(j) + 0.3 * A):
            return None
    inv = (ov[-1] - 0.1 * A) if up else (ov[-1] + 0.1 * A)
    b = e + 1
    return {"lvl": R, "inv": inv, "start": min(T[0], j0),
            "lines": [[T[0], R, b, R, "lvl"], [j0, ov[0], b, line(b), "edge"]],
            "marks": [[j, val[j], "a" if up else "b"] for j in T] + [[j, oth[j], "b" if up else "a"] for j in O],
            "info": {"touches": len(T)}}


def _dtop(S, e):
    A = S.atr[e]
    P = S.piv(S.ph, e - 70, e)
    if len(P) < 2:
        return None
    j2 = P[-1]
    if e - j2 > 30:
        return None
    for j1 in reversed(P[:-1]):
        gap = j2 - j1
        if gap < 10:
            continue
        if gap > 60:
            break
        h1, h2 = S.h[j1], S.h[j2]
        if abs(h1 - h2) > max(0.6 * A, 0.02 * h1):
            continue
        jt = min(range(j1, j2 + 1), key=lambda j: S.l[j])
        T = S.l[jt]
        top = max(h1, h2)
        if top - T < max(3 * A, 0.06 * top):
            continue
        a0 = max(0, j1 - 60)
        if S.c[j1] < 1.10 * min(S.c[a0:j1 + 1]):
            continue
        if any(S.h[j] > top + 0.3 * A for j in range(j2 + 1, e + 1)) or any(S.c[j] < T for j in range(j2 + 1, e + 1)):
            return None
        b = e + 1
        return {"lvl": T, "inv": top + 0.1 * A, "start": j1,
                "lines": [[j1, (h1 + h2) / 2, j2, (h1 + h2) / 2, "edge"], [jt, T, b, T, "lvl"]],
                "marks": [[j1, h1, "a"], [j2, h2, "a"], [jt, T, "b"]], "info": {"touches": 2}}
    return None


def _flag(S, e, up):
    A = S.atr[e]
    a = e - 20
    if a < 15:
        return None
    if up:
        p1 = max(range(a, e + 1), key=lambda j: S.h[j])
    else:
        p1 = min(range(a, e + 1), key=lambda j: S.l[j])
    L = e - p1
    if L < 4 or L > 20:
        return None
    w0 = max(0, p1 - 12)
    if up:
        p0 = min(range(w0, p1 - 1), key=lambda j: S.l[j])
        pole = S.h[p1] - S.l[p0]
        if pole < max(4 * S.atr[p1], 0.12 * S.l[p0]):
            return None
        fl = min(S.l[p1 + 1:e + 1])
        if (S.h[p1] - fl) / pole > 0.5:
            return None
    else:
        p0 = max(range(w0, p1 - 1), key=lambda j: S.h[j])
        pole = S.h[p0] - S.l[p1]
        if pole < max(4 * S.atr[p1], 0.12 * S.h[p0]):
            return None
        fh = max(S.h[p1 + 1:e + 1])
        if (fh - S.l[p1]) / pole > 0.5:
            return None
    xs = list(range(p1 + 1, e + 1))
    bc, _ = _fit(xs, [S.c[j] for j in xs])
    if (up and bc > 0.05 * A) or (not up and bc < -0.05 * A):
        return None
    bh, ah = _fit(xs, [S.h[j] for j in xs])
    bl, al = _fit(xs, [S.l[j] for j in xs])
    ah += max(S.h[j] - (ah + bh * j) for j in xs)
    al -= max((al + bl * j) - S.l[j] for j in xs)
    b = e + 1
    up_line, lo_line = (lambda j: ah + bh * j), (lambda j: al + bl * j)
    if up:
        if S.c[e] > up_line(e):
            return None
        lvl, inv = up_line(b), min(S.l[p1 + 1:e + 1]) - 0.1 * A
    else:
        if S.c[e] < lo_line(e):
            return None
        lvl, inv = lo_line(b), max(S.h[p1 + 1:e + 1]) + 0.1 * A
    return {"lvl": lvl, "inv": inv, "start": p0,
            "lines": [[p0, S.l[p0] if up else S.h[p0], p1, S.h[p1] if up else S.l[p1], "pole"],
                      [p1 + 1, up_line(p1 + 1), b, up_line(b), "lvl" if up else "edge"],
                      [p1 + 1, lo_line(p1 + 1), b, lo_line(b), "edge" if up else "lvl"]],
            "marks": [], "info": {"pole": round(pole / (S.l[p0] if up else S.h[p0]) * 100, 1), "len": L}}


def _base(S, e):
    A = S.atr[e]
    for L in range(40, 9, -1):
        s = e - L + 1
        if s < 61:
            return None
        B = max(S.h[s:e + 1])
        lo = min(S.l[s:e + 1])
        rng = B - lo
        if rng > 0.10 * S.c[e] or rng > 4 * A:
            continue
        if S.c[s] < 1.20 * min(S.l[s - 60:s]):
            continue
        b = e + 1
        return {"lvl": B, "inv": lo - 0.1 * A, "start": s,
                "lines": [[s, B, b, B, "lvl"], [s, lo, e, lo, "edge"]], "box": [s, lo, e, B], "marks": [], "info": {"len": L}}
    return None


def _pull(S, e):
    A = S.atr[e]
    s50, s200 = S.s50, S.s200
    if e < 210 or s200[e] is None or s50[e - 10] is None:
        return None
    if not (s50[e] > s200[e] and s50[e] > s50[e - 10] and S.c[e] > s200[e]):
        return None
    lows5 = S.l[e - 4:e + 1]
    tl = min(lows5)
    jt = e - 4 + lows5.index(tl)
    for j in reversed(S.piv(S.ph, e - 80, e - 10)):
        Sv = S.h[j]
        if not any(S.c[t] > Sv + 0.5 * A for t in range(j + 1, e - 2)):
            continue
        if not (Sv - 0.6 * A <= tl <= Sv + 0.6 * A):
            continue
        if max(S.h[j + 1:e + 1]) < Sv + 2 * A:
            continue
        if any(S.c[t] < Sv - 0.6 * A for t in range(e - 4, e + 1)):
            continue
        trig = max(S.h[e - 2:e + 1])
        if trig <= Sv:
            continue
        b = e + 1
        return {"lvl": trig, "inv": min(tl, Sv - 0.6 * A) - 0.1 * A, "start": j,
                "lines": [[j, Sv, b, Sv, "edge"], [e - 2, trig, b, trig, "lvl"]],
                "marks": [[jt, tl, "b"]], "info": {"sup": Sv}}
    return None


def _cup(S, e):
    if e < 60:
        return None
    a = max(0, e - 25)
    jR = max(range(a, e - 4), key=lambda j: S.h[j])
    rim = S.h[jR]
    if any(S.h[j] > rim for j in range(jR + 1, e + 1)) or S.c[e] > rim:
        return None
    lo, hi = max(0, jR - 150), jR - 30
    if hi <= lo + 5:
        return None
    jL = max(range(lo, hi + 1), key=lambda j: S.h[j])
    L = S.h[jL]
    if not (0.95 * L <= rim <= 1.03 * L):
        return None
    jc = min(range(jL, jR + 1), key=lambda j: S.l[j])
    C = S.l[jc]
    depth = (L - C) / L
    if not (0.12 <= depth <= 0.35):
        return None
    if not (0.25 <= (jc - jL) / (jR - jL) <= 0.75):
        return None
    if sum(1 for j in range(jL, jR + 1) if S.l[j] <= C + 0.25 * (L - C)) < 0.15 * (jR - jL):
        return None
    hl = min(S.l[jR + 1:e + 1])
    if hl < C + 0.5 * (L - C) or (rim - hl) / rim > 0.12 or (rim - hl) > 0.5 * (L - C):
        return None
    a0 = max(0, jL - 120)
    if S.c[jL] < 1.15 * min(S.c[a0:jL + 1]):
        return None
    A = S.atr[e]
    b = e + 1
    return {"lvl": rim, "inv": hl - 0.1 * A, "start": jL,
            "lines": [[jL, L, b, L, "edge"], [jR, rim, b, rim, "lvl"]], "curve": [jL, L, jc, C, jR, rim],
            "marks": [[jL, L, "a"], [jR, rim, "a"]], "info": {"depth": round(depth * 100, 1), "len": jR - jL}}


DET = {"asc": lambda S, e: _tri(S, e, True), "desc": lambda S, e: _tri(S, e, False), "dtop": _dtop,
       "bflag": lambda S, e: _flag(S, e, True), "sflag": lambda S, e: _flag(S, e, False), "base": _base, "pull": _pull, "cup": _cup}


def detect(kind, S, e):
    if e < 30 or e >= S.n:
        return None
    try:
        r = DET[kind](S, e)
    except (ValueError, ZeroDivisionError, IndexError):
        return None
    if r:
        r["kind"], r["dir"] = kind, KINDS[kind][1]
    return r


def broke(r, close):
    return close > r["lvl"] if r["dir"] > 0 else close < r["lvl"]


def outcome(S, b, r, horizon=40, fee=0.0016, rr=2.0):
    """trade fictif : entrée à la clôture de la cassure, stop à l'invalidation, cible à 2 fois le risque, 40 barres au plus.
    Renvoie le résultat net de frais en multiples du risque, ou None si le risque n'est pas raisonnable."""
    d = r["dir"]
    en = S.c[b]
    risk = (en - r["inv"]) * d
    if risk <= 0 or risk / en > 0.15 or risk < 0.2 * S.atr[b]:
        return None
    tg = en + d * rr * risk
    fr = fee * en / risk
    for j in range(b + 1, min(S.n, b + 1 + horizon)):
        if (d > 0 and S.l[j] <= r["inv"]) or (d < 0 and S.h[j] >= r["inv"]):
            return -1.0 - fr
        if (d > 0 and S.h[j] >= tg) or (d < 0 and S.l[j] <= tg):
            return rr - fr
    if b + horizon >= S.n:
        return None  # pas encore assez de recul : ni stop ni cible, résultat inconnu
    j = b + horizon
    return (S.c[j] - en) * d / risk - fr
