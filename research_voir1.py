"""sonde : ETF à levier (encours) et options par Yahoo, pour deux calques du dashboard. Formes et tailles seulement, hors production."""
import json, time, re, traceback
import yfinance as yf
print("yfinance", yf.__version__)
def tente(nom, f):
    t = time.time()
    try: r = f(); print("OK ", nom, round(time.time() - t, 1), "s ·", r)
    except Exception as e: print("KO ", nom, round(time.time() - t, 1), "s ·", type(e).__name__, str(e)[:300]); traceback.print_exc(limit=1)
print([x for x in dir(yf) if "uery" in x or "creen" in x])
def info():
    i = yf.Ticker("NVDL").info; return {k: (i.get(k) if k in ("longName", "category", "fundFamily", "quoteType") else (type(i.get(k)).__name__, i.get(k) and len(str(i.get(k))))) for k in ("longName", "category", "fundFamily", "quoteType", "totalAssets", "netAssets", "navPrice", "averageVolume", "sharesOutstanding")}
tente("info NVDL", info)
def ecran():
    Q = getattr(yf, "ETFQuery", None)
    if not Q: return "pas de ETFQuery"
    out = {}
    try: print("   champs valides", {k: (list(v)[:60] if hasattr(v, "__iter__") else v) for k, v in Q("eq", ["exchange", "NGM"]).valid_fields.items()})
    except Exception as e: print("   champs", e)
    try: print("   valeurs", str(Q("eq", ["exchange", "NGM"]).valid_values)[:1500])
    except Exception as e: print("   valeurs", e)
    for cat in ("Trading--Leveraged Equity", "Trading--Inverse Equity"):
        L = []; off = 0
        while off < 1500:
            r = yf.screen(Q("and", [Q("eq", ["categoryname", cat]), Q("eq", ["region", "us"])]) if False else Q("eq", ["categoryname", cat]), size=250, offset=off, sortField="fundnetassets", sortAsc=False); q = r.get("quotes", []); L += q; off += 250
            if len(q) < 250: break
        out[cat] = (len(L), sorted(L[0])[:60] if L else None, [(x.get("symbol"), x.get("longName") or x.get("shortName")) for x in L[:12]])
    return out
tente("écran des ETF à levier", ecran)
def predef():
    r = yf.screen("top_etfs_us") if hasattr(yf, "screen") else None; return r and (len(r.get("quotes", [])), sorted(r["quotes"][0])[:50])
tente("écran prédéfini", predef)
for s in ("NVDA", "TSLA", "^SPX", "^NDX", "SPY", "QQQ"):
    def opt(s=s):
        T = yf.Ticker(s); E = T.options; n = 0; oi = 0; t = time.time()
        for e in E[:6]:
            c = T.option_chain(e); n += len(c.calls) + len(c.puts); oi += int((c.calls.openInterest.fillna(0) > 0).sum() + (c.puts.openInterest.fillna(0) > 0).sum())
        return {"échéances": len(E), "6 premières": E[:6], "contrats": n, "avec intérêt ouvert": oi, "secondes": round(time.time() - t, 1), "sous-jacent": sorted((c.underlying or {}).keys())[:20]}
    tente("options " + s, opt)
def nas():
    import urllib.request
    r = urllib.request.urlopen(urllib.request.Request("https://api.nasdaq.com/api/screener/etf?tableonly=true&limit=25&offset=0&download=true", headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}), timeout=25).read(); j = json.loads(r); return len(r), str(j)[:300]
tente("liste Nasdaq", nas)
def sa():
    import urllib.request
    r = urllib.request.urlopen(urllib.request.Request("https://stockanalysis.com/etf/nvdl/", headers={"User-Agent": "Mozilla/5.0"}), timeout=25).read().decode(); return len(r), re.findall(r'"?Assets"?[^$]{0,80}\$[\d.]+[BM]', r)[:2]
tente("stockanalysis", sa)
