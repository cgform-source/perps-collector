try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
# Étude d'événement : un tweet qui cite un actif fait-il bouger son prix ?
# Règles fixées AVANT de regarder les résultats :
#  - un événement = un tweet (hors retweet) qui cite l'actif ; même actif cité dans les 30 min précédentes -> ignoré
#  - entrée = ouverture de la première bougie 5 min qui commence au moins 2 min après le tweet
#  - mouvements mesurés 15 min, 1 h, 4 h, 24 h après l'entrée, comparés à toutes les autres bougies du même actif
#  - trade de Luc : objectif +1 %, stop -0,7 %, sortie forcée après 1 h, frais aller-retour 0,13 %
#    (si objectif et stop touchés dans la même bougie, on compte le stop)
#  - sens : « long » toujours ; « ton » selon le vocabulaire du tweet (neutre -> pas de trade) ;
#    « rebond » à l'opposé du mouvement de l'heure précédente
#  - référence : le même trade lancé à chaque bougie 5 min sur le même actif
# Aucun ordre réel. Données publiques Hyperliquid.
import json, os, re, time, random, urllib.request, statistics as st
from datetime import datetime, timezone

API = "https://api.hyperliquid.xyz/info"
os.makedirs("research", exist_ok=True)


def post(body):
    for k in range(5):
        try:
            r = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(r, timeout=30).read())
        except Exception as e:
            time.sleep(3 * (k + 1))
    return None


def ms(s):
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)


BULL = re.compile(r"\b(beat|surge|soar|jump|rall(y|ies)|upgrade|record|bullish|breakout|deal|rate cut|moon|pump|send|buy|bought|long|ath|higher|green|bottom(ed)?|safe)\b", re.I)
BEAR = re.compile(r"\b(miss|fall|drop|plunge|crash|downgrade|bearish|tariff|sanction|war|ban|probe|lawsuit|hack|default|recession|dump|sell|sold|short|lower|red|top(ped)?|rekt|liquidat\w*|fear)\b", re.I)


def tone(t):
    b, r = bool(BULL.search(t)), bool(BEAR.search(t))
    return 1 if b and not r else -1 if r and not b else 0


EV = json.load(open("research_news_events.json"))
EV.sort(key=lambda e: e["t"])
last, keep = {}, []
for e in EV:
    t = ms(e["t"])
    if e["c"] in last and t - last[e["c"]] < 30 * 60000:
        continue
    last[e["c"]] = t
    e["ms"], e["tone"] = t, tone(e["fr"])
    keep.append(e)
EV = keep
coins = sorted({e["c"] for e in EV})
t0 = min(e["ms"] for e in EV) - 2 * 86400000
now = int(time.time() * 1000)

C = {}
for c in coins:
    rows, s = [], t0
    while s < now:
        d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "5m", "startTime": s, "endTime": now}})
        time.sleep(1.2)
        if not d:
            break
        rows += [(int(x["t"]), float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"])) for x in d]
        if len(d) < 4000:
            break
        s = int(d[-1]["t"]) + 1
    rows = sorted({r[0]: r for r in rows}.values())
    if len(rows) > 100:
        C[c] = rows
    print(c, len(rows))

TP, SL, MAXB, FEE = 0.01, 0.007, 12, 0.0013


def trade(rows, i, d):
    o = rows[i][1]
    for j in range(i, min(i + MAXB, len(rows))):
        _, _, h, l, cl = rows[j]
        up, dn = (h / o - 1) * d, (l / o - 1) * d
        lo_, hi_ = min(up, dn), max(up, dn)
        if lo_ <= -SL:
            return -SL - FEE
        if hi_ >= TP:
            return TP - FEE
    j = min(i + MAXB, len(rows)) - 1
    return (rows[j][4] / o - 1) * d - FEE


def ret(rows, i, nb):
    j = i + nb - 1
    return None if j >= len(rows) else rows[j][4] / rows[i][1] - 1


H = {"15m": 3, "1h": 12, "4h": 48, "24h": 288}
base = {}
for c, rows in C.items():
    n = len(rows) - 300
    b = {"abs": {}, "long": [], "rebond": []}
    for k, nb in H.items():
        b["abs"][k] = st.mean(abs(ret(rows, i, nb)) for i in range(12, n))
    for i in range(12, n):
        b["long"].append(trade(rows, i, 1))
        p = rows[i][1] / rows[i - 12][1] - 1
        b["rebond"].append(trade(rows, i, -1 if p > 0 else 1))
    base[c] = {"abs": b["abs"], "long": st.mean(b["long"]), "rebond": st.mean(b["rebond"]),
               "pos_long": sum(x > 0 for x in b["long"]) / len(b["long"])}

R = []
for e in EV:
    rows = C.get(e["c"])
    if not rows:
        continue
    idx = {r[0]: k for k, r in enumerate(rows)}
    st_ = ((e["ms"] + 120000 + 299999) // 300000) * 300000
    i = idx.get(st_)
    if i is None or i < 12 or i + 12 > len(rows):
        continue
    r = {"c": e["c"], "h": e["h"], "k": e["k"], "eng": e["eng"], "tone": e["tone"], "t": e["t"], "hr": st_ // 3600000}
    for k, nb in H.items():
        x = ret(rows, i, nb)
        r["r" + k] = x
        r["x" + k] = abs(x) / base[e["c"]]["abs"][k] if x is not None and base[e["c"]]["abs"][k] else None
        r["s" + k] = x * e["tone"] if x is not None and e["tone"] else None
    r["long"] = trade(rows, i, 1) - base[e["c"]]["long"]
    r["long_raw"] = trade(rows, i, 1)
    p = rows[i][1] / rows[i - 12][1] - 1
    r["rebond"] = trade(rows, i, -1 if p > 0 else 1) - base[e["c"]]["rebond"]
    r["rebond_raw"] = trade(rows, i, -1 if p > 0 else 1)
    r["ton"] = (trade(rows, i, e["tone"]) - FEE * 0) if e["tone"] else None
    R.append(r)


def boot(rows, key, n=2000):
    v = [(r["c"], r["hr"], r[key]) for r in rows if r.get(key) is not None]
    if len(v) < 8:
        return {"n": len(v)}
    cl = {}
    for c, h, x in v:
        cl.setdefault((c, h), []).append(x)
    ks = list(cl)
    m = st.mean(x for _, _, x in v)
    bs = []
    rnd = random.Random(7)
    for _ in range(n):
        s = [x for k in (rnd.choice(ks) for _ in ks) for x in cl[k]]
        bs.append(st.mean(s))
    bs.sort()
    return {"n": len(v), "moy": m, "ic": [bs[int(0.025 * n)], bs[int(0.975 * n)]], "pos": sum(x > 0 for _, _, x in v) / len(v)}


eng75 = {}
for k in ("news", "influ"):
    xs = sorted(r["eng"] for r in R if r["k"] == k)
    eng75[k] = xs[int(0.75 * len(xs))] if xs else 0
G = {"tous": R, "comptes_news": [r for r in R if r["k"] == "news"], "influenceurs": [r for r in R if r["k"] == "influ"],
     "musk": [r for r in R if str(r["h"]).lower() == "elonmusk"], "gros_engagement": [r for r in R if r["eng"] >= eng75[r["k"]]],
     "btc": [r for r in R if r["c"] == "BTC"], "actions": [r for r in R if r["c"].startswith("xyz:")]}
OUT = {"regles": "voir en-tête du script", "periode": [EV[0]["t"], EV[-1]["t"]], "base": base, "groupes": {}}
for g, rows in G.items():
    o = {"n": len(rows)}
    for k in H:
        o["ampleur_" + k] = boot(rows, "x" + k)  # 1.0 = mouvement moyen habituel
        o["sens_ton_" + k] = boot(rows, "s" + k)
    o["trade_long_vs_ref"] = boot(rows, "long")
    o["trade_long_brut"] = boot(rows, "long_raw")
    o["trade_rebond_vs_ref"] = boot(rows, "rebond")
    o["trade_rebond_brut"] = boot(rows, "rebond_raw")
    o["trade_ton_brut"] = boot(rows, "ton")
    OUT["groupes"][g] = o
OUT["musk_detail"] = [r for r in R if str(r["h"]).lower() == "elonmusk"]
json.dump(OUT, open("research/res_news.json", "w"), indent=1, default=float)
print(json.dumps({g: {"n": v["n"], "ampl1h": v["ampleur_1h"].get("moy"), "long": v["trade_long_vs_ref"].get("moy")} for g, v in OUT["groupes"].items()}, indent=1))
