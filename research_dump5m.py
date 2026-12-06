"""Copie ponctuelle des bougies 5 min publiques de quelques marchés (vérification visuelle du dos rond en formation)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, time, urllib.request
now = int(time.time() * 1000)
out = {}
for c in ("xyz:GOOGL", "xyz:NVDA", "xyz:TSLA", "BTC", "ETH", "SOL", "xyz:AMZN", "xyz:META"):
    r = urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps({"type": "candleSnapshot", "req": {"coin": c, "interval": "5m", "startTime": now - 1500 * 300000, "endTime": now}}).encode(), headers={"Content-Type": "application/json"})
    d = json.load(urllib.request.urlopen(r, timeout=20))
    out[c] = [{"t": int(k["t"]), "o": float(k["o"]), "h": float(k["h"]), "l": float(k["l"]), "c": float(k["c"])} for k in d]
json.dump(out, open("research/dump5m.json", "w"))
print({k: len(v) for k, v in out.items()})
