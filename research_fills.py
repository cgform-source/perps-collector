"""Recherche C10, hors production : tous les ordres exécutés (fills) d'une liste de portefeuilles publics depuis mars 2025
(API publique Hyperliquid, les 10 000 derniers par portefeuille au plus), plus les bougies journalières et horaires des
marchés qu'ils ont tradés. Écrit research/fills_<tag>.json.gz et research/candles_*_<tag>.json.gz (branche research-data)."""
import gzip, json, os, time
import trader

KEY = os.environ.get("RGROUP", "_humains_historique")
TAG = os.environ.get("RTAG", "h")
ADDR = json.load(open("research_wallets.json"))[KEY]
START = 1740787200000  # 1er mars 2025
T0 = time.time()
os.makedirs("research", exist_ok=True)
out, coins = {}, set()
for a in ADDR:
    fills, t = [], START
    for _ in range(8):
        try:
            d = trader.post({"type": "userFillsByTime", "user": a, "startTime": t, "aggregateByTime": True}, timeout=30)
        except Exception as e:
            print("  échec", a[:10], type(e).__name__, flush=True)
            time.sleep(5)
            break
        if not d:
            break
        for f in d:
            fills.append([int(f["time"]), f["coin"], f.get("dir", ""), f["side"], float(f["px"]), float(f["sz"]),
                          float(f.get("startPosition") or 0), float(f.get("closedPnl") or 0)])
        if len(d) < 2000:
            break
        t = int(d[-1]["time"]) + 1
        time.sleep(1)
    fills.sort()
    out[a] = fills
    coins |= {f[1] for f in fills if not f[1].startswith("@")}
    print(a[:10], len(fills), "fills", flush=True)
    time.sleep(1)
with gzip.open("research/fills_%s.json.gz" % TAG, "wt") as f:
    json.dump(out, f, separators=(",", ":"))
STEP = {"1h": 3600000, "1d": 86400000}
C = {"1h": {}, "1d": {}}
for c in sorted(coins):
    if time.time() - T0 > 1500:
        break
    for iv, n in (("1d", 700), ("1h", 5000)):
        end = int(time.time() * 1000)
        try:
            d = trader.post({"type": "candleSnapshot", "req": {"coin": c, "interval": iv, "startTime": end - n * STEP[iv], "endTime": end}}, timeout=40)
            C[iv][c] = [[int(x["t"]), float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"]), float(x.get("v") or 0)] for x in d]
        except Exception as e:
            print("  bougies", c, iv, type(e).__name__, flush=True)
        time.sleep(1.5)
for iv, v in C.items():
    with gzip.open("research/candles_%s_%s.json.gz" % (iv, TAG), "wt") as f:
        json.dump(v, f, separators=(",", ":"))
print("fini", len(out), "portefeuilles,", len(coins), "marchés,", round(time.time() - T0), "s")
