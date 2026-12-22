"""sonde : données gratuites utilisables pour les idées de modules (options, ventes à découvert, adresses des traders, résultats). Affiche des formes et des tailles, aucun prix."""
import json, urllib.request, datetime as dt, time
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36", "Accept": "application/json,text/plain,*/*"}
def lire(u, h=None, d=None):
    t = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={**UA, **(h or {})}, data=d), timeout=25); b = r.read(); return r.status, b, round(time.time() - t, 2)
    except urllib.error.HTTPError as e: return e.code, e.read()[:200], round(time.time() - t, 2)
    except Exception as e: return 0, str(e).encode()[:200], round(time.time() - t, 2)
for s in ["NVDA", "MU", "_SPX", "COIN"]:
    c, b, t = lire(f"https://cdn.cboe.com/api/global/delayed_quotes/options/{s}.json")
    try:
        j = json.loads(b); D = j["data"]; O = D["options"]; print("CBOE", s, c, len(b), t, "s · horodatage", j.get("timestamp"), "· contrats", len(O), "· champs", sorted(O[0])[:24]); print("   intérêt ouvert > 0 :", sum(1 for o in O if (o.get("open_interest") or 0) > 0), "· gamma > 0 :", sum(1 for o in O if (o.get("gamma") or 0) > 0))
    except Exception as e: print("CBOE", s, c, len(b), b[:120], e)
for k in range(1, 6):
    d = (dt.date.today() - dt.timedelta(days=k)); 
    if d.weekday() > 4: continue
    c, b, t = lire(f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{d:%Y%m%d}.txt"); L = b.decode("utf-8", "replace").splitlines(); print("FINRA", d, c, len(b), t, L[0][:90] if L else "", [x for x in L if x.split("|")[1:2] == ["NVDA"]][:1] and "NVDA présent"); break
H = {"Content-Type": "application/json"}
def hl(o): return lire("https://api.hyperliquid.xyz/info", H, json.dumps(o).encode())
for coin in ["xyz:NVDA", "BTC"]:
    c, b, t = hl({"type": "recentTrades", "coin": coin})
    try:
        L = json.loads(b); print("HL recentTrades", coin, c, len(L), t, "· champs", sorted(L[0]) if L else None, "· adresses", bool(L and L[0].get("users")))
        if L and L[0].get("users"):
            a = L[0]["users"][0]; n = len({u for x in L for u in x["users"]}); print("   adresses différentes :", n)
            for ty in ("portfolio", "clearinghouseState", "userFills"):
                c2, b2, t2 = hl({"type": ty, "user": a}); print("   ", ty, c2, len(b2), "octets", t2, "s")
    except Exception as e: print("HL", coin, c, b[:150], e)
c, b, t = lire("https://api.nasdaq.com/api/company/NVDA/earnings-surprise"); print("Nasdaq surprises", c, len(b), t, b[:300])
c, b, t = lire("https://api.nasdaq.com/api/calendar/earnings?date=" + dt.date.today().isoformat()); print("Nasdaq calendrier", c, len(b), t, b[:160])
c, b, t = lire("https://api.nasdaq.com/api/quote/NVDA/short-interest?assetClass=stocks"); print("Nasdaq ventes à découvert", c, len(b), t, b[:300])
