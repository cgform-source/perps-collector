"""Inventaire, 2e passe : Dukascopy (heures et jours par fichier, liste d'actions, débit en parallèle),
historique journalier Nasdaq, Yahoo par yfinance. Hors production, écrit research/probe2.json."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, lzma, struct, time, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}
OUT = {}


def get(url, headers=None, timeout=40):
    h = dict(UA)
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read()


def probe(name, fn):
    t0 = time.time()
    try:
        res = fn()
        res["ok"] = True
    except Exception as e:
        res = {"ok": False, "err": (type(e).__name__ + ": " + str(e))[:200]}
    res["s"] = round(time.time() - t0, 1)
    OUT[name] = res
    print(name, json.dumps(res, ensure_ascii=False, default=str)[:420], flush=True)


def bi5(b):
    raw = lzma.decompress(b) if b else b""
    return [struct.unpack(">5if", raw[i * 24:(i + 1) * 24]) for i in range(len(raw) // 24)]


DK = "https://datafeed.dukascopy.com/datafeed/%s/"


def dk_hour(inst, y, m0):
    def f():
        r = bi5(get(DK % inst + "%d/%02d/BID_candles_hour_1.bi5" % (y, m0)))
        nz = [x for x in r if x[5] > 0]
        return {"n": len(r), "nz": len(nz), "first": r[0] if r else None, "mid": nz[len(nz) // 2] if nz else None}
    return f


def dk_day(inst, y):
    def f():
        r = bi5(get(DK % inst + "%d/BID_candles_day_1.bi5" % y))
        nz = [x for x in r if x[5] > 0]
        return {"n": len(r), "nz": len(nz), "first": r[0] if r else None, "last": r[-1] if r else None}
    return f


# 1. Dukascopy : fichiers mois (heures) et année (jours)
probe("dk_hour_NVDA_2019-03", dk_hour("NVDAUSUSD", 2019, 2))
probe("dk_hour_USA500_2013-06", dk_hour("USA500IDXUSD", 2013, 5))
probe("dk_day_AAPL_2018", dk_day("AAPLUSUSD", 2018))
probe("dk_day_USA500_2012", dk_day("USA500IDXUSD", 2012))
# 2. Dukascopy : quelles actions et matières existent (un fichier mois récent chacun)
CAND = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "GOOG", "META", "FB", "TSLA", "AMD", "INTC", "MU", "NFLX", "ORCL", "AVGO", "PLTR", "COIN", "MSTR",
        "HOOD", "CRM", "ADBE", "QCOM", "CSCO", "IBM", "BABA", "UBER", "SNOW", "SHOP", "PYPL", "BA", "JPM", "WMT", "DIS", "NKE", "XOM", "CVX", "KO", "PEP",
        "MRNA", "PFE", "JNJ", "V", "MA", "GS", "BAC", "C", "WDC", "STX", "ARM", "SMCI", "DELL", "LLY", "UNH", "COST", "HD", "MCD", "SBUX", "T", "VZ",
        "TSM", "ASML", "SNAP", "PINS", "RIVN", "LCID", "NIO", "ZM", "ROKU", "SQ", "CRWD", "PANW", "NOW", "INTU", "AMAT", "LRCX", "KLAC", "MRVL", "TXN"]
OTHER = ["USA500IDXUSD", "USATECHIDXUSD", "USA30IDXUSD", "USSC2000IDXUSD", "XAUUSD", "XAGUSD", "LIGHTCMDUSD", "BRENTCMDUSD", "GASCMDUSD", "COPPERCMDUSD",
         "DEUIDXEUR", "JPNIDXJPY", "BTCUSD", "ETHUSD", "EURUSD", "USDJPY"]


def exists(inst):
    try:
        b = get(DK % inst + "2025/09/BID_candles_hour_1.bi5", timeout=40)
        r = bi5(b)
        return inst, len([x for x in r if x[5] > 0])
    except Exception as e:
        return inst, "x " + type(e).__name__


t0 = time.time()
with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(exists, [c + "USUSD" for c in CAND] + OTHER))
OUT["dk_list"] = {"res": dict(res), "s": round(time.time() - t0, 1)}
print("dk_list", json.dumps(OUT["dk_list"])[:3000], flush=True)


# 3. débit en parallèle : 40 fichiers minute
def minute(day):
    b = get(DK % "AAPLUSUSD" + "2021/%02d/%02d/BID_candles_min_1.bi5" % (day // 28, day % 28 + 1))
    return len(b)


t0 = time.time()
with ThreadPoolExecutor(10) as ex:
    sz = list(ex.map(lambda d: (lambda: minute(d))() if True else 0, range(40)))
OUT["dk_minute_40_files_10_threads"] = {"s": round(time.time() - t0, 1), "bytes": sum(sz)}
print("dk_minute_40", OUT["dk_minute_40_files_10_threads"], flush=True)

# 4. Nasdaq, cours journaliers sur 10 ans
probe("nasdaq_hist_nvda", lambda: (lambda j: {"n": len(((j.get("data") or {}).get("tradesTable") or {}).get("rows") or []),
                                                 "first": (((j.get("data") or {}).get("tradesTable") or {}).get("rows") or [None])[-1],
                                                 "last": (((j.get("data") or {}).get("tradesTable") or {}).get("rows") or [None])[0]})(
    json.loads(get("https://api.nasdaq.com/api/quote/NVDA/historical?assetclass=stocks&fromdate=2014-01-01&limit=9999&todate=2026-12-02",
                   {"Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}))))
probe("nasdaq_hist_spx_index", lambda: (lambda j: {"n": len(((j.get("data") or {}).get("tradesTable") or {}).get("rows") or []), "ex": str(j)[:300]})(
    json.loads(get("https://api.nasdaq.com/api/quote/SPX/historical?assetclass=index&fromdate=2014-01-01&limit=9999&todate=2026-12-02",
                   {"Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}))))


# 5. Yahoo par yfinance
def yf_try():
    import yfinance as yf
    h = yf.Ticker("NVDA").history(period="max", interval="1d", auto_adjust=True)
    h1 = yf.Ticker("NVDA").history(period="730d", interval="1h")
    return {"n": len(h), "first": str(h.index[0]) if len(h) else None, "n1h": len(h1), "first1h": str(h1.index[0]) if len(h1) else None}


probe("yfinance_nvda", yf_try)
json.dump(OUT, open("research/probe2.json", "w"), ensure_ascii=False, indent=1, default=str)
print("fini")
