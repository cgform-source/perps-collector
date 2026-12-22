"""Essai hors production : Tree News (service de nouvelles pour traders, flux public documenté) peut-il remplacer notre lecture de X ?

docs.treeofalpha.com : flux en direct ouvert à tous (wss://news.treeofalpha.com/ws), historique /api/news?limit=…
(une seule lecture ici : leur documentation demande de ne pas interroger l'historique en boucle).
N'interroge jamais X. N'écrit que des comptages et la liste des comptes dans research/tree.json."""
import collections
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request

UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
R = {"at": NOW.strftime("%Y-%m-%dT%H:%M:%SZ")}
CFG = json.load(open("config.json", encoding="utf-8"))
ACTU = [a.lower() for a in CFG.get("x_accounts") or []]
INF = [a.lower() for a in CFG.get("influencers") or []]
SITE = "https://perps-actions-hl.netlify.app"


def quand(ms):
    return dt.datetime.fromtimestamp(ms / 1000, UTC)


def compte(x):
    m = re.search(r"\(@([A-Za-z0-9_]{1,20})\)", str(x.get("title") or ""))
    if m:
        return m.group(1)
    for k in ("link", "url"):
        m = re.search(r"(?:twitter|x)\.com/([A-Za-z0-9_]{1,20})/status", str(x.get(k) or ""))
        if m:
            return m.group(1)
    return None


# 1. historique : une seule demande
try:
    t0 = time.time()
    rq = urllib.request.Request("https://news.treeofalpha.com/api/news?limit=3000", headers={"User-Agent": "Mozilla/5.0 (compatible; perps-dashboard-collector/1.0)", "Origin": SITE, "Accept": "application/json"})
    with urllib.request.urlopen(rq, timeout=60) as r:
        brut = r.read()
        R["h"] = {"code": r.status, "ko": len(brut) // 1024, "s": round(time.time() - t0, 1), "cors": r.headers.get("access-control-allow-origin"), "type": r.headers.get("content-type"), "cache": r.headers.get("cache-control"), "srv": r.headers.get("server")}
    L = json.loads(brut)
    L = L if isinstance(L, list) else (L.get("data") or L.get("news") or [])
    print("=== historique", R["h"], "éléments", len(L), "| clés", collections.Counter(k for x in L for k in x).most_common(30))
    T = sorted([x.get("time") for x in L if isinstance(x.get("time"), (int, float))])
    H = (T[-1] - T[0]) / 3.6e6
    print("couvre", round(H, 1), "h · le plus récent a", round((NOW.timestamp() * 1000 - T[-1]) / 6e4, 1), "min")
    print("sources :", collections.Counter(str(x.get("source")) for x in L).most_common(40))
    X = [(compte(x), x) for x in L]
    X = [(c, x) for c, x in X if c]
    C = collections.Counter(c for c, _ in X)
    print("messages X :", len(X), "·", round(len(X) / max(H, .1) * 24), "par jour ·", len(C), "comptes")
    R["x"] = {"n": len(X), "par_jour": round(len(X) / max(H, .1) * 24), "comptes": len(C), "heures": round(H, 1)}
    R["comptes"] = C.most_common()
    print("comptes :", " ".join(f"{c}:{n}" for c, n in C.most_common()))
    vus = {c.lower() for c in C}
    print("actualités suivies présentes :", [a for a in ACTU if a in vus], "| absentes :", [a for a in ACTU if a not in vus])
    print("influenceurs présents :", len([a for a in INF if a in vus]), "/", len(INF), [a for a in INF if a in vus])
    dl = [(x.get("en") and 0) or ((x.get("rt") or x.get("receiveTime") or 0) - x["time"]) for _, x in X if x.get("rt") or x.get("receiveTime")]
    if dl:
        dl.sort()
        print("retard entre le message et sa réception (ms) : médiane", dl[len(dl) // 2], "· 90 %", dl[int(len(dl) * .9)])
    print("--- exemples de structure")
    for c, x in X[:3]:
        print(json.dumps(x, ensure_ascii=False)[:1500])
    for x in [x for x in L if not compte(x)][:3]:
        print(json.dumps(x, ensure_ascii=False)[:900])
    print("--- 40 messages X (extraits)")
    for c, x in X[:: max(1, len(X) // 40)][:40]:
        tx = str(x.get("body") or x.get("en") or x.get("title") or "")
        print(quand(x["time"]).strftime("%d %H:%M"), "@" + c, "rt" if (x.get("info") or {}).get("isRetweet") else "", "rep" if (x.get("info") or {}).get("isReply") else "", "|", tx[:130].replace("\n", " "), "|", [s.get("coin") for s in (x.get("suggestions") or [])][:4])
except Exception as e:
    print("historique KO", type(e).__name__, str(e)[:200])
    R["h"] = {"err": f"{type(e).__name__}: {e}"[:200]}

# 2. flux en direct, sans clé
try:
    import websocket
    D = int(sys.argv[1]) if len(sys.argv) > 1 else 240
    t0 = time.time()
    ws = websocket.create_connection("wss://news.treeofalpha.com/ws", timeout=25, header=["User-Agent: Mozilla/5.0 (compatible; perps-dashboard-collector/1.0)"], origin=SITE)
    print("=== direct : ouvert en", round(time.time() - t0, 2), "s")
    n, nx, dly, autres = 0, 0, [], []
    while time.time() - t0 < D:
        try:
            m = ws.recv()
        except websocket.WebSocketTimeoutException:
            ws.ping()
            continue
        try:
            x = json.loads(m)
        except Exception:
            autres.append(str(m)[:120])
            continue
        n += 1
        c = compte(x)
        nx += bool(c)
        if x.get("time"):
            dly.append(round(time.time() - x["time"] / 1000, 1))
        print("  ", round(time.time() - t0), "s", "@" + c if c else x.get("source"), "| retard", dly[-1] if dly else None, "s |", str(x.get("body") or x.get("title"))[:100].replace("\n", " "))
        if n == 1:
            print("   structure :", json.dumps(x, ensure_ascii=False)[:1200])
    ws.close()
    R["direct"] = {"s": D, "recus": n, "dont_x": nx, "retards": dly, "autres": autres[:5]}
    print("=== direct :", R["direct"])
except Exception as e:
    R["direct"] = {"err": f"{type(e).__name__}: {e}"[:300]}
    print("=== direct KO", R["direct"])
os.makedirs("research", exist_ok=True)
json.dump(R, open("research/tree.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
