"""essai hors production de voir.py : formes, tailles et noms reconnus"""
import os, json
os.environ["VOIR_OUT"] = "research"
import voir
import yfinance as yf
F = voir.etf(); U = {}
for s, (u, l, a, n) in F.items(): U.setdefault(u, []).append((s, l, round(a / 1e6), n))
print("sous-jacents :", len(U)); 
for u in sorted(U, key=lambda q: -sum(x[2] * x[1] * (x[1] - 1) for x in U[q]))[:70]: print("  ", u, "·", " ; ".join(f"{s} {l:+g}x {a}M [{n}]" for s, l, a, n in U[u][:4])[:330])
R = []
for cat in ("Trading--Leveraged Equity", "Trading--Inverse Equity", "Trading--Miscellaneous", "Digital Assets"):
    try:
        for off in (0, 250, 500):
            q = (yf.screen(yf.ETFQuery("eq", ["categoryname", cat]), size=250, offset=off, sortField="fundnetassets", sortAsc=False).get("quotes") or [])
            for x in q:
                if "." not in x["symbol"] and x["symbol"] not in F and x.get("netAssets"): R.append((round(x["netAssets"] / 1e6), x["symbol"], x.get("longName")))
            if len(q) < 250: break
    except Exception as e: print(cat, e)
print("non reconnus :", len(R)); print("\n".join("   " + str(x) for x in sorted(R, reverse=True)[:70]))
voir.main()
z = json.load(open("research/voir.json")); print("jetons avec achats obligés :", sorted(z["ob"]["t"])); print("murs :", sorted(z["mu"])); print("exemple de forme :", {k: (type(v).__name__, len(v) if hasattr(v, "__len__") else "") for k, v in next(iter(z["mu"].values())).items()})
