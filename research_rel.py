"""Essai hors production : le relais perps-reseaux répond-il au site, vite, et avec des messages frais ? Comptages seulement."""
import json, time, urllib.request, datetime as dt
U = "https://perps-reseaux.cryptoradar-pilot.workers.dev/st?s="
def lis(s, o="https://perps-actions-hl.netlify.app"):
    t = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(U + s, headers={"User-Agent": "Mozilla/5.0", **({"Origin": o} if o else {})}), timeout=20)
        b = r.read()
        return r.status, round(time.time() - t, 2), json.loads(b), len(b), r.headers.get("access-control-allow-origin")
    except urllib.error.HTTPError as e:
        return e.code, round(time.time() - t, 2), None, 0, None
now = lambda: dt.datetime.now(dt.timezone.utc)
for s in "NVDA AMD MU TSLA META GLD USO SPY QQQ BTC.X ETH.X SKHY SPCX COIN".split():
    st, d, j, n, c = lis(s)
    M = (j or {}).get("messages") or []
    A = sorted((now() - dt.datetime.fromisoformat(m["created_at"].replace("Z", "+00:00"))).total_seconds() / 60 for m in M)
    print(f"{s:6} {st} {d} s {n} octets · {len(M)} messages · le plus récent il y a {A[0]:.1f} min, le plus ancien {A[-1]:.0f} min · ≥1000 abonnés {sum(m['user']['followers'] >= 1000 for m in M)}" if M else f"{s:6} {st} {j}")
    time.sleep(1)
print("sans origine :", lis("NVDA", None)[0], "· autre site :", lis("NVDA", "https://exemple.com")[0])
vus, t0 = set(), time.time()
for k in range(8):
    st, d, j, n, c = lis("NVDA")
    I = {m["id"] for m in (j or {}).get("messages") or []}
    print(f"+{time.time() - t0:.0f}s NVDA {st} {d}s nouveaux {len(I - vus) if vus else '-'} · âge de la réponse {(time.time() * 1000 - (j or {}).get('at', 0)) / 1000:.0f} s")
    vus |= I
    time.sleep(30)
