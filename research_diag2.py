import json, urllib.request
for k in range(2):
    r = urllib.request.urlopen(urllib.request.Request("https://perps-reseaux.cryptoradar-pilot.workers.dev/diag-2212", headers={"User-Agent": "Mozilla/5.0"}), timeout=150)
    for x in json.loads(r.read()): print("diag", *x)
