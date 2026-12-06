"""Branchements de la grande recherche GitHub (déc. 2026), tous en lecture seule et en test (challenger) :

- marchés de prédiction (Polymarket, Kalshi) : probabilités publiques sur la Fed, la récession, l'inflation et
  quelques actifs suivis (même API publique que celle qu'utilise pmxt) ;
- presse Google News par action (bibliothèque gnews) ;
- texte complet des articles liés aux alertes graves (trafilatura) : l'article parle-t-il bien de l'actif ?
- mouvements inhabituels sur Hyperliquid (pyod, détection d'anomalies sur bougies 1 h) ;
- lignes de tendance obliques (trendln) sur bougies 4 h.

Chaque partie a sa cadence et son budget de temps ; une erreur n'arrête pas les autres. Aucune donnée personnelle.
Sortie : feed["predict"], feed["gnews"], feed["alert_text"], feed["anom"], feed["trendl"] ; état : data/extras_state.json.
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import hashlib, json, math, os, re, time, urllib.request, urllib.parse

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FEED, STATE = os.path.join(D, "feed.json"), os.path.join(D, "extras_state.json")
KEEPF = os.path.join(D, "extras_keep.json")
NOW = int(time.time() * 1000)
T0 = time.time()
UA = {"User-Agent": "Mozilla/5.0 (perps-collector)"}
H = 3600e3


def jget(u, timeout=20, headers=None):
    with urllib.request.urlopen(urllib.request.Request(u, headers=headers or UA), timeout=timeout) as r:
        return json.loads(r.read())


def hl(body, timeout=25):
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps(body).encode(), headers={**UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def due(S, k, every_h):
    return NOW - (S.get("at", {}).get(k) or 0) >= every_h * H


def mark(S, k):
    S.setdefault("at", {})[k] = NOW


def budget(sec):
    return time.time() - T0 < sec


# ---------------------------------------------------------------- marchés de prédiction
PRED_RX = [("fed", r"\b(fed|fomc|interest rates?|rate cut|rate hike|powell)\b"), ("récession", r"\brecession\b"),
           ("inflation", r"\b(inflation|cpi)\b"), ("emploi", r"\b(unemployment|jobs report|nonfarm|payrolls)\b")]
ASSET_RX = {"NVDA": r"\bnvidia\b", "TSLA": r"\btesla\b", "AAPL": r"\bapple\b", "MSFT": r"\bmicrosoft\b", "AMZN": r"\bamazon\b",
            "GOOGL": r"\b(google|alphabet)\b", "META": r"\bmeta\b", "BTC": r"\bbitcoin\b|\bbtc\b", "ETH": r"\bethereum\b|\beth\b",
            "SOL": r"\bsolana\b", "HYPE": r"\bhyperliquid\b", "COIN": r"\bcoinbase\b", "MSTR": r"\bmicrostrategy\b|\bstrategy inc\b",
            "GOLD": r"\bgold\b", "CL": r"\b(crude|oil price|wti)\b", "SP500": r"\bs&p ?500\b"}


def predict(S, out):
    rows = []
    try:
        L = jget("https://gamma-api.polymarket.com/markets?active=true&closed=false&limit=500&order=volume24hr&ascending=false")
        for m in L:
            q = str(m.get("question") or "")
            ql = q.lower()
            tags = [k for k, rx in PRED_RX if re.search(rx, ql)] + [a for a, rx in ASSET_RX.items() if re.search(rx, ql)]
            if not tags:
                continue
            try:
                pr = json.loads(m.get("outcomePrices") or "[]")
                oc = json.loads(m.get("outcomes") or "[]")
                p = float(pr[oc.index("Yes")]) if "Yes" in oc else float(pr[0])
            except Exception:
                continue
            v = float(m.get("volume24hr") or 0)
            if v < 20000:
                continue
            rows.append({"q": q[:160], "p": round(p, 3), "vol24": round(v), "end": m.get("endDate"), "tags": tags, "src": "Polymarket",
                         "url": "https://polymarket.com/market/" + str(m.get("slug") or "")})
    except Exception as e:
        out.setdefault("errors", {})["polymarket"] = str(e)[:100]
    try:
        j = jget("https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXFED&status=open&with_nested_markets=true&limit=3")
        for ev in (j.get("events") or [])[:2]:
            for m in (ev.get("markets") or [])[:12]:
                p = m.get("last_price") or m.get("yes_bid")
                if p is None:
                    continue
                rows.append({"q": (ev.get("title") or "Fed") + " : " + str(m.get("yes_sub_title") or m.get("subtitle") or m.get("ticker")), "p": round(float(p) / 100, 3),
                             "vol24": int(m.get("volume_24h") or 0), "end": m.get("close_time"), "tags": ["fed"], "src": "Kalshi",
                             "url": "https://kalshi.com/markets/kxfed"})
    except Exception as e:
        out.setdefault("errors", {})["kalshi"] = str(e)[:100]
    rows.sort(key=lambda r: -r["vol24"])
    rows = rows[:40]
    # questions traduites en français (Google, cache dans l'état ; en cas d'échec la question reste en anglais)
    trc = S.setdefault("q_fr", {})
    for r in rows:
        q = r["q"]
        if q not in trc and budget(400):
            try:
                j = jget("https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=fr&dt=t&q=" + urllib.parse.quote(q), timeout=8)
                trc[q] = "".join(seg[0] for seg in j[0] if seg and seg[0])
                time.sleep(0.3)
            except Exception:
                break
        if trc.get(q):
            r["q_fr"] = trc[q]
    if len(trc) > 400:
        S["q_fr"] = {r["q"]: trc[r["q"]] for r in rows if r["q"] in trc}
    out["predict"] = {"at": NOW, "rows": rows,
                      "note": "Probabilités publiques des marchés de prédiction (paris d'argent réel), en lecture seule. Affichées à titre d'information, pas encore utilisées dans les scénarios."}


# ---------------------------------------------------------------- presse Google News
GN = {"NVDA": "Nvidia", "AAPL": "Apple", "MSFT": "Microsoft", "AMZN": "Amazon", "GOOGL": "Alphabet Google", "META": "Meta Platforms",
      "TSLA": "Tesla", "AMD": "AMD", "PLTR": "Palantir", "COIN": "Coinbase", "MSTR": "MicroStrategy Strategy", "NFLX": "Netflix",
      "HOOD": "Robinhood", "ORCL": "Oracle", "AVGO": "Broadcom", "MU": "Micron", "INTC": "Intel", "COST": "Costco", "CRWV": "CoreWeave",
      "NBIS": "Nebius", "SNDK": "SanDisk", "BABA": "Alibaba", "SKHX": "SK Hynix", "SMSN": "Samsung Electronics"}


# ---------------------------------------------------------------- paris par actif (Polymarket, recherche par nom)
PM_NAMES = dict(GN, BTC="Bitcoin", ETH="Ethereum", SOL="Solana", HYPE="Hyperliquid", XRP="XRP", DOGE="Dogecoin",
                GOLD="Gold", SILVER="Silver", CL="Crude Oil", TSLA="Tesla", SPY="S&P 500")


KB = "https://api.elections.kalshi.com/trade-api/v2"


def kalshi_by(S, by, coins):
    """Kalshi en lecture seule : séries dont le titre cite l'actif, puis leurs marchés ouverts les plus actifs."""
    sc = S.setdefault("kalshi_series", {})
    if NOW - (sc.get("at") or 0) > 12 * H or not sc.get("L"):
        L = []
        for cat in ("Financials", "Crypto", "Companies", "Economics"):
            try:
                j = jget(KB + "/series?category=" + urllib.parse.quote(cat), timeout=15)
                for x in j.get("series") or []:
                    L.append({"t": x.get("ticker"), "ti": str(x.get("title") or "")[:140]})
                time.sleep(0.2)
            except Exception:
                continue
        if L:
            S["kalshi_series"] = sc = {"at": NOW, "L": L}
    series = sc.get("L") or []
    seen = set()
    for c in coins:
        sym = c.split(":")[-1].upper()
        name = PM_NAMES.get(sym)
        if not name or sym in seen or not budget(395):
            continue
        seen.add(sym)
        rx = re.compile(r"\b(" + re.escape(name.split()[0].lower()) + r"|" + re.escape(sym.lower()) + r")\b")
        hits, ht = [], set()
        for x in series:
            if x.get("t") and x["t"] not in ht and rx.search(x["ti"].lower()):
                ht.add(x["t"])
                hits.append(x)
        hits = hits[:4]
        rows = []
        for x in hits:
            try:
                j = jget(KB + "/events?status=open&with_nested_markets=true&limit=5&series_ticker=" + urllib.parse.quote(x["t"]), timeout=15)
                time.sleep(0.2)
            except Exception:
                continue
            for ev in j.get("events") or []:
                for m in ev.get("markets") or []:
                    def cents(k):
                        v = m.get(k)
                        if v is None:
                            v = m.get(k + "_dollars")
                            return float(v) if v not in (None, "") else None
                        return float(v) / 100
                    bid, ask, last = cents("yes_bid"), cents("yes_ask"), cents("last_price")
                    p = (bid + ask) / 2 if bid and ask and ask > bid else last
                    if p is None or not (0.08 <= p <= 0.92):
                        continue
                    vol = float(m.get("volume_24h") or m.get("volume_24h_fp") or 0)
                    sub = str(m.get("yes_sub_title") or m.get("subtitle") or "")
                    q = (str(ev.get("title") or x["ti"]) + (" : " + sub if sub else ""))[:160]
                    rows.append({"id": "k:" + str(m.get("ticker")), "q": q, "kind": "yes", "p": round(p, 3), "vol24": round(vol),
                                 "end": m.get("close_time"), "src": "Kalshi", "url": "https://kalshi.com/markets/" + str(x["t"]).lower()})
        rows = list({r["id"]: r for r in rows}.values())
        rows.sort(key=lambda r: -r["vol24"])
        if rows:
            by.setdefault(sym, []).extend(rows[:2])


def pm_calib(S, by, out):
    """Les paris Polymarket disent-ils vrai ? On note les probabilités vues (au plus 6 relevés par marché, à 1 h d'écart),
    puis l'issue quand le marché est tranché. Dès 150 issues, on mesure si une correction Venn-ABERS fait mieux sur les
    marchés les plus récents ; la page n'affiche le chiffre corrigé que si c'est prouvé."""
    C = S.setdefault("pm_cal", {"open": {}, "done": []})
    op = C["open"]
    for L in by.values():
        for r in L:
            if r.get("src") != "Polymarket" or not r.get("id"):
                continue
            o = op.setdefault(r["id"], {"end": r.get("end"), "kind": r["kind"], "s": []})
            if not o["s"] or NOW - o["s"][-1][0] >= H:
                o["s"].append([NOW, r["p"]])
                del o["s"][:-6]
    import calendar
    n_res = 0
    for mid, o in list(op.items()):
        try:
            end = o.get("end")
            te = calendar.timegm(time.strptime((end + "T23:59:59")[:19] if len(end) == 10 else end[:19], "%Y-%m-%dT%H:%M:%S")) * 1000 if end else 0
        except Exception:
            te = 0
        if not te or te > NOW - 2 * H:
            if te and NOW - te > 20 * 24 * H:
                op.pop(mid, None)
            continue
        if n_res >= 25 or not budget(400):
            break
        n_res += 1
        try:
            m = jget("https://gamma-api.polymarket.com/markets/" + urllib.parse.quote(str(mid)), timeout=10)
            if not m.get("closed"):
                if NOW - te > 7 * 24 * H:
                    op.pop(mid, None)
                continue
            oc = json.loads(m.get("outcomes") or "[]")
            pr = [float(x) for x in json.loads(m.get("outcomePrices") or "[]")]
            i = oc.index("Up") if "Up" in oc else oc.index("Yes") if "Yes" in oc else None
            if i is None or len(pr) != len(oc) or max(pr) < .9:
                op.pop(mid, None)
                continue
            y = 1 if pr[i] >= .9 else 0
            for t, p in o["s"]:
                if t < te:
                    C["done"].append([round(p, 3), y, o["kind"]])
            op.pop(mid, None)
            time.sleep(0.15)
        except Exception:
            continue
    C["done"] = C["done"][-3000:]
    done = C["done"]
    res = {"n": len(done), "need": 150}
    if len(done) >= 150:
        import calib
        p = [d[0] for d in done]
        y = [d[1] for d in done]
        t = calib.split_test(p, y)
        if t:
            res.update(t)
            if t["better"]:
                res["map"], res["how"] = calib.va_fit(p, y)
    out.setdefault("pmk_cal", res)


def pmk(S, out, coins):
    """Pour chaque actif analysé : les paris Polymarket ouverts qui le citent (hausse/baisse du jour, seuils de prix, résultats).
    Lecture seule. Garde un historique court pour donner la probabilité d'il y a environ 1 h."""
    hist = S.setdefault("pm_hist", {})
    trc = S.setdefault("q_fr", {})
    by = {}
    seen = set()
    for c in coins:
        sym = c.split(":")[-1].upper()
        name = PM_NAMES.get(sym)
        if not name or sym in seen or not budget(380):
            continue
        seen.add(sym)
        rx = re.compile(r"\b(" + re.escape(name.split()[0].lower()) + r"|" + re.escape(sym.lower()) + r")\b")
        try:
            j = jget("https://gamma-api.polymarket.com/public-search?q=" + urllib.parse.quote(name) + "&limit_per_type=20&events_status=active", timeout=12)
        except Exception as e:
            out.setdefault("errors", {})["pmk:" + sym] = str(e)[:80]
            continue
        rows = []
        for ev in (j.get("events") or []) if isinstance(j, dict) else []:
            for m in ev.get("markets") or []:
                try:
                    if m.get("closed") or m.get("active") is False:
                        continue
                    q = str(m.get("question") or ev.get("title") or "")
                    if not rx.search(q.lower()):
                        continue
                    end = m.get("endDate") or ev.get("endDate")
                    if end:
                        import calendar
                        te = calendar.timegm(time.strptime((end + "T23:59:59")[:19] if len(end) == 10 else end[:19], "%Y-%m-%dT%H:%M:%S")) * 1000
                        if te < NOW:
                            continue
                    oc = json.loads(m.get("outcomes") or "[]")
                    pr = [float(x) for x in json.loads(m.get("outcomePrices") or "[]")]
                    if len(oc) != 2 or len(pr) != 2:
                        continue
                    if "Up" in oc:
                        kind, p = "updown", pr[oc.index("Up")]
                    elif "Yes" in oc:
                        kind, p = "yes", pr[oc.index("Yes")]
                    else:
                        continue
                    if kind == "yes" and not (0.03 <= p <= 0.97):
                        continue
                    mid = str(m.get("id") or m.get("slug"))
                    rows.append({"id": mid, "src": "Polymarket", "q": q[:160], "kind": kind, "p": round(p, 3), "vol24": round(float(m.get("volume24hr") or 0)),
                                 "end": end, "url": "https://polymarket.com/market/" + str(m.get("slug") or "")})
                except Exception:
                    continue
        ups = sorted([r for r in rows if r["kind"] == "updown"], key=lambda r: r["end"] or "")[:1]
        oth = sorted([r for r in rows if r["kind"] == "yes"], key=lambda r: -r["vol24"])[:3]
        keep = ups + oth
        for r in keep:
            h = hist.setdefault(r["id"], [])
            h.append([NOW, r["p"]])
            del h[:-12]
            old = [x for x in h if 40 * 60e3 <= NOW - x[0] <= 100 * 60e3]
            if old:
                r["p1h"] = min(old, key=lambda x: abs(NOW - x[0] - 36e5))[1]
        if keep:
            by[sym] = keep
        time.sleep(0.25)
    # paris Kalshi qui citent l'actif (séries des catégories finance, crypto, entreprises)
    try:
        kalshi_by(S, by, coins)
    except Exception as e:
        out.setdefault("errors", {})["kalshi_actifs"] = str(e)[:100]
    # traductions à la fin (les recherches passent d'abord), cache dans l'état
    T1 = time.time()
    for L in by.values():
        for r in L:
            if r["kind"] == "yes" and r["q"] not in trc and time.time() - T1 < 60:
                try:
                    jj = jget("https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=fr&dt=t&q=" + urllib.parse.quote(r["q"]), timeout=8)
                    trc[r["q"]] = "".join(seg[0] for seg in jj[0] if seg and seg[0])
                    time.sleep(0.15)
                except Exception:
                    pass
            if trc.get(r["q"]):
                r["q_fr"] = trc[r["q"]]
    try:
        pm_calib(S, by, out)
    except Exception as e:
        out.setdefault("errors", {})["pm_calib"] = str(e)[:100]
    live = {r["id"] for L in by.values() for r in L}
    S["pm_hist"] = {k: v for k, v in hist.items() if k in live}
    out["pmk"] = {"at": NOW, "by": by, "n": len(seen), "cal": out.pop("pmk_cal", None),
                  "note": "Paris Polymarket (argent réel) qui citent l'actif. Information seulement, pas utilisée dans les scénarios."}


def gnews(S, out):
    try:
        from gnews import GNews
    except Exception as e:
        out.setdefault("errors", {})["gnews"] = "bibliothèque absente"
        return
    g = GNews(language="en", country="US", period="1d", max_results=5)
    by = (out.get("gnews") or {}).get("by") or {}
    for sym, name in GN.items():
        if not budget(150):
            break
        try:
            L = g.get_news(name + " stock") or []
            rows = []
            for a in L[:5]:
                try:
                    t = int(time.mktime(time.strptime(a.get("published date", "")[:25], "%a, %d %b %Y %H:%M:%S")) * 1000)
                except Exception:
                    t = None
                rows.append({"t": t, "title": str(a.get("title") or "")[:200], "src": ((a.get("publisher") or {}).get("title") or "")[:40], "url": a.get("url")})
            by[sym] = rows
            time.sleep(1.0)
        except Exception as e:
            out.setdefault("errors", {})["gnews:" + sym] = str(e)[:80]
    out["gnews"] = {"at": NOW, "by": by}


# ---------------------------------------------------------------- texte complet des articles d'alertes graves
SOCIAL = re.compile(r"(x\.com|twitter\.com|stocktwits\.com|bsky\.app|reddit\.com|t\.me|truthsocial|trumpstruth)", re.I)
NAMES = {"NVDA": ["nvidia"], "TSLA": ["tesla"], "AAPL": ["apple"], "MSFT": ["microsoft"], "AMZN": ["amazon"], "GOOGL": ["google", "alphabet"],
         "META": ["meta", "facebook"], "AMD": ["amd"], "INTC": ["intel"], "MU": ["micron"], "SP500": ["s&p", "stocks", "wall street"],
         "XYZ100": ["nasdaq", "tech stocks"], "MARCHE": ["market", "stocks"]}


def alert_text(S, out, F):
    try:
        import trafilatura
    except Exception:
        out.setdefault("errors", {})["trafilatura"] = "bibliothèque absente"
        return
    cache = S.setdefault("art", {})
    res = (out.get("alert_text") or {}).get("by") or {}
    try:  # toutes les sources de chaque alerte sont dans l'état du détecteur (le flux public n'en garde qu'une)
        full = {str(x.get("id")): x.get("urls") or [] for x in (json.load(open(os.path.join(D, "danger_state.json"))).get("alerts") or [])}
    except Exception:
        full = {}
    for a in F.get("danger") or []:
        if not budget(260):
            break
        if not isinstance(a, dict) or not a.get("active"):
            continue
        aid = str(a.get("id"))
        urls = [u for u in (full.get(aid) or a.get("urls") or [a.get("url")] or []) if u and not SOCIAL.search(u)][:4]
        asset = str(a.get("asset") or "").upper()
        keys = NAMES.get(asset, [asset.lower()])
        reads = []
        for u in urls[:2]:
            h = hashlib.sha1((asset + u).encode()).hexdigest()[:16]
            if h not in cache:  # on ne garde ni le texte ni des extraits (dépôt public) : seulement longueur et « l'actif est cité »
                try:
                    html = trafilatura.fetch_url(u)
                    txt = trafilatura.extract(html) if html else None
                    cache[h] = {"t": NOW, "len": len(txt or ""), "m": bool(txt and any(k in txt.lower() for k in keys))}
                except Exception:
                    cache[h] = {"t": NOW, "len": 0, "m": False}
            reads.append(cache[h])
        ok = [r for r in reads if r["len"] > 300]
        men = [r for r in ok if r.get("m")]
        res[aid] = {"read": len(ok), "mention": len(men), "tried": len(reads),
                    "verdict": "confirmé par l'article" if men else ("article lu, actif non cité" if ok else "article non lisible")}
    for k in list(cache):
        if NOW - cache[k].get("t", 0) > 7 * 86400e3:
            del cache[k]
    out["alert_text"] = {"at": NOW, "by": res}


# ---------------------------------------------------------------- mouvements inhabituels (pyod)
def anomalies(S, out, coins):
    try:
        import numpy as np
        from pyod.models.ecod import ECOD
    except Exception:
        out.setdefault("errors", {})["pyod"] = "bibliothèque absente"
        return
    rows = []
    for c in coins:
        if not budget(330):
            break
        try:
            cs = hl({"type": "candleSnapshot", "req": {"coin": c, "interval": "1h", "startTime": int(NOW - 35 * 86400e3), "endTime": int(NOW)}})
            if len(cs) < 300:
                continue
            o = np.array([float(k["o"]) for k in cs]); cl = np.array([float(k["c"]) for k in cs])
            hi = np.array([float(k["h"]) for k in cs]); lo = np.array([float(k["l"]) for k in cs]); v = np.array([float(k.get("v") or 0) for k in cs])
            ret = np.abs(np.log(cl / o)); rng = (hi - lo) / cl
            vmed = np.array([np.median(v[max(0, i - 48):i + 1]) or 1 for i in range(len(v))])
            vr = v / np.maximum(vmed, 1e-9)
            X = np.column_stack([ret, rng, np.log1p(vr)])
            m = ECOD().fit(X[:-1])
            s = m.decision_function(X[-1:])[0]
            ref = m.decision_scores_
            pct = float((ref < s).mean())
            if pct >= .99:
                why = []
                if vr[-1] > 3:
                    why.append("volume ×%.1f" % vr[-1])
                if ret[-1] > np.percentile(ret[:-1], 99):
                    why.append("bougie 1 h de %+.1f %%" % (100 * (cl[-1] / o[-1] - 1)))
                if rng[-1] > np.percentile(rng[:-1], 99):
                    why.append("amplitude rare")
                rows.append({"c": c, "pct": round(pct, 4), "why": why or ["combinaison inhabituelle"], "t": int(cs[-1]["t"])})
            time.sleep(0.15)
        except Exception as e:
            out.setdefault("errors", {})["pyod:" + c] = str(e)[:80]
    rows.sort(key=lambda r: -r["pct"])
    out["anom"] = {"at": NOW, "rows": rows[:12], "note": "Dernière bougie 1 h comparée aux 35 derniers jours du même actif (ECOD, bibliothèque pyod). Plus haut que 99 % des heures passées = inhabituel."}


# ---------------------------------------------------------------- lignes de tendance (trendln)
def trendlines(S, out, coins):
    try:
        import numpy as np
        import trendln
    except Exception:
        out.setdefault("errors", {})["trendln"] = "bibliothèque absente"
        return
    by = {}
    for c in coins:
        if not budget(420):
            break
        try:
            cs = hl({"type": "candleSnapshot", "req": {"coin": c, "interval": "4h", "startTime": int(NOW - 60 * 86400e3), "endTime": int(NOW)}})
            if len(cs) < 120:
                continue
            t = [int(k["t"]) for k in cs]
            hi = np.array([float(k["h"]) for k in cs]); lo = np.array([float(k["l"]) for k in cs])
            (_, pmin, mintrend, _), (_, pmax, maxtrend, _) = trendln.calc_support_resistance((lo, hi), accuracy=4)

            def best(tr, up):
                L = []
                for pts, prm in tr[:40]:
                    slope, icpt, err = float(prm[0]), float(prm[1]), float(prm[2])
                    if len(pts) < 3:
                        continue
                    i0, i1 = pts[0], pts[-1]
                    if i1 < len(cs) - 60:
                        continue
                    L.append({"pts": len(pts), "a": [t[i0], round(icpt + slope * i0, 6)], "b": [t[-1] + 4 * 3600000, round(icpt + slope * (len(cs)), 6)], "err": round(float(err), 6)})
                L.sort(key=lambda z: (-z["pts"], z["err"]))
                return L[:1]
            by[c] = {"sup": best(mintrend, True), "res": best(maxtrend, False)}
            time.sleep(0.15)
        except Exception as e:
            out.setdefault("errors", {})["trendln:" + c] = str(e)[:80]
    out["trendl"] = {"at": NOW, "by": by}


def main():
    F = json.load(open(FEED))
    S = json.load(open(STATE)) if os.path.exists(STATE) else {}
    # collect.py réécrit feed.json à chaque passage : on garde une copie des résultats pour les passages où l'étape ne tourne pas
    KEEP = json.load(open(KEEPF)) if os.path.exists(KEEPF) else {}
    old = {k: F.get(k) or KEEP.get(k) for k in ("predict", "gnews", "alert_text", "anom", "trendl", "pmk")}
    out = {k: v for k, v in old.items() if v}
    out["errors"] = {}
    coins = list(((F.get("proj") or {}).get("by") or {}).keys())
    steps = [("predict", .9, lambda: predict(S, out)), ("alert_text", .2, lambda: alert_text(S, out, F)), ("anom_v2", .9, lambda: anomalies(S, out, coins)),
             ("gnews", 2, lambda: gnews(S, out)), ("trendl_v2", 6, lambda: trendlines(S, out, coins)), ("pmk", .45, lambda: pmk(S, out, coins))]
    for k, every, fn in steps:
        if (not due(S, k, every) and out.get(k.split("_")[0])) or not budget(420):
            continue
        try:
            fn()
            mark(S, k)
        except Exception as e:
            out["errors"][k] = str(e)[:100]
    json.dump(S, open(STATE, "w"), ensure_ascii=False, separators=(",", ":"))
    F = json.load(open(FEED))
    for k in ("predict", "gnews", "alert_text", "anom", "trendl", "pmk"):
        if out.get(k):
            F[k] = out[k]
            KEEP[k] = out[k]
    if KEEP.get("sec") and not F.get("sec"):
        F["sec"] = KEEP["sec"]
    json.dump(KEEP, open(KEEPF, "w"), ensure_ascii=False, separators=(",", ":"))
    F["extras_errors"] = out["errors"]
    json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
    print("extras :", {k: bool(out.get(k)) for k in ("predict", "gnews", "alert_text", "anom", "trendl", "pmk")}, "erreurs", len(out["errors"]))


if __name__ == "__main__":
    main()
