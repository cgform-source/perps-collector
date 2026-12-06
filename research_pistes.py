"""Pistes 3, 5 et 6 choisies par Luc (4 déc.) — règles écrites AVANT de lancer. Données publiques Hyperliquid uniquement.

PISTE 3 · Le perp pendant la fermeture US, puis l'ouverture (bougies 15 min, ~52 jours, actions xyz cotées à New York)
 - mouvement de nuit M = prix à l'ouverture (9 h 30 New York, clôture de la bougie 9 h 15) / prix à la clôture de la veille (16 h, clôture de la bougie 15 h 45) − 1
 - après l'ouverture : rendement de 9 h 30 (ou 9 h 45) à 10 h 30 et à 11 h 30
 - règle « contre la nuit » : si |M| ≥ 0,5 %, position opposée à M ; frais 0,13 % aller-retour ; gain moyen, part de gagnants
 - aussi : corrélation entre M et le rendement après l'ouverture (négative = la nuit est corrigée)
PISTE 5 · Les ranges selon l'heure (bougies 5 min, ~17 jours, actions et cryptos)
 - toutes les 15 min : le marché est-il en range (même calcul que le Radar Ranges, sur les 80 dernières bougies) ?
 - si oui : le range casse-t-il dans l'heure (clôture hors de la bande ± 10 % de sa largeur) ?
 - par heure de Paris : part du temps en range, part des ranges cassés dans l'heure, largeur moyenne
PISTE 6 · Le Nasdaq (xyz:XYZ100) en avance sur les actions ? (bougies 5 min, ~17 jours, séance US seulement)
 - signal : l'indice bouge d'au moins 0,15 % en 5 min ET l'action a fait moins de la moitié de ce mouvement dans le même sens
 - on prend l'action dans le sens de l'indice à la clôture de la bougie, sortie 15 min plus tard ; frais 0,13 %
 - témoin : même calcul sans la condition « l'action est en retard »
Deux périodes (1re et 2e moitié) pour chaque piste.
2e passage (après le 1er) : attente et nouvel essai quand Hyperliquid limite le débit (le 1er passage avait perdu les pistes 5 et 6) ;
piste 3 : en plus, résultat par jour (toutes les actions d'un même matin bougent ensemble) avec intervalle par tirage des jours."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, time, urllib.request, urllib.error, random, statistics as st, datetime as dtm
from zoneinfo import ZoneInfo

URL = "https://api.hyperliquid.xyz/info"
NY = ZoneInfo("America/New_York"); PARIS = ZoneInfo("Europe/Paris")
FEE = .0013
NON_ACTIONS = {"GOLD", "SILVER", "CL", "BRENTOIL", "COPPER", "NATGAS", "SP500", "XYZ100", "ANT", "SPCX", "OPENAI", "PLATINUM", "PALLADIUM", "URANIUM", "EUR", "JPY", "DXY"}


def post(b):
    for k in range(6):
        try:
            r = urllib.request.Request(URL, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
            out = json.load(urllib.request.urlopen(r, timeout=25))
            time.sleep(.5)
            return out
        except urllib.error.HTTPError as e:
            if e.code != 429 or k == 5:
                raise
            time.sleep(4 * (k + 1))


def candles(c, iv, ms, n=5000):
    now = int(time.time() * 1000)
    d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": iv, "startTime": now - n * ms, "endTime": now}})
    return [[int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])] for k in d][:-1]


m = post({"type": "metaAndAssetCtxs"})
CRY = [u["name"] for u, c in sorted(zip(m[0]["universe"], m[1]), key=lambda x: -float(x[1].get("dayNtlVlm") or 0)) if not u.get("isDelisted")][:25]
x = post({"type": "metaAndAssetCtxs", "dex": "xyz"})
XYZ = [u["name"] for u, c in sorted(zip(x[0]["universe"], x[1]), key=lambda z: -float(z[1].get("dayNtlVlm") or 0)) if not u.get("isDelisted")][:60]
ACT = [c for c in XYZ if c.split(":")[1] not in NON_ACTIONS]
print(len(CRY), len(XYZ), len(ACT), flush=True)
OUT = {}

# ---------------- piste 3
R3 = []
for c in ACT:
    try:
        b = candles(c, "15m", 900000)
    except Exception as e:
        print(c, e); continue
    T = {k[0]: k for k in b}
    days = sorted({dtm.datetime.fromtimestamp(k[0] / 1000, NY).date() for k in b})
    for i in range(1, len(days)):
        d0, d1 = days[i - 1], days[i]
        if d1.weekday() >= 5:
            continue
        ts = lambda d, h, mi: int(dtm.datetime(d.year, d.month, d.day, h, mi, tzinfo=NY).timestamp() * 1000)
        prev = d0
        while prev.weekday() >= 5:
            prev = None; break
        if prev is None:
            continue
        kc = T.get(ts(d0, 15, 45)); ko = T.get(ts(d1, 9, 15)); k45 = T.get(ts(d1, 9, 30)); k1030 = T.get(ts(d1, 10, 15)); k1130 = T.get(ts(d1, 11, 15))
        if not (kc and ko and k45 and k1030 and k1130):
            continue
        M = ko[4] / kc[4] - 1
        R3.append({"t": ko[0], "c": c, "M": M, "r930_1030": k1030[4] / ko[4] - 1, "r930_1130": k1130[4] / ko[4] - 1,
                   "r945_1030": k1030[4] / k45[4] - 1, "r945_1130": k1130[4] / k45[4] - 1})
    time.sleep(.1)


def corr(a, b):
    ma, mb = st.mean(a), st.mean(b)
    va = sum((x - ma) ** 2 for x in a); vb = sum((y - mb) ** 2 for y in b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (va * vb) ** .5 if va and vb else 0


if R3:
    cut = sorted(r["t"] for r in R3)[len(R3) // 2]
    o = {"n": len(R3)}
    for P, pf in (("A", lambda t: t < cut), ("B", lambda t: t >= cut)):
        rr = [r for r in R3 if pf(r["t"])]
        for k in ("r930_1030", "r930_1130", "r945_1030", "r945_1130"):
            sig = [r for r in rr if abs(r["M"]) >= .005]
            g = [(-1 if r["M"] > 0 else 1) * r[k] - FEE for r in sig]
            o["%s %s" % (P, k)] = {"corr_nuit_apres": round(corr([r["M"] for r in rr], [r[k] for r in rr]), 3), "n_signaux": len(sig),
                                   "contre_la_nuit_gain_moy_pct": round(100 * st.mean(g), 3) if g else None,
                                   "gagnants_pct": round(100 * sum(1 for v in g if v > 0) / len(g), 1) if g else None,
                                   "avec_la_nuit_gain_moy_pct": round(100 * st.mean([-v - 2 * FEE for v in g]), 3) if g else None}
    byd = {}
    for r in R3:
        if abs(r["M"]) >= .005:
            d = dtm.datetime.fromtimestamp(r["t"] / 1000, NY).date().isoformat()
            byd.setdefault(d, []).append((1 if r["M"] > 0 else -1) * r["r930_1130"] - FEE)
    dm = [st.mean(v) for v in byd.values()]
    rnd = random.Random(7); bs = sorted(st.mean(rnd.choice(dm) for _ in dm) for _ in range(2000))
    o["avec_la_nuit_930_1130_par_jour"] = {"jours": len(dm), "moy_jour_pct": round(100 * st.mean(dm), 3), "jours_gagnants_pct": round(100 * sum(1 for v in dm if v > 0) / len(dm), 1),
                                           "intervalle_90_pct": [round(100 * bs[100], 3), round(100 * bs[1900], 3)]}
    OUT["piste3_ouverture"] = o
print("piste 3 ok", flush=True)

# ---------------- pistes 5 et 6 (5 min)
def pc(a, q):
    s = sorted(a); return s[min(len(s) - 1, int(q * len(s)))]


def rng(b):
    best = None
    for nb in (24, 36, 48, 72):
        if len(b) < nb + 1:
            break
        w = b[-nb:]
        top, bot = pc([x[2] for x in w], .9), pc([x[3] for x in w], .1)
        W = top - bot; mid = (top + bot) / 2
        if W / mid < .004 or sum(1 for x in w if x[4] > top + .1 * W or x[4] < bot - .1 * W) > 2:
            break
        cl = [x[4] for x in w]; n = len(cl); mx = (n - 1) / 2; my = sum(cl) / n
        sl = sum((i - mx) * (cc - my) for i, cc in enumerate(cl)) / sum((i - mx) ** 2 for i in range(n))
        if abs(sl * n) > .35 * W:
            break
        Z = []
        for x_ in w:
            z = "H" if x_[2] >= top - .15 * W else "B" if x_[3] <= bot + .15 * W else None
            if z and (not Z or Z[-1] != z):
                Z.append(z)
        if Z.count("H") < 2 or Z.count("B") < 2 or not (bot <= b[-1][4] <= top):
            break
        best = {"top": top, "bot": bot, "W": W / mid}
    return best


R5 = []
B5 = {}
for c in CRY + XYZ:
    try:
        b = candles(c, "5m", 300000)
    except Exception as e:
        print(c, e); continue
    if len(b) < 1000:
        continue
    B5[c] = b
    for j in range(80, len(b) - 12, 3):
        r = rng(b[j - 79:j + 1])
        h = dtm.datetime.fromtimestamp((b[j][0] + 300000) / 1000, PARIS).hour
        rec = {"t": b[j][0], "h": h, "act": c.startswith("xyz:") and c.split(":")[1] not in NON_ACTIONS, "cry": c in CRY, "en_range": bool(r)}
        if r:
            W = r["top"] - r["bot"]
            rec["casse_1h"] = any(x_[4] > r["top"] + .1 * W or x_[4] < r["bot"] - .1 * W for x_ in b[j + 1:j + 13])
            rec["W"] = r["W"]
        R5.append(rec)
    time.sleep(.08)
cut5 = sorted(r["t"] for r in R5)[len(R5) // 2] if R5 else 0
o5 = {}
for grp, gf in (("actions", lambda r: r["act"]), ("cryptos", lambda r: r["cry"])):
    for P, pf in (("A", lambda t: t < cut5), ("B", lambda t: t >= cut5)):
        for h in range(24):
            rr = [r for r in R5 if gf(r) and pf(r["t"]) and r["h"] == h]
            if len(rr) < 30:
                continue
            ir = [r for r in rr if r["en_range"]]
            o5["%s %s %02dh" % (grp, P, h)] = {"n": len(rr), "en_range_pct": round(100 * len(ir) / len(rr), 1),
                                                "casse_dans_1h_pct": round(100 * sum(1 for r in ir if r["casse_1h"]) / len(ir), 1) if ir else None,
                                                "largeur_moy_pct": round(100 * st.mean(r["W"] for r in ir), 2) if ir else None}
OUT["piste5_heures"] = o5
print("piste 5 ok", flush=True)

# ---------------- piste 6
R6 = []
idx = B5.get("xyz:XYZ100")
if idx:
    I = {k[0]: k for k in idx}
    for c in ACT:
        b = B5.get(c)
        if not b:
            continue
        for j in range(1, len(b) - 3):
            t = b[j][0]
            k, k0 = I.get(t), I.get(b[j - 1][0])
            if not k or not k0:
                continue
            ny = dtm.datetime.fromtimestamp(t / 1000, NY)
            if ny.weekday() >= 5 or not (dtm.time(9, 35) <= ny.time() <= dtm.time(15, 40)):
                continue
            ri = k[4] / k0[4] - 1
            if abs(ri) < .0015:
                continue
            rs = b[j][4] / b[j - 1][4] - 1
            s = 1 if ri > 0 else -1
            nxt = b[j + 3][4] / b[j][4] - 1
            R6.append({"t": t, "c": c, "retard": rs * s < .5 * abs(ri), "g": s * nxt - FEE, "g0": s * nxt})
if R6:
    cut6 = sorted(r["t"] for r in R6)[len(R6) // 2]
    o6 = {}
    for P, pf in (("A", lambda t: t < cut6), ("B", lambda t: t >= cut6)):
        for nm, f in (("action_en_retard", lambda r: r["retard"]), ("temoin_tous", lambda r: True)):
            rr = [r for r in R6 if pf(r["t"]) and f(r)]
            if rr:
                o6["%s %s" % (P, nm)] = {"n": len(rr), "gain_moy_net_pct": round(100 * st.mean(r["g"] for r in rr), 3),
                                         "mouvement_moy_avant_frais_pct": round(100 * st.mean(r["g0"] for r in rr), 3),
                                         "gagnants_pct": round(100 * sum(1 for r in rr if r["g"] > 0) / len(rr), 1)}
    OUT["piste6_nasdaq"] = o6
json.dump(OUT, open("research/pistes.json", "w"), indent=1)
print(json.dumps(OUT, indent=1))
