import json, urllib.request, urllib.error
def l(p):
    try:
        r = urllib.request.urlopen(urllib.request.Request("https://perps-flash.cryptoradar-pilot.workers.dev/" + p, headers={"User-Agent": "perps-collector"}), timeout=40); return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, e.read()[:120]
s, b = l("sec?p=submissions%2FCIK0001045810.json"); print("SEC", s, len(b))
if s == 200:
    j = json.loads(b); r = j["filings"]["recent"]; print("SEC", j["tickers"], len(r["form"]), "documents, dernier", r["filingDate"][0], r["form"][:12])
    k = next((i for i, f in enumerate(r["form"]) if f == "4"), None)
    if k is not None:
        p = f"Archives/edgar/data/1045810/{r['accessionNumber'][k].replace('-', '')}/{r['primaryDocument'][k].split('/')[-1]}"; s, b = l("sec?p=" + p.replace("/", "%2F")); print("SEC doc", s, len(b), b[:60])
print("SEC hors liste", l("sec?p=submissions%2FCIK0000000001.json")[0])
s, b = l("off"); j = json.loads(b); print("OFF", {k: (v.get("ok"), v.get("code"), v.get("err")) for k, v in j["st"].items()}, len(j["items"]), sum(1 for x in j["items"] if x["src"] in ("GlobeNewswire", "Business Wire")))
