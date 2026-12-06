"""Scan ponctuel des marchés qui « rangent » en 5 min (maquette du radar Ranges, 3 déc.). Données publiques Hyperliquid."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, time, urllib.request
URL = "https://api.hyperliquid.xyz/info"; IV = 300000


def post(b):
    r = urllib.request.Request(URL, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=25))


def coins():
    out = []
    m = post({"type": "metaAndAssetCtxs"})
    out += sorted([(u["name"], float(c.get("dayNtlVlm") or 0)) for u, c in zip(m[0]["universe"], m[1]) if not u.get("isDelisted")], key=lambda x: -x[1])[:40]
    try:
        x = post({"type": "metaAndAssetCtxs", "dex": "xyz"})
        out += sorted([(u["name"], float(c.get("dayNtlVlm") or 0)) for u, c in zip(x[0]["universe"], x[1]) if not u.get("isDelisted")], key=lambda x: -x[1])[:60]
    except Exception as e:
        print("xyz", e)
    return [c for c, _ in out]


def pct(v, q):
    s = sorted(v); return s[min(len(s) - 1, int(q * len(s)))]


def rng(b):
    best = None
    for nb in (24, 36, 48, 72):
        if len(b) < nb + 1:
            break
        w = b[-nb:]
        top, bot = pct([x[2] for x in w], .9), pct([x[3] for x in w], .1)
        W = top - bot; mid = (top + bot) / 2
        if W / mid < .004:
            break
        out = sum(1 for x in w if x[4] > top + .1 * W or x[4] < bot - .1 * W)
        if out > 2:
            break
        cl = [x[4] for x in w]; n = len(cl); mx = (n - 1) / 2; my = sum(cl) / n
        sl = sum((i - mx) * (c - my) for i, c in enumerate(cl)) / sum((i - mx) ** 2 for i in range(n))
        if abs(sl * n) > .35 * W:
            break
        zones = []
        for x in w:
            z = "H" if x[2] >= top - .15 * W else "B" if x[3] <= bot + .15 * W else None
            if z and (not zones or zones[-1] != z):
                zones.append(z)
        nh, nbz = zones.count("H"), zones.count("B")
        if nh < 2 or nbz < 2 or not (bot <= b[-1][4] <= top):
            break
        rt = len(zones) - 1
        best = {"top": top, "bot": bot, "W": round(100 * W / mid, 2), "aller_retours": rt, "heures": nb / 12,
                "par_h": round(rt / (nb / 12), 2), "score": round((100 * W / mid - .13) * rt / (nb / 12), 3)}
    return best


now = int(time.time() * 1000); R = []; C = {}
for c in coins():
    try:
        d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "5m", "startTime": now - 80 * IV, "endTime": now}})
    except Exception as e:
        print(c, e); continue
    b = [[int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])] for k in d][:-1]
    r = rng(b) if len(b) > 30 else None
    if r:
        r["c"] = c; r["px"] = b[-1][4]; R.append(r); C[c] = b
    time.sleep(.08)
R.sort(key=lambda r: -r["score"])
json.dump({"at": now, "ranges": R[:12], "candles": {r["c"]: C[r["c"]] for r in R[:3]}}, open("research/rangescan.json", "w"))
for r in R[:12]:
    print(r)
