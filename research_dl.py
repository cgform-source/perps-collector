"""Recherche hors production : téléchargement des données de la mission de nuit. Mode en argument :
  yf    cours journaliers (ajustés divisions et dividendes) de vraies actions, ETF, indices et matières (Yahoo, yfinance)
  yfh   bougies 1 h sur 730 jours des sous-jacents des perps HIP-3 (Yahoo)
  earn  calendrier des résultats Nasdaq (date, heure, BPA, prévision, surprise) depuis 2015
  hl    Hyperliquid : liste des marchés, bougies journalières depuis l'ouverture, funding complet
  bn    Binance (archives publiques) : bougies 1 h BTC, ETH, SOL depuis 2018 et funding des futures
Parts en parallèle : RSHARD / RNSHARDS. Écrit research/<mode>_<part>.json.gz."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import gzip, io, json, os, sys, time, zipfile, urllib.request, datetime as dt

MODE = sys.argv[1]
SH, NSH = int(os.environ.get("RSHARD") or 0), int(os.environ.get("RNSHARDS") or 1)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9", "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}
T0 = time.time()
os.makedirs("research", exist_ok=True)


def get(url, data=None, headers=None, timeout=40, tries=4):
    h = dict(UA)
    h.update(headers or {})
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout) as r:
                return r.read()
        except Exception as e:
            if k == tries - 1:
                raise
            time.sleep(3 * (k + 1))


def save(obj):
    p = "research/%s_%d.json.gz" % (MODE, SH)
    with gzip.open(p, "wt") as f:
        json.dump(obj, f, separators=(",", ":"))
    print("écrit", p, os.path.getsize(p), "octets", round(time.time() - T0), "s", flush=True)


def hl(body):
    return json.loads(get("https://api.hyperliquid.xyz/info", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}))


# correspondance perp HIP-3 -> sous-jacent Yahoo (le reste : même nom)
MAP = {"SP500": "^GSPC", "XYZ100": "^NDX", "GOLD": "GC=F", "SILVER": "SI=F", "CL": "CL=F", "BRENTOIL": "BZ=F", "NATGAS": "NG=F", "COPPER": "HG=F",
       "SKHX": "000660.KS", "SKHY": "000660.KS", "SMSN": "005930.KS", "KIOXIA": "285A.T", "HYUNDAI": "005380.KS", "KR200": "^KS200", "JP225": "^N225",
       "PLATINUM": "PL=F", "PALLADIUM": "PA=F", "EUR": "EURUSD=X", "JPY": "JPY=X", "DXY": "DX-Y.NYB", "URANIUM": "URA", "BABA": "BABA", "TSM": "TSM"}


def universe():
    """Grandes capitalisations américaines (screener Nasdaq) + sous-jacents des perps HIP-3 + ETF et indices."""
    U = set()
    try:
        j = json.loads(get("https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=10000&download=true"))
        rows = (j.get("data") or {}).get("rows") or []
        def mc(r):
            try:
                return float(r.get("marketCap") or 0)
            except Exception:
                return 0
        rows = sorted(rows, key=mc, reverse=True)
        for r in rows[:700]:
            s = (r.get("symbol") or "").strip().replace("/", "-")
            if s and s.isascii():
                U.add(s)
        print("screener", len(rows), "garde", len(U), flush=True)
    except Exception as e:
        print("screener indisponible", e, flush=True)
    try:
        m = hl({"type": "meta", "dex": "xyz"})
        for a in m.get("universe") or []:
            n = a["name"].split(":")[-1]
            U.add(MAP.get(n, n))
    except Exception as e:
        print("meta HL indisponible", e, flush=True)
    U |= {"SPY", "QQQ", "IWM", "DIA", "GLD", "SLV", "USO", "UNG", "TLT", "SMH", "SOXX", "XLK", "XLF", "XLE", "XLV", "EWY", "EWJ", "FXI", "ARKK", "SOXL",
          "^GSPC", "^NDX", "^VIX", "^RUT", "GC=F", "SI=F", "CL=F", "BZ=F", "NG=F", "HG=F", "BTC-USD", "ETH-USD", "SOL-USD", "MSTR", "COIN", "HOOD", "IBIT"}
    return sorted(U)


if MODE == "yf":
    import yfinance as yf
    U = universe()[SH::NSH]
    out = {}
    for i in range(0, len(U), 40):
        grp = U[i:i + 40]
        try:
            df = yf.download(grp, period="max", interval="1d", auto_adjust=True, group_by="ticker", threads=True, progress=False)
        except Exception as e:
            print("échec groupe", e, flush=True)
            continue
        for s in grp:
            try:
                d = df[s].dropna(subset=["Close"])
                if len(d) < 250:
                    continue
                d = d[d.index >= "2005-01-01"]
                out[s] = [[int(x.timestamp() // 86400), round(float(r.Open), 6), round(float(r.High), 6), round(float(r.Low), 6), round(float(r.Close), 6), int(r.Volume or 0)]
                          for x, r in d.iterrows()]
            except Exception:
                pass
        print(i, len(out), round(time.time() - T0), flush=True)
        time.sleep(2)
    save(out)

elif MODE == "yfh":
    import yfinance as yf
    m = hl({"type": "meta", "dex": "xyz"})
    U = sorted({MAP.get(a["name"].split(":")[-1], a["name"].split(":")[-1]) for a in m.get("universe") or []} | {"SPY", "QQQ", "^VIX", "SMH", "IWM"})[SH::NSH]
    out = {}
    for s in U:
        try:
            d = yf.Ticker(s).history(period="730d", interval="1h", auto_adjust=True)
            if len(d) > 100:
                out[s] = [[int(x.timestamp()), round(float(r.Open), 6), round(float(r.High), 6), round(float(r.Low), 6), round(float(r.Close), 6), int(r.Volume or 0)] for x, r in d.iterrows()]
        except Exception as e:
            print("échec", s, type(e).__name__, flush=True)
        time.sleep(0.6)
    print("1 h :", len(out), "sur", len(U), flush=True)
    save(out)

elif MODE == "earn":
    d0, d1 = dt.date(2015, 1, 1), dt.date.today()
    days = [d0 + dt.timedelta(k) for k in range((d1 - d0).days + 1)]
    days = [d for d in days if d.weekday() < 5][SH::NSH]
    out = {}
    for d in days:
        try:
            j = json.loads(get("https://api.nasdaq.com/api/calendar/earnings?date=" + d.isoformat()))
            rows = ((j.get("data") or {}).get("rows")) or []
            out[d.isoformat()] = [[r.get("symbol"), r.get("time"), r.get("eps"), r.get("epsForecast"), r.get("surprise"), r.get("marketCap"), r.get("fiscalQuarterEnding")] for r in rows]
        except Exception as e:
            out[d.isoformat()] = None
        time.sleep(0.25)
    print("jours", len(out), "vides", sum(1 for v in out.values() if v is None), flush=True)
    save(out)

elif MODE == "hl":
    out = {"meta": {}, "d": {}, "f": {}, "h": {}}
    names = []
    for dex in ("", "xyz"):
        try:
            mc = hl({"type": "metaAndAssetCtxs", "dex": dex} if dex else {"type": "metaAndAssetCtxs"})
            for a, c in zip(mc[0]["universe"], mc[1]):
                if a.get("isDelisted"):
                    continue
                vol = float(c.get("dayNtlVlm") or 0)
                if dex == "xyz" or vol > 5e6:
                    names.append(a["name"])
                    out["meta"][a["name"]] = {"vol": vol, "oi": float(c.get("openInterest") or 0), "maxLev": a.get("maxLeverage")}
        except Exception as e:
            print("meta", dex, e, flush=True)
    names = sorted(names)[SH::NSH]
    now = int(time.time() * 1000)
    for n in names:
        try:
            d = hl({"type": "candleSnapshot", "req": {"coin": n, "interval": "1d", "startTime": 1577836800000, "endTime": now}})
            out["d"][n] = [[int(x["t"]), float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"]), float(x["v"])] for x in d]
            h = hl({"type": "candleSnapshot", "req": {"coin": n, "interval": "1h", "startTime": now - 5000 * 3600000, "endTime": now}})
            out["h"][n] = [[int(x["t"]), float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"]), float(x["v"])] for x in h]
            f, t = [], (out["d"][n][0][0] if out["d"][n] else 1672531200000)
            for _ in range(80):
                r = hl({"type": "fundingHistory", "coin": n, "startTime": t})
                if not r:
                    break
                f += [[int(x["time"]), float(x["fundingRate"]), float(x.get("premium") or 0)] for x in r]
                if len(r) < 500:
                    break
                t = int(r[-1]["time"]) + 1
                time.sleep(0.25)
            out["f"][n] = f
            print(n, len(out["d"][n]), len(out["h"][n]), len(f), flush=True)
        except Exception as e:
            print("échec", n, type(e).__name__, flush=True)
        time.sleep(0.4)
    save(out)

elif MODE == "bn":
    out = {"k": {}, "f": {}}
    syms = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT"][SH::NSH]
    today = dt.date.today()
    for s in syms:
        rows, fr = [], []
        y, m = 2018, 1
        while (y, m) < (today.year, today.month):
            try:
                b = get("https://data.binance.vision/data/spot/monthly/klines/%s/1h/%s-1h-%d-%02d.zip" % (s, s, y, m), timeout=60, tries=2)
                z = zipfile.ZipFile(io.BytesIO(b))
                for L in z.read(z.namelist()[0]).decode().splitlines():
                    p = L.split(",")
                    if p[0].isdigit():
                        t = int(p[0])
                        t = t // 1000 if t > 1e14 else t
                        rows.append([t, float(p[1]), float(p[2]), float(p[3]), float(p[4]), float(p[5])])
            except Exception:
                pass
            try:
                b = get("https://data.binance.vision/data/futures/um/monthly/fundingRate/%s/%s-fundingRate-%d-%02d.zip" % (s, s, y, m), timeout=60, tries=2)
                z = zipfile.ZipFile(io.BytesIO(b))
                for L in z.read(z.namelist()[0]).decode().splitlines()[1:]:
                    p = L.split(",")
                    fr.append([int(p[0]), float(p[2])])
            except Exception:
                pass
            m += 1
            if m > 12:
                y, m = y + 1, 1
        out["k"][s], out["f"][s] = rows, fr
        print(s, len(rows), len(fr), flush=True)
    save(out)
print("fini", round(time.time() - T0), "s")
