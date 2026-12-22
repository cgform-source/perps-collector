"""Essai hors production : flux public de Tree News (wss, sans compte), comme le ferait la page. Format exact, délai, et comparaison avec l'historique."""
import asyncio, json, time, urllib.request, collections, re
import websockets
UA = {"User-Agent": "Mozilla/5.0 (compatible; perps-dashboard-collector/1.0)", "Origin": "https://perps-actions-hl.netlify.app"}
DUREE = 26 * 60


def court(x, n=160):
    if isinstance(x, dict):
        return {k: court(v, n) for k, v in x.items()}
    if isinstance(x, list):
        return [court(v, 60) for v in x[:3]] + (["…%d" % len(x)] if len(x) > 3 else [])
    return x[:n] + "…" if isinstance(x, str) and len(x) > n else x


async def main():
    t0, M = time.time(), []
    pings = 0
    while time.time() - t0 < DUREE:
        try:
            async with websockets.connect("wss://news.treeofalpha.com/ws", origin="https://perps-actions-hl.netlify.app", open_timeout=15, ping_interval=None, max_size=4_000_000) as ws:
                print("connecté en", round(time.time() - t0, 1), "s ; en-têtes", dict(ws.response.headers) if hasattr(ws, "response") else "")
                d0 = time.time()
                while time.time() - t0 < DUREE:
                    try:
                        m = await asyncio.wait_for(ws.recv(), 60)
                    except asyncio.TimeoutError:
                        continue
                    if not isinstance(m, str) or not m.startswith("{"):
                        pings += 1
                        if pings < 6:
                            print("signe de vie :", repr(m)[:80])
                        continue
                    x = json.loads(m)
                    M.append((time.time(), x))
                    X = "Twitter" in (str(x.get("source")), ) or "twitter.com" in str(x.get("link") or x.get("url")) or "x.com/" in str(x.get("link") or x.get("url"))
                    print(f"+{time.time() - t0:.0f}s", "X" if X else "  ", "délai", round(time.time() - (x.get("time") or 0) / 1000, 2), "clés", sorted(x)[:24])
                    if sum(1 for a, b in M if ("Twitter" == b.get("source")) == X) <= 4:
                        print("     ", json.dumps(court(x), ensure_ascii=False)[:1500])
        except Exception as e:
            print("coupure", type(e).__name__, str(e)[:120], "après", round(time.time() - t0), "s")
            await asyncio.sleep(5)
    print("messages reçus", len(M), "· signes de vie", pings, "· sources", collections.Counter(str(b.get("source")) for a, b in M).most_common(10))
    r = urllib.request.urlopen(urllib.request.Request("https://news.treeofalpha.com/api/news?limit=60", headers=UA), timeout=30)
    H = json.loads(r.read())
    print("historique : CORS", r.headers.get("access-control-allow-origin"), "·", len(H), "lignes · clés", sorted(H[0])[:24])
    ids = {str(h.get("_id")): h for h in H}
    com = [(b, ids[str(b.get("_id"))]) for a, b in M if str(b.get("_id")) in ids]
    print("messages du direct retrouvés dans l'historique :", len(com), "/", len(M))
    for b, h in com[:4]:
        print("  direct    :", json.dumps(court({k: b.get(k) for k in sorted(b) if k not in ("icon", "image")}), ensure_ascii=False)[:700])
        print("  historique:", json.dumps(court({k: h.get(k) for k in sorted(h) if k not in ("icon", "image")}), ensure_ascii=False)[:700])


asyncio.run(main())
