"""Essai hors production : COIN refusé par le relais ? Comparaison lecture directe (GitHub) et relais (Cloudflare)."""
import json, time, urllib.request, urllib.error
def lis(u, o=None):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (compatible; perps-reseaux/1.0)", "Accept": "application/json", **({"Origin": o} if o else {})}), timeout=20)
        b = r.read(); j = json.loads(b); return r.status, len(j.get("messages") or []), j.get("err"), r.headers.get("cf-ray")
    except urllib.error.HTTPError as e:
        return e.code, 0, e.read()[:160], None
    except Exception as e:
        return type(e).__name__, 0, None, None
S = "COIN HOOD CRWV NBIS PLTR MSTR INTC ORCL NFLX COST BABA AVGO GOOGL AAPL MSFT AMZN SNDK SLV BNO CPER UNG SOL.X HYPE.X XRP.X DOGE.X BNB.X SUI.X LINK.X AVAX.X COIN COIN".split()
for s in S:
    a = lis("https://api.stocktwits.com/api/2/streams/symbol/" + s + ".json"); time.sleep(.6)
    b = lis("https://perps-reseaux.cryptoradar-pilot.workers.dev/st?s=" + s, "https://perps-actions-hl.netlify.app"); time.sleep(.6)
    print(f"{s:7} direct {a} · relais {b}")
