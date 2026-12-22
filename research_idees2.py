"""sonde : options et résultats d'entreprise par Yahoo (yfinance), pour deux idées de modules. Formes et tailles seulement."""
import yfinance as yf, time
for s in ["NVDA", "MU", "COIN"]:
    t0 = time.time(); T = yf.Ticker(s)
    try:
        E = T.options; print("options", s, len(E), "échéances · 1re", E[0] if E else None)
        c = T.option_chain(E[0]); print("   appels", len(c.calls), "ventes", len(c.puts), "· champs", list(c.calls.columns)); print("   intérêt ouvert > 0 :", int((c.calls.openInterest.fillna(0) > 0).sum()), int((c.puts.openInterest.fillna(0) > 0).sum()), "· volatilité > 0 :", int((c.calls.impliedVolatility > 0.01).sum()), round(time.time() - t0, 1), "s")
    except Exception as e: print("options", s, "échec", type(e).__name__, str(e)[:160])
    try:
        d = T.earnings_dates; print("   résultats :", None if d is None else (len(d), list(d.columns), str(d.index[0])[:16]))
    except Exception as e: print("   résultats", s, "échec", type(e).__name__, str(e)[:160])
