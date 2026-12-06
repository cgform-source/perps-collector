"""Recherche C13, hors production : classement des meilleurs traders Hyperliquid pour l'onglet « Traders » du dashboard,
et test honnête « copier les 10 premiers ». Données 100 % publiques (classement officiel, positions et ordres publics).
Écrit research/traders.json (classement + positions du moment + résumé du test) et research/traders_state.json (état du test).
Mode complet (classement recalculé) la nuit ou si l'état est absent ; sinon mode horaire (positions + test seulement)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, sys, time, math, urllib.request
import trader

LB = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
os.makedirs("research", exist_ok=True)
OUT, STATE = "research/traders.json", "research/traders_state.json"
NOW = int(time.time() * 1000)
DAY = 86400000
FEE = 0.0013  # aller-retour, comme partout dans le dashboard
TEST_N, TEST_NTL = 10, 1000.0

def load(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d

prev = load(OUT, {})
state = load(STATE, {"open": {}, "closed": [], "since": NOW})
full = ("--full" in sys.argv) or not prev.get("rows") or (time.gmtime().tm_hour == 3) or (NOW - prev.get("full_t", 0) > 26 * 3600 * 1000) or prev.get("v") != 2

def post(body, tries=4):
    for k in range(tries):
        try:
            return trader.post(body, timeout=25)
        except Exception as e:
            if k == tries - 1:
                print("  échec", body.get("type"), str(body.get("user", ""))[:10], type(e).__name__, flush=True)
                return None
            time.sleep(4 + 6 * k)

def keep(c):
    c = str(c)
    return c.startswith("xyz:") or (":" not in c and "@" not in c and "/" not in c)

def f(x):
    try:
        return float(x)
    except Exception:
        return 0.0

# ---------- classement (mode complet) ----------
rows = prev.get("rows", [])
if full:
    req = urllib.request.Request(LB, headers={"User-Agent": "Mozilla/5.0"})
    lb = json.load(urllib.request.urlopen(req, timeout=120))["leaderboardRows"]
    print("classement officiel :", len(lb), "comptes", flush=True)
    cand = []
    for r in lb:
        wp = {w: v for w, v in r.get("windowPerformances", [])}
        acct = f(r.get("accountValue"))
        m, a, w, d = wp.get("month", {}), wp.get("allTime", {}), wp.get("week", {}), wp.get("day", {})
        if acct < 10000 or f(m.get("pnl")) <= 0:
            continue
        vlm_m = f(m.get("vlm"))
        cand.append({"a": r["ethAddress"].lower(), "nm": r.get("displayName") or "", "acct": round(acct),
                     "pnl": {"d": round(f(d.get("pnl"))), "w": round(f(w.get("pnl"))), "m": round(f(m.get("pnl"))), "all": round(f(a.get("pnl")))},
                     "roi": {"d": round(f(d.get("roi")) * 100, 2), "w": round(f(w.get("roi")) * 100, 2), "m": round(f(m.get("roi")) * 100, 2), "all": round(f(a.get("roi")) * 100, 2)},
                     "vlm_m": round(vlm_m),
                     # teneur de marché : énorme volume pour un rendement minuscule (gagne sur le volume, pas copiable)
                     "mm": bool(acct > 0 and vlm_m / acct > 150 and f(m.get("roi")) < 0.05)})
    cand.sort(key=lambda x: -x["pnl"]["m"])
    top = cand[:220]
    seen = {c["a"] for c in top}
    for c in sorted(cand, key=lambda x: -x["pnl"]["all"])[:80]:
        if c["a"] not in seen:
            top.append(c); seen.add(c["a"])
    print("candidats :", len(top), flush=True)
    out = []
    for i, c in enumerate(top):
        a = c["a"]
        pf = post({"type": "portfolio", "user": a})
        time.sleep(0.25)
        months, pos_m, curve = 0, 0, []
        if pf:
            P = {w: v for w, v in pf}
            ph = (P.get("allTime") or {}).get("pnlHistory") or []
            ph = [(int(t), f(v)) for t, v in ph]
            if len(ph) >= 2:
                # régularité : sur les 12 derniers mois, combien de mois le PnL cumulé a monté
                for k in range(12):
                    t1, t0 = NOW - k * 30 * DAY, NOW - (k + 1) * 30 * DAY
                    if ph[0][0] > t0 + 5 * DAY:
                        break
                    v1 = [v for t, v in ph if t <= t1]
                    v0 = [v for t, v in ph if t <= t0]
                    if not v1 or not v0:
                        break
                    months += 1
                    pos_m += 1 if v1[-1] - v0[-1] > 0 else 0
            mh = [(int(t), f(v)) for t, v in ((P.get("month") or {}).get("pnlHistory") or [])]
            if mh:
                step = max(1, len(mh) // 40)
                curve = [round(v) for t, v in mh[::step]] + [round(mh[-1][1])]
        fl = [x for x in (post({"type": "userFills", "user": a, "aggregateByTime": True}) or []) if int(x.get("time", 0)) >= NOW - 30 * DAY]  # les 2000 plus récentes
        time.sleep(0.25)
        tot, stk, by, closes, wins = 0.0, 0.0, {}, 0, 0
        for x in fl:
            if not keep(x.get("coin")) and not str(x.get("coin", "")).startswith("xyz:"):
                continue
            n = f(x.get("px")) * f(x.get("sz"))
            tot += n
            if str(x.get("coin")).startswith("xyz:"):
                stk += n
            by[x["coin"]] = by.get(x["coin"], 0) + n
            if "Close" in str(x.get("dir", "")):
                closes += 1
                wins += 1 if f(x.get("closedPnl")) > 0 else 0
        c.update({"reg": [pos_m, months], "stk": round(stk / tot * 100) if tot else 0,
                  "mk": [k for k, v in sorted(by.items(), key=lambda kv: -kv[1])[:4]],
                  "nf": len(fl), "cl": closes, "wr": round(wins / closes * 100) if closes else None, "curve": curve})
        out.append(c)
        if i % 25 == 0:
            print("  ", i, a[:10], c["reg"], c["stk"], flush=True)
    rows = out
    full_t = NOW
else:
    full_t = prev.get("full_t", 0)

def score(r):
    pm, n = (r.get("reg") or [0, 0])
    return (pm / n if n else 0) * min(1, n / 6), r["pnl"]["m"]

# ---------- positions et ordres du moment (les 60 premiers non teneurs de marché) ----------
ctx = post({"type": "metaAndAssetCtxs", "dex": "xyz"}) or [{"universe": []}, []]
mark = {}
for u, cx in zip(ctx[0]["universe"], ctx[1]):
    nm = u["name"] if ":" in u["name"] else "xyz:" + u["name"]
    mark[nm] = f(cx.get("markPx") or cx.get("midPx"))
main = post({"type": "metaAndAssetCtxs"}) or [{"universe": []}, []]
for u, cx in zip(main[0]["universe"], main[1]):
    mark[u["name"]] = f(cx.get("markPx") or cx.get("midPx"))

ranked = sorted([r for r in rows if not r.get("mm")], key=lambda r: score(r), reverse=True)
live = {}
for r in ranked[:60]:
    a = r["a"]; ps, os_ = [], []
    for dex in ("xyz", ""):
        body = {"type": "clearinghouseState", "user": a}
        if dex:
            body["dex"] = dex
        cs = post(body)
        time.sleep(0.15)
        for z in (cs or {}).get("assetPositions", []):
            p = z.get("position") or {}
            if f(p.get("szi")) and keep(p.get("coin")):
                ps.append({"c": p["coin"], "q": f(p["szi"]), "e": f(p.get("entryPx")), "lev": (p.get("leverage") or {}).get("value"), "pl": round(f(p.get("unrealizedPnl")), 2)})
        ob = {"type": "frontendOpenOrders", "user": a}
        if dex:
            ob["dex"] = dex
        oo = post(ob) or []
        time.sleep(0.15)
        os_ += [o for o in oo if keep(o.get("coin")) and not o.get("reduceOnly")]
    live[a] = {"ps": ps, "no": len(os_)}
    r["open"] = {"ps": len(ps), "no": len(os_), "stk": sum(1 for p in ps if p["c"].startswith("xyz:"))}

# ---------- test honnête : copier les positions ACTIONS des 10 premiers (actifs sur les actions), au relevé suivant ----------
tops = [r["a"] for r in ranked if r.get("stk", 0) >= 30][:TEST_N]
opn = state.get("open", {})
cur = {}
for a in tops:
    for p in live.get(a, {}).get("ps", []):
        if p["c"].startswith("xyz:") and mark.get(p["c"]):
            cur[a + "|" + p["c"] + "|" + ("L" if p["q"] > 0 else "S")] = p
for k, p in cur.items():
    if k not in opn:
        opn[k] = {"t": NOW, "px": mark[p["c"]]}  # on entre au prix du relevé, donc APRÈS lui (retard réel)
for k in list(opn):
    a, c, s = k.split("|")
    if k in cur:
        continue
    px = mark.get(c)
    if not px:
        continue
    o = opn.pop(k)
    g = (px / o["px"] - 1) * (1 if s == "L" else -1) - FEE
    state["closed"].append({"a": a[:10], "c": c, "s": s, "t0": o["t"], "t1": NOW, "r": round(g * 100, 3)})
state["open"] = opn
cl = state["closed"][-5000:]
state["closed"] = cl
n = len(cl)
wins = sum(1 for x in cl if x["r"] > 0)
def wil(k, n, z=1.96):
    if not n:
        return None
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round((c - h) * 100, 1), round((c + h) * 100, 1)]
openpl = sum(((mark.get(k.split("|")[1], o["px"]) / o["px"] - 1) * (1 if k.endswith("|L") else -1) - FEE) for k, o in opn.items())
test = {"since": state.get("since", NOW), "n": n, "wins": wins, "wr_ci": wil(wins, n),
        "pnl_usd": round(sum(x["r"] for x in cl) / 100 * TEST_NTL, 2), "open": len(opn), "open_usd": round(openpl * TEST_NTL, 2),
        "ntl": TEST_NTL, "delay": "jusqu'à 1 h (relevé horaire)", "last": cl[-8:]}

json.dump(state, open(STATE, "w"))
res = {"v": 2, "t": NOW, "full_t": full_t, "rows": sorted(rows, key=lambda r: score(r), reverse=True)[:150], "live": {a: v["ps"] for a, v in live.items()}, "test": test}
json.dump(res, open(OUT, "w"), separators=(",", ":"))
print("écrit :", len(res["rows"]), "traders ·", len(live), "relevés · test", n, "clôturés,", len(opn), "ouverts", flush=True)
