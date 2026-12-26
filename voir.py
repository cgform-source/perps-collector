"""Calques « voir venir » du dashboard : achats obligés des ETF à levier (encours publics) et murs des options (intérêt ouvert).
Source : Yahoo Finance par yfinance. Tourne à part de la collecte (voir.yml) et n'écrit que sur la branche voir-data.
Rien n'est inventé : une valeur absente reste absente."""
import json, math, os, re, sys, time, datetime as dt, urllib.request
import yfinance as yf

UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
OUT = os.environ.get("VOIR_OUT", "voir")
INDICES = {"SP500": "^SPX", "XYZ100": "^NDX"}            # le perp suit la valeur de l'indice
HORS = {"GOLD", "SILVER", "CL", "BRENTOIL", "NATGAS", "COPPER", "PLATINUM", "PALLADIUM", "ALUMINIUM", "EUR", "JPY", "GBP", "DXY", "KR200", "JP225", "SMSN", "SKHX", "HYUNDAI", "SKHYNIX", "SAMSUNG", "KIOXIA", "SOFTBANK"}
NOMS = {"NVIDIA": "NVDA", "TESLA": "TSLA", "APPLE": "AAPL", "MICROSOFT": "MSFT", "AMAZON": "AMZN", "ALPHABET": "GOOGL", "GOOGLE": "GOOGL", "GOOG": "GOOGL", "META PLATFORMS": "META", "MICROSTRATEGY": "MSTR", "STRATEGY": "MSTR",
        "COINBASE": "COIN", "PALANTIR": "PLTR", "BROADCOM": "AVGO", "MICRON": "MU", "SANDISK": "SNDK", "INTEL": "INTC", "ORACLE": "ORCL", "NETFLIX": "NFLX", "ROBINHOOD": "HOOD", "CIRCLE": "CRCL", "COREWEAVE": "CRWV",
        "ALIBABA": "BABA", "TAIWAN SEMICONDUCTOR": "TSM", "TSMC": "TSM", "ARM HOLDINGS": "ARM", "SUPER MICRO": "SMCI", "ROCKET LAB": "RKLB", "ELI LILLY": "LLY", "COSTCO": "COST", "RIVIAN": "RIVN", "GAMESTOP": "GME",
        "BITCOIN": "BTC", "ETHER": "ETH", "ETHEREUM": "ETH", "SOLANA": "SOL", "XRP": "XRP", "S&P 500": "SP500", "S&P500": "SP500", "QQQ": "XYZ100", "NASDAQ-100": "XYZ100", "NASDAQ 100": "XYZ100",
        "SPACEX": "SPCX", "ANTHROPIC": "ANT", "LUMENTUM": "LITE"}
PANIER = {"XYZ100": "QQQ", "SP500": "SPY", "SOX": "SOXX", "TEC": "XLK"}   # fonds simple qui suit le même indice : ses dix premières lignes donnent les poids
PASTICK = {"DAILY", "LONG", "SHORT", "BULL", "BEAR", "ETF", "ETN", "SHARES", "TARGET", "INVERSE", "ULTRA", "ULTRAPRO", "ULTRASHORT", "TRUST", "FUND", "PROSHARES", "DIREXION", "TREX", "REX", "TRADR", "GRANITESHARES", "DEFIANCE",
           "LEVERAGE", "THEMES", "AXS", "CORGI", "KRANESHARES", "THE", "OF", "AND", "INC", "CORP", "X", "II", "SERIES", "CAPITAL", "STRATEGY", "ADR", "US", "ROUNDHILL", "PRICE", "SPOT", "BATTLESHARES", "TIDAL", "VOLATILITY"}


def lire(u, h=None, d=None, to=20):
    return urllib.request.urlopen(urllib.request.Request(u, headers=h or {"User-Agent": "Mozilla/5.0"}, data=d), timeout=to).read()


def jetons():
    """les actions et indices négociés sur le dex xyz d'Hyperliquid"""
    j = json.loads(lire("https://api.hyperliquid.xyz/info", {"Content-Type": "application/json"}, json.dumps({"type": "metaAndAssetCtxs", "dex": "xyz"}).encode()))
    return [u["name"].split(":", 1)[1] for u in j[0]["universe"] if not u.get("isDelisted")]


def levier(nom, connus=()):
    """(sous-jacent, levier) d'après le nom du fonds ; None si le nom n'est pas sûr. connus : les tickers du dashboard, pour les noms écrits en minuscules"""
    n = re.sub(r"(?i)\bt-?rex\b", " ", re.sub(r"[®™,()]", " ", nom or "").replace("−", "-").replace("×", "x")); N = n.upper()
    m = re.search(r"(-?\d(?:\.\d+)?)\s*X\b", N) or re.search(r"\b(\d)00\s?%", N)
    neg = bool(re.search(r"\b(SHORT|INVERSE|BEAR|ULTRASHORT)\b", N))
    if m: L = abs(float(m.group(1)))
    elif "ULTRAPRO" in N: L = 3.0
    elif re.search(r"\bULTRA(SHORT)?\b", N): L = 2.0
    elif re.search(r"PROSHARES SHORT\b", N): L = 1.0
    else: return None
    if L not in (1.0, 1.25, 1.5, 1.75, 2.0, 3.0, 4.0): return None
    if L == 1.0 and not neg: return None
    if re.search(r"WEEKLY|MONTHLY|QUARTERLY|AUTOCALL|COVERED|INCOME|PREMIUM|BUFFER|CLOUD|SECTOR|INDUSTR|DIVIDEND|MIDCAP|MID CAP|SMALL|RUSSELL|EQUAL|TOP|BIG|PLUS|FANG|MAGNIFICENT|\bVIX\b|TREASUR|GOLD MIN|JUNIOR|TAIWAN|KOREA|CHINA(?! INTERNET$)|JAPAN|EUROPE|BRAZIL|INDIA|EMERGING|MSCI|FTSE|\bCSI\b|INTERNET|BIOTECH|BANK|DOW|OIL|ENERGY|ROBOT|DEFENSE|TRAVEL|AIRLINE|CANNABIS|CLEAN|HOME", N): return None
    b = re.search(r"DIREXION DAILY (TECHNOLOGY|SEMICONDUCTOR) (?:BULL|BEAR)|PROSHARES ULTRA(?:PRO|SHORT)? (TECHNOLOGY|SEMICONDUCTOR)S?\b|(?:LONG|SHORT|INVERSE) (SEMICONDUCTOR)S?\b", N)
    if b: return ("TEC" if "TECHNOLOGY" in b.group(0) else "SOX"), (-L if neg else L)
    q = re.search(r"(?i)\b(?:long|short|inverse)\s+(\S+)\s+(?:daily|target|etf|weekly)\b", n) or re.search(r"(?i)\bdirexion daily\s+(\S+)\s+(?:bull|bear)\b", n) or re.search(r"(?i)\bproshares ultra(?:pro|short)?\s+(?:short\s+)?(\S+)\s*$", n)
    if q and q.group(1).upper() in connus and q.group(1).upper() not in NOMS: return q.group(1).upper(), (-L if neg else L)
    for k in sorted(NOMS, key=len, reverse=True):
        if re.search(r"(?<![A-Z0-9])" + re.escape(k) + r"(?![A-Z0-9])", N): return NOMS[k], (-L if neg else L)
    c = [w for w in re.findall(r"(?<![A-Za-z0-9.])[A-Z][A-Z0-9]{0,4}(?![A-Za-z0-9.])", n) if w not in PASTICK and not re.fullmatch(r"\d?X\d?", w)]
    return (c[0], (-L if neg else L)) if len(c) == 1 else None


def etf(connus=()):
    Q = yf.ETFQuery; F = {}
    for cat in ("Trading--Leveraged Equity", "Trading--Inverse Equity"):
        off = 0
        while off < 2000:
            try: r = yf.screen(Q("eq", ["categoryname", cat]), size=250, offset=off, sortField="fundnetassets", sortAsc=False)
            except Exception as e: print("écran", cat, type(e).__name__, str(e)[:120]); break
            q = r.get("quotes") or []; off += 250
            for x in q:
                s = x.get("symbol") or ""; a = x.get("netAssets")
                if "." in s or not a or x.get("currency") not in (None, "USD"): continue
                v = levier(x.get("longName") or x.get("shortName"), connus)
                if v: F[s] = (v[0], v[1], float(a), x.get("longName") or x.get("shortName"))
            if len(q) < 250: break
    return F


def poids():
    """part de chaque action dans les indices suivis par les gros fonds à levier (dix premières lignes du fonds simple)"""
    P = {}
    for i, f in PANIER.items():
        try:
            h = yf.Ticker(f).funds_data.top_holdings; c = [k for k in h.columns if "ercent" in k][0]
            P[i] = {{"GOOG": "GOOGL"}.get(str(k), str(k)): 0. for k in h.index}
            for k, v in zip(h.index, h[c]):
                if v == v and 0 < float(v) < 1: P[i][{"GOOG": "GOOGL"}.get(str(k), str(k))] += float(v)
            P[i] = {k: round(v, 4) for k, v in P[i].items() if v > 0}
        except Exception as e: print("poids", i, type(e).__name__, str(e)[:120])
    return P


def gam(S, K, T, v):
    if not (S > 0 and K > 0 and T > 0 and v > 0): return 0.0
    d = (math.log(S / K) + .5 * v * v * T) / (v * math.sqrt(T)); return math.exp(-d * d / 2) / (math.sqrt(2 * math.pi) * S * v * math.sqrt(T))


def murs(tk):
    """gamma des options par prix d'exercice : ce que des teneurs de marché doivent acheter ou vendre pour 1 % de mouvement"""
    T = yf.Ticker(tk); E = T.options; K = {}; S = None; par = {}; nb = 0
    if not E: return None
    L = [e for e in E if 0 <= (dt.date.fromisoformat(e) - NOW.date()).days <= 45][:9]
    for e in L:
        c = T.option_chain(e); u = c.underlying or {}; S = S or u.get("regularMarketPrice")
        if not S: continue
        fin = dt.datetime.fromisoformat(e + "T20:15:00+00:00"); t = max((fin - NOW).total_seconds(), 3600.) / (365.25 * 86400)
        for tab, i in ((c.calls, 0), (c.puts, 1)):
            for k, oi, iv in zip(tab.strike, tab.openInterest, tab.impliedVolatility):
                if not (oi == oi and oi and oi > 0) or not (iv == iv) or iv < .03 or iv > 5 or abs(k / S - 1) > .25: continue
                g = gam(S, k, t, iv) * oi * 100 * S * S * .01; k = round(float(k), 4)
                K.setdefault(k, [0., 0.])[i] += g; par.setdefault((k, i), {}).setdefault(e, 0.); par[(k, i)][e] += g; nb += 1
    if not S or nb < 40: return None
    h = [(v[0], k) for k, v in K.items() if k >= S * 1.0005]; b = [(v[1], k) for k, v in K.items() if k <= S * .9995]
    if not h or not b: return None
    gh, kh = max(h); gb, kb = max(b); ech = lambda k, i: max(par[(k, i)].items(), key=lambda z: z[1])[0]
    tot = [sum(v[0] for v in K.values()), sum(v[1] for v in K.values())]
    # prix où l'effet des options s'inverse : au-dessus il freine les mouvements, en dessous il les amplifie
    P = sorted(K.items(), key=lambda z: -(z[1][0] + z[1][1]))[:28]; r3 = lambda x: float(f"{x:.3g}")
    return {"s": round(float(S), 4), "h": [kh, r3(gh), ech(kh, 0)], "b": [kb, r3(gb), ech(kb, 1)], "t": [r3(tot[0]), r3(tot[1])], "n": nb, "k": sorted([[k, r3(v[0]), r3(v[1])] for k, v in P])}


def coulisses(z, old, J):
    """curiosité du public et paris suspects ; un échec garde les données d'avant"""
    try: import voir_news as N
    except Exception as e: print("coulisses", e); z.update({k: old[k] for k in ("cu", "pa") if k in old}); return
    for k, fn in (("cu", lambda: N.curieux(J, old, NOW)), ("pa", lambda: N.paris(old, NOW))):
        try: z[k] = fn()
        except Exception as e: print(k, type(e).__name__, str(e)[:200]); z[k] = old.get(k) or {}


def complet_du(old):
    """passage complet dû ? à 12 h 40, 15 h 50 et 21 h 20 UTC, du lundi au vendredi. GitHub ne lance pas les tâches à l'heure : le programme est relancé chaque heure et décide seul"""
    try: d = dt.datetime.fromisoformat(old["at"])
    except Exception: return True
    if NOW.weekday() > 4: return False
    for h, m in ((21, 20), (15, 50), (12, 40)):
        s = NOW.replace(hour=h, minute=m, second=0, microsecond=0)
        if NOW >= s: return d < s
    return False


def main():
    os.makedirs(OUT, exist_ok=True); f = os.path.join(OUT, "voir.json"); old = {}
    try: old = json.load(open(f))
    except Exception: pass
    if "leger" in sys.argv or "auto" in sys.argv and not complet_du(old):      # chaque heure : seulement les coulisses, le reste du fichier est repris tel quel
        z = dict(old, at=old.get("at") or NOW.isoformat(timespec="seconds")); z.setdefault("ob", {}); z.setdefault("mu", {}); coulisses(z, old, set(jetons())); z["at2"] = NOW.isoformat(timespec="seconds")
        json.dump(z, open(f, "w"), ensure_ascii=False, separators=(",", ":")); print("écrit", os.path.getsize(f), "octets"); return
    J = jetons(); act = [s for s in J if s not in HORS]; z = {"at": NOW.isoformat(timespec="seconds"), "ob": old.get("ob") or {}, "mu": {}, "h": old.get("h") or {}}
    # --- fonds à levier : somme de encours × levier × (levier − 1), par action ; une fois par passage, les encours changent une fois par jour
    try:
        F = etf(set(J)); G = {}
        for s, (u, l, a, n) in F.items():
            g = G.setdefault(u, {"m": 0., "n": 0, "f": []}); g["m"] += a * l * (l - 1); g["n"] += 1; g["f"].append([s, l, a])
        for g in G.values(): g["f"] = [[s, l, float(f"{a:.3g}")] for s, l, a in sorted(g["f"], key=lambda q: -q[2] * q[1] * (q[1] - 1))[:4]]; g["m"] = float(f"{g['m']:.4g}")
        ici = {k: v for k, v in G.items() if k in J or k in ("BTC", "ETH", "SOL", "XRP")}; W = poids(); ix = {i: {"m": G[i]["m"], "w": W[i]} for i in PANIER if i in G and W.get(i)}
        for q in ix.values():            # une action sans fonds à elle peut quand même être dans un indice : sa clôture est utile
            for k in q["w"]:
                if k in J: ici.setdefault(k, {"m": 0., "n": 0, "f": []})
        if len(F) > 100 and ici: z["ob"] = {"at": z["at"], "n": len(F), "t": ici, "ix": ix or ((old.get("ob") or {}).get("ix") or {})}
        print("fonds à levier reconnus", len(F), "· sous-jacents", len(G), "· dans le dashboard", len(ici))
    except Exception as e: print("fonds", type(e).__name__, str(e)[:200])
    # --- clôtures officielles et volumes, pour la variation du jour et pour juger la taille
    try:
        y = {s: INDICES.get(s, {"BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD", "XRP": "XRP-USD"}.get(s, s)) for s in z["ob"].get("t", {})}
        d = yf.download(sorted(set(y.values())), period="1mo", interval="1d", auto_adjust=False, group_by="ticker", progress=False, threads=True)
        for s, k in y.items():
            try: c = d[k].dropna(subset=["Close"])
            except Exception: continue
            if not len(c): continue
            q = z["ob"]["t"][s]; q["c"] = [[i.strftime("%Y-%m-%d"), round(float(x), 4)] for i, x in zip(c.index[-4:], c["Close"][-4:])]
            if s not in INDICES: q["v"] = float(f"{float((c['Close'] * c['Volume'])[-21:-1].mean() if len(c) > 5 else 0):.3g}")
    except Exception as e: print("clôtures", type(e).__name__, str(e)[:200])
    # --- murs des options
    t0 = time.time(); ko = []
    for s in act:
        if time.time() - t0 > 600: ko.append("temps"); break
        try: m = murs(INDICES.get(s, s))
        except Exception as e: ko.append(s + " " + type(e).__name__); m = None
        if m: z["mu"][s] = m
        elif s in (old.get("mu") or {}): z["mu"][s] = dict(old["mu"][s], vieux=1)
    print("murs", len(z["mu"]), "actions sur", len(act), "·", round(time.time() - t0), "s · sans options ou en échec :", len(ko), ko[:12])
    # --- mémoire courte : les murs du matin, pour compter ensuite combien de fois ils ont tenu
    j = NOW.date().isoformat()
    if NOW.weekday() < 5 and NOW.hour < 15 and j not in z["h"]: z["h"][j] = {s: [m["s"], m["h"][0], m["b"][0]] for s, m in z["mu"].items() if not m.get("vieux")}
    for k in sorted(z["h"])[:-45]: del z["h"][k]
    coulisses(z, old, set(J)); json.dump(z, open(f, "w"), ensure_ascii=False, separators=(",", ":")); print("écrit", os.path.getsize(f), "octets")


if __name__ == "__main__": main()
