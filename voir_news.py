"""« Coulisses des news » du dashboard : la curiosité du public (visites Wikipédia, classement des applications) et les paris suspects (Polymarket, lecture seule).
Sources publiques et gratuites, sans clé. Une valeur absente reste absente. Écrit dans voir.json, à côté des autres données."""
import json, re, time, datetime as dt, urllib.parse, urllib.request, urllib.error

UTC = dt.timezone.utc
UA = {"User-Agent": "perps-collector/1.0 (https://github.com/cgform-source/perps-collector)", "Accept": "application/json"}
# page Wikipédia (en anglais, la plus lue) de chaque société ou sujet
WIKI = {"NVDA": "Nvidia", "TSLA": "Tesla,_Inc.", "AAPL": "Apple_Inc.", "MSFT": "Microsoft", "AMZN": "Amazon_(company)", "GOOGL": "Google", "META": "Meta_Platforms", "MSTR": "Strategy_Inc.", "COIN": "Coinbase", "PLTR": "Palantir_Technologies",
        "AVGO": "Broadcom", "MU": "Micron_Technology", "SNDK": "Sandisk", "INTC": "Intel", "ORCL": "Oracle_Corporation", "NFLX": "Netflix", "HOOD": "Robinhood_Markets", "CRCL": "Circle_(company)", "CRWV": "CoreWeave", "BABA": "Alibaba_Group",
        "TSM": "TSMC", "ARM": "Arm_Holdings", "SMCI": "Supermicro", "RKLB": "Rocket_Lab", "LLY": "Eli_Lilly_and_Company", "COST": "Costco", "RIVN": "Rivian", "GME": "GameStop", "AMD": "AMD", "SPCX": "SpaceX", "ANT": "Anthropic", "ASML": "ASML_Holding",
        "QCOM": "Qualcomm", "MRVL": "Marvell_Technology", "AMAT": "Applied_Materials", "LRCX": "Lam_Research", "IBM": "IBM", "DELL": "Dell_Technologies", "RDDT": "Reddit", "RBLX": "Roblox_Corporation", "SNOW": "Snowflake_Inc.", "CRWD": "CrowdStrike",
        "NET": "Cloudflare", "NOW": "ServiceNow", "PANW": "Palo_Alto_Networks", "EBAY": "EBay", "DKNG": "DraftKings", "HIMS": "Hims_%26_Hers_Health", "MRNA": "Moderna", "NOK": "Nokia", "WDC": "Western_Digital", "STX": "Seagate_Technology", "TTWO": "Take-Two_Interactive",
        "ZM": "Zoom_Communications", "BB": "BlackBerry_Limited", "BE": "Bloom_Energy", "GLW": "Corning_Inc.", "NBIS": "Nebius_Group", "MELI": "Mercado_Libre", "NU": "Nubank", "BX": "Blackstone_Inc.", "CVX": "Chevron_Corporation", "ACN": "Accenture", "ICE": "Intercontinental_Exchange",
        "BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana_(blockchain_platform)", "XRP": "XRP_Ledger", "DOGE": "Dogecoin", "GOLD": "Gold", "CL": "West_Texas_Intermediate"}
# applications américaines dont le rang dit quelque chose du token
APPS = {"HOOD": ["robinhood"], "COIN": ["coinbase"], "META": ["threads", "instagram", "whatsapp", "facebook"], "GOOGL": ["google gemini"], "NFLX": ["netflix"], "RDDT": ["reddit"], "RBLX": ["roblox"], "DKNG": ["draftkings"], "TSLA": ["tesla"], "ANT": ["claude"], "NU": ["nubank"],
        "AMZN": ["amazon shopping"], "HIMS": ["hims"], "ZM": ["zoom"], "BTC": ["coinbase"], "EBAY": ["ebay"]}
# mots cherchés sur les sites de paris, et mots qui doivent être dans la question (pour écarter « apple » le fruit)
PARIS = {"NVDA": "Nvidia", "TSLA": "Tesla", "AAPL": "Apple", "MSFT": "Microsoft", "AMZN": "Amazon", "GOOGL": "Google", "META": "Meta", "MSTR": "MicroStrategy", "COIN": "Coinbase", "PLTR": "Palantir", "INTC": "Intel", "NFLX": "Netflix", "HOOD": "Robinhood", "AMD": "AMD",
         "SPCX": "SpaceX", "ANT": "Anthropic", "OPENAI": "OpenAI", "GME": "GameStop", "MU": "Micron", "TSM": "TSMC", "ORCL": "Oracle", "BABA": "Alibaba", "BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "XRP": "XRP", "HYPE": "Hyperliquid", "SP500": "S&P 500", "GOLD": "gold", "CL": "crude oil", "FED": "Fed"}
GAMMA, DATA = "https://gamma-api.polymarket.com", "https://data-api.polymarket.com"


def lit(u, to=15):
    for n in range(3):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=to).read())
        except urllib.error.HTTPError as e:
            if e.code in (404, 400): return None
            if e.code != 429 or n == 2: raise
            time.sleep(4 * (n + 1))


def curieux(J, old, now, lit=lit, pause=.12):
    """visites par jour depuis 45 jours, et rang des applications (l'historique du rang se construit ici, passage après passage)"""
    o = {}; vieux = old.get("cu") or {}; a, b = (now - dt.timedelta(days=46)).strftime("%Y%m%d00"), now.strftime("%Y%m%d00"); ko = 0
    for t, p in WIKI.items():
        if t not in J and t not in ("BTC", "ETH", "SOL", "XRP", "DOGE"): continue
        try:
            j = lit(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{p}/daily/{a}/{b}"); time.sleep(pause)
            v = [[f"{x['timestamp'][:4]}-{x['timestamp'][4:6]}-{x['timestamp'][6:8]}", int(x["views"])] for x in (j or {}).get("items", [])]
        except Exception: v = []; ko += 1
        if len(v) >= 20: o[t] = {"v": v[-45:]}
        elif t in vieux: o[t] = {k: vieux[t][k] for k in vieux[t] if k == "v"}
    try:
        j = lit("https://rss.applemarketingtools.com/api/v2/us/apps/top-free/100/apps.json") or {}; L = [str(x.get("name", "")).lower() for x in (j.get("feed") or {}).get("results", [])]
        if len(L) >= 50:
            h = now.strftime("%Y-%m-%dT%H")
            for t, N in APPS.items():
                r = [i + 1 for i, n in enumerate(L) for q in N if re.search(r"(^|\W)" + re.escape(q) + r"(\W|$)", n)]; A = [x for x in ((vieux.get(t) or {}).get("a") or []) if x[0] != h][-119:]
                if r or A: o.setdefault(t, {})["a"] = A + [[h, min(r) if r else 101]]
    except Exception as e: print("applications", type(e).__name__, str(e)[:120]); [o.setdefault(t, {}).__setitem__("a", q["a"]) for t, q in vieux.items() if q.get("a")]
    print("curiosité :", sum(1 for q in o.values() if q.get("v")), "pages lues ·", ko, "en échec ·", sum(1 for q in o.values() if q.get("a")), "applications"); return o


def nombre(x):
    try: return float(x)
    except Exception: return 0.


def paris(old, now, lit=lit, pause=.15, MIN=2000., MAX=.35, JOURS=7):
    """des comptes neufs misent gros sur une réponse à laquelle presque personne ne croit : la liste, rien d'autre. Lecture seule, aucun nom de joueur gardé."""
    M = {}; t0 = int(now.timestamp()); sem = t0 - JOURS * 86400
    for tok, mot in PARIS.items():
        try: j = lit(f"{GAMMA}/public-search?" + urllib.parse.urlencode({"q": mot, "limit_per_type": 20, "events_status": "active", "search_profiles": "false", "search_tags": "false"})) or {}
        except Exception as e: print("recherche", tok, type(e).__name__); continue
        time.sleep(pause)
        for e in j.get("events") or []:
            for m in e.get("markets") or []:
                q = str(m.get("question") or e.get("title") or ""); c = m.get("conditionId")
                if not c or m.get("closed") or not re.search(r"(^|\W)" + re.escape(mot) + r"(\W|$)", q + " " + str(e.get("title") or ""), re.I): continue
                if nombre(m.get("volume")) < 3000: continue
                try: P = [float(x) for x in json.loads(m.get("outcomePrices") or "[]")]; O = json.loads(m.get("outcomes") or "[]")
                except Exception: P, O = [], []
                M.setdefault(c, {"t": tok, "q": q[:160], "u": e.get("slug") or m.get("slug") or "", "fin": str(m.get("endDate") or "")[:10], "P": P, "O": O})
    C = list(M); T = []
    for i in range(0, len(C), 20):
        try: j = lit(f"{DATA}/v2/trades?" + urllib.parse.urlencode({"condition": ",".join(C[i:i + 20]), "filter_type": "CASH", "filter_amount": MIN, "side": "BUY", "limit": 1000})) or {}
        except Exception as e: print("mises", type(e).__name__); continue
        T += [x for x in j.get("data") or [] if t0 - int(x.get("timestamp") or 0) < 3 * 86400 and 0 < nombre(x.get("price")) <= MAX and x.get("proxy_wallet")]; time.sleep(pause)
    W = {}
    for w in {x["proxy_wallet"] for x in sorted(T, key=lambda x: -nombre(x["size"]) * nombre(x["price"]))[:240]}:
        if len(W) >= 80: break
        try: j = lit(f"{DATA}/v2/trades?" + urllib.parse.urlencode({"user": w, "start": 1, "end": sem, "limit": 1})) or {}; W[w] = not (j.get("data") or []) if "data" in j else None
        except Exception: W[w] = None
        time.sleep(pause)
    G = {}
    for x in T:
        if W.get(x["proxy_wallet"]) is not True: continue
        g = G.setdefault((x["condition_id"], int(x.get("outcome_index") or 0)), {"w": {}, "a": 0, "p": []}); d = nombre(x["size"]) * nombre(x["price"]); g["w"][x["proxy_wallet"]] = g["w"].get(x["proxy_wallet"], 0) + d; g["a"] = max(g["a"], int(x["timestamp"])); g["p"].append(nombre(x["price"])); g["o"] = str(x.get("outcome") or "")
    R = []
    for (c, k), g in G.items():
        m = M.get(c); n, usd = len(g["w"]), sum(g["w"].values())
        if not m or not (n >= 3 or n >= 2 and usd >= 10000 or usd >= 25000): continue
        R.append({"t": m["t"], "q": m["q"], "o": g["o"], "p": round(m["P"][k], 3) if k < len(m["P"]) else round(g["p"][-1], 3), "p0": round(min(g["p"]), 3), "n": n, "usd": round(usd), "at": g["a"] * 1000, "u": m["u"], "fin": m["fin"], "c": c[:14] + str(k)})
    A = {x["c"]: x for x in (old.get("pa") or {}).get("L", []) if now.timestamp() * 1000 - x["at"] < 21 * 864e5}; A.update({x["c"]: x for x in R}); L = sorted(A.values(), key=lambda x: -x["at"])[:60]
    print("paris :", len(M), "questions suivies ·", len(T), "grosses mises peu crues ·", sum(1 for v in W.values() if v), "comptes neufs ·", len(R), "alertes"); return {"at": now.isoformat(timespec="seconds"), "nq": len(M), "nb": len(T), "L": L}
