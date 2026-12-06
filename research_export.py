"""Export de bougies pour la recherche hors production (aucun effet sur le collecteur ni sur le dashboard).
Écrit research/*.json.gz, publiés sur une branche à part (research-data)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import gzip, json, os, time
import trader

COINS = ["BTC", "ETH", "SOL", "HYPE", "XRP", "DOGE", "BNB", "SUI", "LINK", "AVAX",
         "xyz:NVDA", "xyz:AAPL", "xyz:MSFT", "xyz:AMZN", "xyz:GOOGL", "xyz:META", "xyz:TSLA", "xyz:AMD", "xyz:PLTR",
         "xyz:COIN", "xyz:MSTR", "xyz:NFLX", "xyz:HOOD", "xyz:ORCL", "xyz:AVGO", "xyz:MU", "xyz:INTC",
         "xyz:GOLD", "xyz:SILVER", "xyz:CL", "xyz:SP500", "xyz:XYZ100"]
if os.environ.get("RCOINS"):
    COINS = [c.strip() for c in os.environ["RCOINS"].split(",") if c.strip()]
TAG = ("_" + os.environ["RTAG"]) if os.environ.get("RTAG") else ""
STEP = {"1h": 3600000, "15m": 900000, "1d": 86400000}
T0 = time.time()


def fetch(coin, iv, n):
    end = int(time.time() * 1000)
    for k in range(3):
        try:
            d = trader.post({"type": "candleSnapshot", "req": {"coin": coin, "interval": iv, "startTime": end - n * STEP[iv], "endTime": end}}, timeout=40)
            return [[int(x["t"]), float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"]), float(x.get("v") or 0)] for x in d]
        except Exception as e:
            print("  retry", coin, iv, type(e).__name__, flush=True)
            time.sleep(12)
    return []


def funding(coin, start):
    out, t = [], start
    for _ in range(14):
        try:
            d = trader.post({"type": "fundingHistory", "coin": coin, "startTime": t}, timeout=30)
        except Exception as e:
            print("  funding", coin, type(e).__name__, flush=True)
            break
        if not d:
            break
        out += [[int(x["time"]), float(x["fundingRate"])] for x in d]
        if len(d) < 500:
            break
        t = int(d[-1]["time"]) + 1
        time.sleep(0.6)
    return out


os.makedirs("research", exist_ok=True)
C = {"1h": {}, "15m": {}, "1d": {}}
F = {}
for c in COINS:
    C["1h"][c] = fetch(c, "1h", 5000); time.sleep(2.5)
    C["15m"][c] = fetch(c, "15m", 5000); time.sleep(2.5)
    C["1d"][c] = fetch(c, "1d", 700); time.sleep(2)
    if time.time() - T0 < 1500 and C["1h"][c]:
        F[c] = funding(c, C["1h"][c][0][0])
    print(c, len(C["1h"][c]), len(C["15m"][c]), len(C["1d"][c]), len(F.get(c, [])), flush=True)
for k, v in C.items():
    with gzip.open("research/candles_%s%s.json.gz" % (k, TAG), "wt") as f:
        json.dump(v, f, separators=(",", ":"))
with gzip.open("research/funding%s.json.gz" % TAG, "wt") as f:
    json.dump(F, f, separators=(",", ":"))
print("fini", round(time.time() - T0), "s")
