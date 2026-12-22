"""Essai hors production : de quoi remplir le module « Réseaux » de l'onglet Terminal, sans X ? StockTwits (flux publics) et Bluesky (recherche publique). Des comptages seulement."""
import collections
import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request

UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
UA = {"User-Agent": "Mozilla/5.0 (compatible; perps-dashboard-collector/1.0)", "Accept": "application/json", "Origin": "https://perps-actions-hl.netlify.app"}


def get(u):
    for i in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20) as r:
                return json.loads(r.read().decode("utf-8", "replace")), r.status, r.headers
        except urllib.error.HTTPError as e:
            return None, e.code, e.headers
        except Exception as e:
            er = type(e).__name__
            time.sleep(2)
    return None, er, {}


def age(t):
    return (NOW - dt.datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(UTC)).total_seconds() / 3600


def resume(L):
    f = [(m.get("user") or {}).get("followers") or 0 for m in L]
    a = [age(m["created_at"]) for m in L]
    return {"n": len(L), "h": round(max(a) - min(a), 2) if a else None, ">=1000": sum(x >= 1000 for x in f), ">=300": sum(x >= 300 for x in f), "likes": sum(((m.get("likes") or {}).get("total") or 0) for m in L)}


ST = "https://api.stocktwits.com/api/2/streams/"
print("=== variantes")
for sy in ("NVDA", "SNDK", "BTC.X"):
    for q in ("", "?filter=top", "?filter=top&limit=30", "?filter=charts", "?filter=links", "?filter=all&limit=50"):
        j, c, h = get(ST + "symbol/" + sy + ".json" + q)
        L = (j or {}).get("messages") or []
        print(f"{sy:7}{q:24}", c, resume(L) if L else (j or {}).get("errors"), "| cors", h.get("access-control-allow-origin"), "| reste", h.get("x-ratelimit-remaining"), "/", h.get("x-ratelimit-limit"))
        if q == "?filter=top":
            for m in L[:6]:
                print("      ", (m.get("user") or {}).get("username"), (m.get("user") or {}).get("followers"), "♥", (m.get("likes") or {}).get("total"), round(age(m["created_at"]), 1), "h |", (m.get("body") or "")[:110].replace("\n", " "))
for u in ("suggested.json", "trending.json", "trending.json?filter=top"):
    j, c, h = get(ST + u)
    L = (j or {}).get("messages") or []
    print(u, c, resume(L) if L else str(j)[:200])
print("=== tous les marchés")
MK = "NVDA AMD MU SNDK GOOGL META TSLA MSFT AAPL AMZN PLTR ANT AVGO BABA COIN COST CRWV HOOD INTC MSTR NBIS NFLX ORCL SPCX TSM CRCL RIVN LLY SMSN GLD SLV USO BNO CPER UNG SPY QQQ BTC.X ETH.X SOL.X HYPE.X XRP.X DOGE.X BNB.X AVAX.X LINK.X SUI.X".split()
R = {}
for sy in MK:
    j, c, h = get(ST + "symbol/" + sy + ".json")
    L = (j or {}).get("messages") or []
    t, c2, _ = get(ST + "symbol/" + sy + ".json?filter=top")
    T = (t or {}).get("messages") or []
    R[sy] = {"code": c, "base": resume(L) if L else None, "top": resume(T) if T else c2}
    print(f"{sy:7}", c, R[sy]["base"], "| top", R[sy]["top"])
print("=== Bluesky, par marché")
Q = {s.replace(".X", ""): "$" + s.replace(".X", "") for s in MK}
for sy, q in Q.items():
    P = {}
    for so in ("latest", "top"):
        j, c, h = get("https://api.bsky.app/xrpc/app.bsky.feed.searchPosts?" + urllib.parse.urlencode({"q": q, "sort": so, "limit": 100}))
        for p in (j or {}).get("posts") or []:
            P[p["uri"]] = p
    P = [p for p in P.values() if age((p.get("record") or {}).get("createdAt") or NOW.isoformat()) < 72]
    A = collections.Counter(p["author"]["handle"] for p in P)
    H = list(A)[:100]
    F = {}
    for i in range(0, len(H), 25):
        j, c2, _ = get("https://api.bsky.app/xrpc/app.bsky.actor.getProfiles?" + urllib.parse.urlencode({"actors": H[i:i + 25]}, doseq=True))
        for x in (j or {}).get("profiles") or []:
            F[x["handle"]] = x.get("followersCount") or 0
    b = [p for p in P if F.get(p["author"]["handle"], 0) >= 1000]
    print(f"{sy:7}", c, "72 h :", len(P), "messages ·", len(A), "auteurs · ≥1000 abonnés :", len(b), "de", len({p['author']['handle'] for p in b}), "auteurs |", sorted(((F.get(h, 0), h, n) for h, n in A.items() if F.get(h, 0) >= 1000), reverse=True)[:5], "| cors", h.get("access-control-allow-origin") if sy == "NVDA" else "")
