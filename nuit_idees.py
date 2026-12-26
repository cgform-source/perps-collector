"""« Elle cherche pendant la nuit » : le programme invente des idées, les essaie sur de vieilles bougies et jette celles qui échouent.
Une idée est réglée sur une période, puis jugée une seule fois sur une autre période qu'elle n'a jamais vue ; la dernière semaine n'est jamais lue.
Tourne à part de la collecte (nuit_idees.yml), n'écrit que sur la branche nuit-data. Aucun secret, aucun ordre, aucune donnée personnelle."""
import json, math, os, sys, time, random, datetime as dt, urllib.request
import numpy as np
from zoneinfo import ZoneInfo

UTC, NY, PA = dt.timezone.utc, ZoneInfo("America/New_York"), ZoneInfo("Europe/Paris")
OUT = os.environ.get("NUIT_OUT", "nuit"); NB = 400; JOUR = 86400000; HORS = 8            # jours récents jamais lus
TF = {"15m": 900000, "1h": 3600000}
T0 = time.time()


def dit(*a): print(f"[{time.time() - T0:5.0f} s]", *a, flush=True)


def heure(): return dt.datetime.now(PA).strftime("%H:%M")


# ---------------------------------------------------------------- bougies
def hl(b, to=40):
    for k in range(5):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps(b).encode(), headers={"Content-Type": "application/json"}), timeout=to).read())
        except Exception as e: err = e; time.sleep(8 * (k + 1) if "429" in str(e) else 2 * (k + 1))
    raise err


def marches(n_act=34, n_cry=12):
    """les actions, indices et matières premières les plus échangés d'Hyperliquid, et les grandes cryptos"""
    L = []
    for dex, n in (("xyz", n_act), ("", n_cry)):
        u, c = hl({"type": "metaAndAssetCtxs", **({"dex": dex} if dex else {})}); R = []
        for a, b in zip(u["universe"], c):
            if not a.get("isDelisted"): R.append((float(b.get("dayNtlVlm") or 0), a["name"]))
        L += [x[1] for x in sorted(R, reverse=True)[:n] if x[0] > 1.5e6]
    return L


def charge(cache):
    """toutes les bougies disponibles, ajoutées à celles des nuits d'avant (180 jours au plus en 15 min)"""
    M = {}
    try:
        z = np.load(cache, allow_pickle=False); M = {k: z[k] for k in z.files}
    except Exception: pass
    fin = int(time.time() * 1000)
    for c in marches():
        for tf, ms in TF.items():
            k = tf + "|" + c; A = M.get(k); t0 = int(A[-1, 0]) - 3 * ms if A is not None and len(A) else fin - 5000 * ms
            try: d = hl({"type": "candleSnapshot", "req": {"coin": c, "interval": tf, "startTime": max(t0, fin - 5000 * ms), "endTime": fin}})
            except Exception as e: dit("bougies", c, tf, type(e).__name__); continue
            B = np.array([[x["t"], x["o"], x["h"], x["l"], x["c"], x["v"]] for x in d if float(x["c"]) > 0 and x["t"] + ms <= fin], dtype=np.float64).reshape(-1, 6)
            if A is not None and len(A) and len(B): A = np.concatenate([A[A[:, 0] < B[0, 0]], B])
            elif len(B): A = B
            if A is not None: M[k] = A[-(17300 if tf == "15m" else 9000):]
            time.sleep(1.2 if len(d) < 600 else 5.5)
    try: np.savez_compressed(cache, **M)
    except Exception as e: dit("cache", type(e).__name__)
    return M


# ---------------------------------------------------------------- mesures d'un marché
def ema(x, n):
    a = 2 / (n + 1); r = x[0]; o = np.empty(len(x)); L = x.tolist()
    for i, v in enumerate(L): r += a * (v - r); o[i] = r
    return o


def moy(x, n): c = np.cumsum(np.insert(x, 0, 0.)); o = np.full(len(x), np.nan); o[n - 1:] = (c[n:] - c[:-n]) / n; return o


def gliss(x, n, f):
    """plus haut (ou plus bas) des n bougies d'avant, sans celle en cours"""
    o = np.full(len(x), np.nan)
    if len(x) > n: o[n:] = f(np.lib.stride_tricks.sliding_window_view(x[:-1], n), axis=1)
    return o


_dec = {}
def ny_min(t):
    """minute du jour à New York et jour de la semaine"""
    j = int(t // JOUR)
    if j not in _dec: _dec[j] = int(dt.datetime.fromtimestamp(j * 86400 + 43200, UTC).astimezone(NY).utcoffset().total_seconds() * 1000)
    x = t + _dec[j]; return int(x % JOUR // 60000), int((x // JOUR + 3) % 7)   # 0 = lundi


class Marche:
    def __init__(s, nom, tf, A, sens=1, autre=None):
        s.nom, s.tf, s.sens = nom, tf, sens; t, o, h, l, c, v = A.T; s.t = t; s.v = v; s.act = ":" in nom
        if sens > 0: s.o, s.h, s.l, s.c = o, h, l, c
        else: s.o, s.h, s.l, s.c = -o, -l, -h, -c                                                 # le marché à l'envers : une vente y devient un achat
        n = len(t); s.n = n; pc = np.concatenate([[s.c[0]], s.c[:-1]]); tr = np.maximum(s.h - s.l, np.maximum(abs(s.h - pc), abs(s.l - pc)))
        if autre: s.atr, s.atl, s.min, s.jds, s.jour, s.ok, s.vm = autre.atr, autre.atl, autre.min, autre.jds, autre.jour, autre.ok, autre.vm
        else:
            s.atr = moy(tr, 14); s.atl = moy(tr, 100); q = [ny_min(x) for x in t.tolist()]; s.min = np.array([x[0] for x in q]); s.jds = np.array([x[1] for x in q]); s.jour = (t // JOUR).astype(int); s.vm = moy(v, 20)
            s.ok = (h > l) & (v > 0) & np.isfinite(s.atr) & np.isfinite(s.atl) & (s.atr > 0)
            if s.act: s.ok &= ~((s.jds == 5) | ((s.jds == 6) & (s.min < 18 * 60)) | ((s.jds == 4) & (s.min > 17 * 60)))   # actions : pas le week-end
            s.ok[:210] = False
        d = np.diff(s.c, prepend=s.c[0]); g, p = np.maximum(d, 0), np.maximum(-d, 0); a = ema(g, 27); b = ema(p, 27); s.rsi = 100 * a / np.maximum(a + b, 1e-12)
        s.e20, s.e50, s.e200 = ema(s.c, 20), ema(s.c, 50), ema(s.c, 200); m = moy(s.c, 20); s.sd = np.sqrt(np.maximum(moy(s.c * s.c, 20) - m * m, 0)); s.m20 = m; s.pc = pc; s.tr = tr; s.K = {}; s.R = {}

    def lag(s, x, k=1): return np.concatenate([np.full(k, np.nan), x[:-k]])

    # chaque déclencheur est vrai à la fermeture d'une bougie ; l'achat se fait à l'ouverture de la suivante
    def sig(s, k, p):
        q = (k, p)
        if q in s.K: return s.K[q]
        o, h, l, c, A = s.o, s.h, s.l, s.c, s.atr; f = False
        with np.errstate(invalid="ignore", divide="ignore"):
            if k == "rsi_bas": f = (s.rsi < p) & (s.lag(s.rsi) >= p)
            elif k == "rsi_sort": f = (s.rsi > p) & (s.lag(s.rsi) <= p)
            elif k == "suite": r = c < o; f = np.ones(s.n, bool); f = np.logical_and.reduce([s.lag(r.astype(float), i) > 0 if i else r for i in range(p)]) & ~(s.lag(r.astype(float), p) > 0)
            elif k == "casse": f = (c > gliss(h, p, np.max)) & (s.lag(c) <= s.lag(gliss(h, p, np.max)))
            elif k == "piege": b = gliss(l, p, np.min); f = (l < b) & (c > b)
            elif k == "elan": f = (c - o > p * s.lag(A))
            elif k == "chute": f = (o - c > p * s.lag(A))
            elif k == "meche": f = (np.minimum(o, c) - l > .6 * (h - l)) & (h - l > A) & (l <= gliss(l, p, np.min))
            elif k == "bande": f = (c < s.m20 - p * s.sd) & (s.lag(c) >= s.lag(s.m20 - p * s.sd))
            elif k == "calme": f = (s.lag(A) < p * s.lag(s.atl)) & (c > gliss(h, 10, np.max))
            elif k == "repli": f = (l <= s.e20) & (c > s.e20) & (s.lag(l) > s.lag(s.e20)) & (s.e20 > s.e50)
            elif k == "loin": f = (s.e50 - c > p * A) & ~(s.lag(s.e50 - c) > p * s.lag(A))
            elif k == "ouverture":
                f = np.zeros(s.n, bool); H = None; j0 = None; pas_ = TF[s.tf] // 60000
                for i in range(s.n):
                    m = s.min[i]
                    if s.jds[i] > 4: continue
                    if 570 <= m < 570 + p and (m - 570) % p == 0 or (s.tf == "1h" and m == 540): H = s.h[i]; j0 = s.jour[i]; fait = False
                    elif H is not None and 570 <= m < 960:
                        if m < 570 + p: H = max(H, s.h[i])
                        elif not fait and s.jour[i] == j0 and s.c[i] > H: f[i] = True; fait = True
        f = np.asarray(f, bool) & s.ok; s.K[q] = f; return f

    def filtre(s, k):
        q = ("f", k)
        if q in s.K: return s.K[q]
        c, A = s.c, s.atr; m = s.min; ou = (s.jds < 5) & (m >= 570) & (m < 960)
        with np.errstate(invalid="ignore", divide="ignore"):
            f = {"monte": lambda: (c > s.e200) & (s.e50 > s.e200), "descend": lambda: (c < s.e200) & (s.e50 < s.e200), "plat": lambda: abs(s.e50 - s.lag(s.e50, 24)) < 1.2 * A, "volume": lambda: s.v > 2 * s.lag(s.vm), "sec": lambda: s.v < .7 * s.lag(s.vm),
                 "bourse": lambda: ou, "nuit": lambda: ~ou, "debut": lambda: (s.jds < 5) & (m >= 570) & (m < 660), "fin": lambda: (s.jds < 5) & (m >= 840) & (m < 960), "matin": lambda: (s.jds < 5) & (m >= 120) & (m < 570)}[k]()
        f = np.asarray(f, bool); s.K[q] = f; return f

    def issue(s, st, ob, H):
        """résultat, en nombre de fois le risque, d'une entrée après chaque bougie ; stop d'abord si une même bougie touche les deux"""
        q = (st, ob, H)
        if q in s.R: return s.R[q]
        n = s.n; R = np.full(n, np.nan); X = np.zeros(n, int); m = n - H - 1
        if m > 0:
            e = s.o[1:m + 1]; r = st * s.atr[:m]; h = np.lib.stride_tricks.sliding_window_view(s.h[1:], H)[:m]; l = np.lib.stride_tricks.sliding_window_view(s.l[1:], H)[:m]; S = (e - r)[:, None]; B = l <= S; ib = np.where(B.any(1), B.argmax(1), H)
            if ob: G = h >= (e + ob * r)[:, None]; ig = np.where(G.any(1), G.argmax(1), H)
            else: ig = np.full(m, H)
            fin = (s.c[H:H + m] - e) / r; o_ = s.o[1:]
            res = np.where(ib <= ig, np.where(ib < H, np.minimum(-1., (o_[np.minimum(np.arange(m) + ib, n - 2)] - e) / r), fin), float(ob or 0)); res = np.where((ib >= H) & (ig >= H), fin, res); R[:m] = np.clip(res, -4, 12); X[:m] = np.minimum(np.minimum(ib, ig), H - 1) + 1
        s.R[q] = (R, X); return s.R[q]


# ---------------------------------------------------------------- les idées
DECL = {"rsi_bas": (30, 25, 20), "rsi_sort": (30, 25, 35), "suite": (3, 4, 5), "casse": (20, 48, 96), "piege": (20, 48, 96), "elan": (1.5, 2, 3), "chute": (1.5, 2, 3), "meche": (10, 20, 48), "bande": (2, 2.5, 3), "calme": (.6, .7, .8), "repli": (0,), "loin": (2.5, 3.5, 5), "ouverture": (30, 60)}
CTX = (None, None, "monte", "descend", "plat"); VOL = (None, None, None, "volume", "sec"); MOM = (None, None, None, "bourse", "nuit", "debut", "fin", "matin")
STOP, OBJ, DUR = (1, 1.5, 2.5), (1, 2, 3, None), (12, 36)


def tire(g): d = g.choice(list(DECL)); return {"tf": g.choice(("15m", "1h")), "sens": g.choice("222+-"), "d": d, "p": g.choice(DECL[d]), "ctx": g.choice(CTX), "vol": g.choice(VOL), "mom": g.choice(MOM), "st": g.choice(STOP), "ob": g.choice(OBJ), "du": g.choice(DUR)}


CLES = ("tf", "sens", "d", "p", "ctx", "vol", "mom", "st", "ob", "du")
def cle(x): return "|".join(str(x[k]) for k in CLES)


def voisines(x, g, n=4):
    """la même idée, un seul réglage changé : une bonne idée ne dépend pas d'un chiffre précis"""
    L = []
    for k, V in (("p", DECL[x["d"]]), ("st", STOP), ("ob", OBJ), ("du", DUR), ("p", DECL[x["d"]]), ("st", STOP)):
        A = [v for v in V if v != x[k]]
        if A: L.append({**x, k: g.choice(A)})
    U = {cle(y): y for y in L}; return list(U.values())[:n]


def invente(g, parents, n=NB):
    L = {}
    for p in parents:
        if set(CLES) <= set(p) and p["d"] in DECL:
            for y in voisines(p, g, 5): L[cle(y)] = y
    while len(L) < n: x = tire(g); L[cle(x)] = x
    X = list(L.values()); g.shuffle(X); return X[:n]


def essaie(x, M, a, b):
    """tous les trades de l'idée entre deux dates : (jour, résultat, résultat au-delà d'une entrée au hasard, marché, moment)"""
    T = []
    for (tf, nom, s), m in M.items():
        if tf != x["tf"] or (x["sens"] == "+" and s < 0) or (x["sens"] == "-" and s > 0): continue
        f = m.sig(x["d"], x["p"]) & (m.t >= a) & (m.t < b)
        for k in ("ctx", "vol", "mom"):
            if x[k]: f = f & m.filtre(x[k])
        I = np.flatnonzero(f)
        if not len(I): continue
        R, X = m.issue(x["st"], x["ob"], x["du"]); Z = m.ok & (m.t >= a) & (m.t < b) & np.isfinite(R)
        if x["mom"]: Z = Z & m.filtre(x["mom"])
        base = float(R[Z].mean()) if Z.sum() > 50 else 0.; libre = -1
        for i in I.tolist():
            if i <= libre or not math.isfinite(R[i]): continue
            T.append((int(m.jour[i]), float(R[i]), float(R[i]) - base, nom, float(m.t[i]))); libre = i + int(X[i])
    return T


def force(T, j=2):
    """force du résultat, jour par jour : les trades d'une même journée se ressemblent, ils ne comptent pas comme autant de preuves"""
    D = {}
    for x in T: D[x[0]] = D.get(x[0], 0.) + x[j]
    v = np.array(list(D.values())); s = math.sqrt(float((v * v).sum())) if len(v) else 0.; return float(v.sum()) / s if s > 0 else 0.


def m_(T, j=1): return sum(x[j] for x in T) / len(T) if T else 0.
def proba(t): return .5 * math.erfc(t / math.sqrt(2))


# ---------------------------------------------------------------- la nuit
def periodes(M, tf):
    """réglage : les deux premiers tiers ; jamais vu : le dernier tiers, après trois jours de coupure"""
    t0 = min(m.t[210] for (f, n, s), m in M.items() if f == tf); t1 = time.time() * 1000 - HORS * JOUR; c = t0 + (t1 - t0) * .64; return t0, c, c + 3 * JOUR, t1


def nuit(M, prev, graine):
    g = random.Random(graine); P = {tf: periodes(M, tf) for tf in TF if any(k[0] == tf for k in M)}; X = [x for x in invente(g, prev.get("parents") or []) if x["tf"] in P]; E = [{"t": heure(), "n": len(X)}]; mort = [0] * len(X); V = []
    for i, x in enumerate(X):
        a, b, _, _ = P[x["tf"]]; T = essaie(x, M, a, b)
        if len(T) >= 80 and m_(T) > .02 and m_(T, 2) > 0: V.append((i, x, T))
        else: mort[i] = 1
    E.append({"t": heure(), "n": len(V)}); dit("après le premier essai", len(V)); W = []
    for i, x, T in V:
        f = force(T)
        if f >= 1.7: W.append((f, i, x, T))
        else: mort[i] = 2
    E.append({"t": heure(), "n": len(W)}); dit("résultat assez net", len(W)); W.sort(key=lambda q: -q[0]); S = []
    for f, i, x, T in W:
        a, b, _, _ = P[x["tf"]]; mi = (a + b) / 2; A1 = [t for t in T if t[4] < mi]; A2 = [t for t in T if t[4] >= mi]; N = {}
        for t in T: N.setdefault(t[3], []).append(t[1])
        q = [sum(v) > 0 for v in N.values() if len(v) >= 4]; ok = min(len(A1), len(A2)) >= 25 and m_(A1) > 0 and m_(A2) > 0 and m_(A1, 2) > 0 and m_(A2, 2) > 0 and len(q) >= 5 and sum(q) >= .58 * len(q)
        if ok:
            Vs = [essaie(y, M, a, b) for y in voisines(x, g)]; ok = bool(Vs) and sum(m_(v, 2) > 0 and force(v) > .6 for v in Vs) >= .7 * len(Vs)
        if ok: S.append((f, i, x, T))
        else: mort[i] = 3
    E.append({"t": heure(), "n": len(S)}); dit("solide partout", len(S)); fin = S[:4]
    for q in S[4:]: mort[q[1]] = 4
    G = []
    for f, i, x, T in fin:
        _, _, c, d = P[x["tf"]]; U = essaie(x, M, c, d); f2 = force(U); p = proba(f2); dit("période jamais vue", x["d"], len(U), "trades, force", round(f2, 2))
        if len(U) >= 40 and m_(U) > .02 and p <= .02 / len(fin): G.append((p, i, x, T, U))
        else: mort[i] = 4
    G.sort(key=lambda q: q[0])
    for q in G[1:]: mort[q[1]] = 4
    E.append({"t": heure(), "n": min(1, len(G))}); return X, mort, E, G[0] if G else None, [q[2] for q in S[:6]] or [q[2] for q in W[:4]]


# ---------------------------------------------------------------- en français
UN = {"15m": "15 min", "1h": "1 h"}
def frn(v): return str(v).replace(".", ",")


def phrase(x):
    b = "bougies"; A = x["sens"] != "-"; H, B = ("haut", "bas") if A else ("bas", "haut"); p = x["p"]
    d = {"rsi_bas": f"le RSI passe {'sous' if A else 'au-dessus de'} {p if A else 100 - p}", "rsi_sort": f"le RSI repasse {'au-dessus de' if A else 'sous'} {p if A else 100 - p}", "suite": f"{p} bougies {'rouges' if A else 'vertes'} de suite", "casse": f"le prix casse son plus {H} des {p} dernières {b}",
         "piege": f"le prix passe {'sous' if A else 'au-dessus de'} le plus {B} des {p} dernières {b}, puis referme {'au-dessus' if A else 'en dessous'}", "elan": f"une bougie {'verte' if A else 'rouge'} {frn(p)} fois plus grande que d’habitude", "chute": f"une bougie {'rouge' if A else 'verte'} {frn(p)} fois plus grande que d’habitude",
         "meche": f"une longue mèche {'sous' if A else 'au-dessus de'} le plus {B} des {p} dernières {b}", "bande": f"le prix ferme {'sous' if A else 'au-dessus de'} la bande de Bollinger ({frn(p)} écarts)", "calme": f"le marché est calme, puis le prix casse son plus {H} des 10 dernières {b}",
         "repli": f"dans une {'hausse' if A else 'baisse'}, le prix revient toucher sa moyenne de 20 {b} et repart", "loin": f"le prix est très loin {'sous' if A else 'au-dessus de'} sa moyenne de 50 {b}", "ouverture": f"après l’ouverture US, le prix casse le plus {H} des {p} premières minutes"}[x["d"]]
    c = {None: "", "monte": f"la tendance de fond {'monte' if A else 'descend'}", "descend": f"la tendance de fond {'descend' if A else 'monte'}", "plat": "pas de tendance nette"}[x["ctx"]]; v = {None: "", "volume": "volume au moins deux fois plus gros que d’habitude", "sec": "volume faible"}[x["vol"]]
    m = {None: "", "bourse": "pendant la Bourse US", "nuit": "hors des heures de la Bourse US", "debut": "dans les 90 premières minutes de la Bourse US", "fin": "dans les deux dernières heures de la Bourse US", "matin": "le matin, avant l’ouverture US"}[x["mom"]]
    du = x["du"] * (15 if x["tf"] == "15m" else 60); duh = f"{du // 60} h" if du >= 60 else f"{du} min"
    cr = [d[0].upper() + d[1:]] + [t[0].upper() + t[1:] for t in (c, v, m) if t] + [f"Bougies de {UN[x['tf']]}"] + (["Marche aussi à l’envers, en vente"] if x["sens"] == "2" else [])
    so = f"Stop à {frn(x['st'])} fois le mouvement habituel d’une bougie" + (f", objectif {x['ob']} fois le risque" if x["ob"] else ", sans objectif") + f", {duh} au plus"
    nom = {"rsi_bas": "RSI très bas" if A else "RSI très haut", "rsi_sort": "Le RSI se retourne", "suite": f"{p} bougies de suite", "casse": "Cassure", "piege": "Fausse cassure", "elan": "Grande bougie, dans son sens", "chute": "Grande bougie, à contre-sens", "meche": "Longue mèche", "bande": "Sortie des bandes", "calme": "Calme puis cassure", "repli": "Repli dans la tendance", "loin": "Trop loin de sa moyenne", "ouverture": "Départ de la Bourse US"}[x["d"]]
    return {"resume": f"{nom} : {'achat' if A else 'vente'}" + (", et l’inverse en vente" if x["sens"] == "2" else ""), "criteres": cr, "sortie": so}


def courbe(T, U, n=30):
    """résultat cumulé, réglage puis période jamais vue, ramené à quelques points"""
    def c(L, z=0.):
        L = sorted(L, key=lambda t: t[4]); S = np.cumsum([t[1] for t in L]) + z; k = np.unique(np.linspace(0, len(S) - 1, min(n, len(S))).astype(int)); return [round(float(v), 1) for v in S[k]]
    A = c(T); return A, c(U, A[-1] if A else 0.)


def suivi(prev, M):
    """les découvertes d'avant, essayées sur les jours arrivés depuis : la vraie preuve"""
    L = []
    for q in (prev.get("trouvees") or [])[:12]:
        x = q.get("x")
        if not x or x.get("d") not in DECL: continue
        T = essaie(x, M, q["vu"], time.time() * 1000 - HORS * JOUR) if any(k[0] == x["tf"] for k in M) else []; q = {**q, "depuis": {"n": len(T), "m": round(m_(T), 3), "f": round(force(T, 1), 2)}}; q["tient"] = None if len(T) < 20 else bool(m_(T) > 0); L.append(q)
    return L


def main(M_=None, prev=None, graine=None):
    if prev is None:
        try: prev = json.load(open(OUT + "/nuit_idees.json"))
        except Exception: prev = {}
    if M_ is None: M_ = charge(OUT + "/bougies.npz")
    M = {}
    for k, A in M_.items():
        tf, nom = k.split("|", 1)
        if len(A) < 900: continue
        a = Marche(nom, tf, A); M[(tf, nom, 1)] = a; M[(tf, nom, -1)] = Marche(nom, tf, A, -1, a)
    dit(len(M) // 2, "séries prêtes")
    if len(M) < 12: sys.exit("trop peu de bougies")
    now = dt.datetime.now(PA); X, mort, E, G, par = nuit(M, prev, graine or now.strftime("%Y%m%d")); tr = suivi(prev, M); P = {tf: periodes(M, tf) for tf in TF if any(k[0] == tf for k in M)}; J = {tf: [round((p[1] - p[0]) / JOUR), round((p[3] - p[2]) / JOUR)] for tf, p in P.items()}; R = None
    if G:
        p, i, x, T, U = G; A, B = courbe(T, U); R = {"i": i, "x": x, **phrase(x), "tf": UN[x["tf"]], "n1": len(T), "m1": round(m_(T), 3), "n2": len(U), "m2": round(m_(U), 3), "g1": round(sum(t[1] > 0 for t in T) / len(T), 3), "g2": round(sum(t[1] > 0 for t in U) / len(U), 3), "p": round(p, 5), "c1": A, "c2": B, "vu": round(P[x["tf"]][3]), "le": now.strftime("%Y-%m-%d")}
        if cle(x) not in {cle(q["x"]) for q in tr if q.get("x")}: tr.insert(0, R)
    tot = prev.get("total") or {"nuits": 0, "idees": 0, "trouvees": 0}; d = {"v": 1, "at": dt.datetime.now(UTC).isoformat(timespec="seconds"), "nuit": now.strftime("%Y-%m-%d"), "marches": len({k[1] for k in M}), "jours": J, "etapes": E, "mort": mort, "idee": R, "trouvees": tr[:12], "parents": par, "total": {"nuits": tot["nuits"] + 1, "idees": tot["idees"] + len(X), "trouvees": tot["trouvees"] + bool(R)}}
    os.makedirs(OUT, exist_ok=True); json.dump(d, open(OUT + "/nuit_idees.json", "w"), ensure_ascii=False, separators=(",", ":")); dit("fini", [e["n"] for e in E], "découverte" if R else "aucune idée n’a tenu"); return d


if __name__ == "__main__": main()
