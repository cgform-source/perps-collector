"""Recherche hors production : inventaire des sources de données gratuites, vues depuis GitHub Actions.
Pour chaque source : joignable ou non, nombre de lignes, première et dernière date. Écrit research/probe.json."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import gzip, io, json, lzma, struct, time, urllib.request, zipfile, datetime as dt

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}
OUT = {}


def get(url, data=None, headers=None, timeout=30):
    h = dict(UA)
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            b = gzip.decompress(b)
        return r.status, b


def probe(name, fn):
    t0 = time.time()
    try:
        res = fn()
        res["ok"] = True
    except Exception as e:
        res = {"ok": False, "err": (type(e).__name__ + ": " + str(e))[:200]}
    res["s"] = round(time.time() - t0, 1)
    OUT[name] = res
    print(name, json.dumps(res, ensure_ascii=False)[:400], flush=True)
    time.sleep(1)


def d(ts):
    return dt.datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def stooq(sym, i="d"):
    def f():
        _, b = get("https://stooq.com/q/d/l/?s=%s&i=%s" % (sym, i))
        L = b.decode().strip().splitlines()
        r = {"n": len(L) - 1, "head": L[0][:80], "first": L[1][:60] if len(L) > 1 else None, "last": L[-1][:60]}
        if sym == "nvda.us":
            r["2024-06-07"] = [x for x in L if x.startswith("2024-06-07")][:1]
            r["2024-06-10"] = [x for x in L if x.startswith("2024-06-10")][:1]
        return r
    return f


def yahoo(sym, interval, rng=None):
    def f():
        q = ("range=%s" % rng) if rng else "period1=0&period2=%d" % int(time.time())
        _, b = get("https://query1.finance.yahoo.com/v8/finance/chart/%s?%s&interval=%s&events=div,splits&includeAdjustedClose=true" % (sym, q, interval))
        j = json.loads(b)["chart"]["result"][0]
        t = j.get("timestamp") or []
        ind = j["indicators"]
        r = {"n": len(t), "first": d(t[0]) if t else None, "last": d(t[-1]) if t else None, "adj": "adjclose" in ind,
             "splits": len(((j.get("events") or {}).get("splits")) or {}), "divs": len(((j.get("events") or {}).get("dividends")) or {})}
        return r
    return f


def nasdaq(date):
    def f():
        _, b = get("https://api.nasdaq.com/api/calendar/earnings?date=" + date, headers={"Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"})
        j = json.loads(b)
        rows = ((j.get("data") or {}).get("rows")) or []
        return {"n": len(rows), "keys": list(rows[0].keys()) if rows else None, "ex": rows[0] if rows else None}
    return f


def binance_zip(url):
    def f():
        _, b = get(url, timeout=60)
        z = zipfile.ZipFile(io.BytesIO(b))
        L = z.read(z.namelist()[0]).decode().strip().splitlines()
        return {"n": len(L), "first": L[0][:80]}
    return f


def duka(inst, y, m0, dd):
    def f():
        _, b = get("https://datafeed.dukascopy.com/datafeed/%s/%d/%02d/%02d/BID_candles_min_1.bi5" % (inst, y, m0, dd), timeout=40)
        raw = lzma.decompress(b)
        n = len(raw) // 24
        recs = [struct.unpack(">5if", raw[i * 24:(i + 1) * 24]) for i in range(n)]
        nz = [r for r in recs if r[5] > 0] or recs
        return {"n": n, "bytes": len(b), "first": recs[0] if recs else None, "mid": nz[len(nz) // 2] if nz else None}
    return f


def hl(body):
    def f():
        _, b = get("https://api.hyperliquid.xyz/info", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        j = json.loads(b)
        if isinstance(j, list) and j:
            k = "time" if "time" in j[0] else "t"
            return {"n": len(j), "first": d(int(j[0][k]) / 1000), "last": d(int(j[-1][k]) / 1000)}
        return {"n": 0}
    return f


def raw(url, headers=None):
    def f():
        st, b = get(url, headers=headers)
        return {"status": st, "bytes": len(b), "head": b[:160].decode("utf-8", "replace")}
    return f


# --- vraies actions, journalier
for s in ("nvda.us", "aapl.us", "mu.us", "sndk.us", "^spx", "^ndx", "gc.f", "cl.f", "hg.f", "btcusd"):
    probe("stooq_d_" + s, stooq(s))
probe("stooq_5min_aapl", stooq("aapl.us", "5"))
probe("stooq_h_aapl", stooq("aapl.us", "h"))
for s, iv, rg in (("NVDA", "1d", None), ("^GSPC", "1d", None), ("000660.KS", "1d", None), ("NVDA", "1h", "730d"), ("NVDA", "5m", "60d"), ("NVDA", "1m", "7d"), ("SPY", "1h", "730d")):
    probe("yahoo_%s_%s" % (s, iv), yahoo(s, iv, rg))
# --- résultats et calendrier
probe("nasdaq_earn_2016-05-03", nasdaq("2016-05-03"))
probe("nasdaq_earn_2025-11-19", nasdaq("2025-11-19"))
probe("sec_edgar_nvda", raw("https://data.sec.gov/submissions/CIK0001045810.json", {"User-Agent": "perps-collector research"}))
probe("fred_dgs10", raw("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"))
probe("fed_fomc_calendar", raw("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"))
probe("cboe_vix", raw("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"))
# --- intraday sur des années : Dukascopy (CFD actions et indices)
for inst, y, m0, dd in (("AAPLUSUSD", 2018, 4, 2), ("NVDAUSUSD", 2023, 4, 2), ("USA500IDXUSD", 2016, 4, 3), ("USATECHIDXUSD", 2019, 2, 5), ("MUUSUSD", 2022, 5, 1)):
    probe("dukascopy_%s_%d" % (inst, y), duka(inst, y, m0, dd))
# --- crypto sur des années
probe("binance_vision_btc_1h_2019-01", binance_zip("https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2019-01.zip"))
probe("binance_vision_btc_fut_funding_2023-01", binance_zip("https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2023-01.zip"))
probe("binance_api_fapi", raw("https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=3"))
probe("bybit_api", raw("https://api.bybit.com/v5/market/kline?category=linear&symbol=BTCUSDT&interval=D&limit=3"))
probe("okx_api", raw("https://www.okx.com/api/v5/market/history-candles?instId=BTC-USDT&bar=1D&limit=3"))
probe("coinbase_api", raw("https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400"))
probe("kraken_api", raw("https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440"))
# --- Hyperliquid
probe("hl_funding_btc_2023", hl({"type": "fundingHistory", "coin": "BTC", "startTime": 1672531200000}))
probe("hl_funding_xyz_nvda", hl({"type": "fundingHistory", "coin": "xyz:NVDA", "startTime": 1735689600000}))
probe("hl_candles_btc_1d", hl({"type": "candleSnapshot", "req": {"coin": "BTC", "interval": "1d", "startTime": 1577836800000, "endTime": int(time.time() * 1000)}}))
probe("hl_candles_xyz_nvda_1d", hl({"type": "candleSnapshot", "req": {"coin": "xyz:NVDA", "interval": "1d", "startTime": 1577836800000, "endTime": int(time.time() * 1000)}}))
probe("hl_candles_btc_1m", hl({"type": "candleSnapshot", "req": {"coin": "BTC", "interval": "1m", "startTime": 1577836800000, "endTime": int(time.time() * 1000)}}))
# --- sources qui demandent une clé (compte gratuit) : on regarde seulement la réponse sans clé
probe("tiingo_sans_cle", raw("https://api.tiingo.com/tiingo/daily/aapl/prices"))
probe("polygon_sans_cle", raw("https://api.polygon.io/v2/aggs/ticker/AAPL/range/1/day/2023-01-09/2023-01-09"))
probe("alpaca_sans_cle", raw("https://data.alpaca.markets/v2/stocks/AAPL/bars?timeframe=1Day"))
probe("twelvedata_sans_cle", raw("https://api.twelvedata.com/time_series?symbol=AAPL&interval=1day"))
json.dump(OUT, open("research/probe.json", "w"), ensure_ascii=False, indent=1, default=str)
print("fini", sum(1 for v in OUT.values() if v.get("ok")), "sur", len(OUT))
