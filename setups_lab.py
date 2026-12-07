"""Laboratoire des setups graphiques (hors production) : rejoue les 8 figures de patterns.py sur l'historique
journalier des vraies actions et matières (Yahoo, données de la recherche du 5 déc., branche research-data).
Trade fictif identique pour toutes les figures : entrée à la clôture de la cassure, stop à l'invalidation,
cible à 2 fois le risque, 40 séances au plus, frais aller-retour 0,16 % déduits. Comparaison à des entrées au
hasard sur la même action, même sens, même distance de stop. Écrit data/setups_lab.json (statistiques seulement).
Usage : python setups_lab.py yf_0.json.gz yf_1.json.gz ..."""
import gzip, json, random, sys, time, datetime as dt
import patterns as P

ASSETS = {"AAPL": "AAPL", "AMD": "AMD", "AMZN": "AMZN", "AVGO": "AVGO", "BABA": "BABA", "COIN": "COIN", "COST": "COST", "CRWV": "CRWV",
          "GOOGL": "GOOGL", "HOOD": "HOOD", "INTC": "INTC", "META": "META", "MSFT": "MSFT", "MSTR": "MSTR", "MU": "MU", "NBIS": "NBIS",
          "NFLX": "NFLX", "NVDA": "NVDA", "ORCL": "ORCL", "PLTR": "PLTR", "SNDK": "SNDK", "TSLA": "TSLA", "SKHX": "000660.KS",
          "GOLD": "GC=F", "SILVER": "SI=F"}
FAMS = {"crypto": {"BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD", "XRP": "hl:XRP", "DOGE": "hl:DOGE", "BNB": "hl:BNB", "AVAX": "hl:AVAX",
                  "LINK": "hl:LINK", "SUI": "hl:SUI", "HYPE": "hl:HYPE"},
        "petrole": {"CL": "CL=F", "BRENTOIL": "BZ=F"}, "matieres": {"COPPER": "HG=F", "NATGAS": "NG=F"}, "indices": {"SP500": "^GSPC", "XYZ100": "^NDX"}}
FAM = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in FAMS else None
if FAM:
    ASSETS = FAMS[FAM]
    sys.argv = sys.argv[:1] + sys.argv[2:]
MINN = 30
T0 = time.time()
data = {}
for f in sys.argv[1:]:
    d = json.load(gzip.open(f))
    for k, sym in ASSETS.items():
        if sym in d and k not in data:
            data[k] = [b for b in d[sym] if b[4] and b[2] and b[3]]
for f in sys.argv[1:]:  # bougies jour des perps Hyperliquid (cryptos sans long historique Yahoo)
    if "hl_1d" not in f:
        continue
    d = json.load(gzip.open(f))
    for k, sym in ASSETS.items():
        if sym.startswith("hl:") and sym[3:] in d and k not in data:
            data[k] = [[int(b[0] // 86400000)] + list(b[1:6]) for b in d[sym[3:]]]
print("actifs", len(data), sorted(data), flush=True)
rnd = random.Random(7)
sig = {k: [] for k in P.KINDS}
for name, bars in sorted(data.items()):
    S = P.Series(bars)
    last = {}
    for b in range(211, S.n):
        e = b - 1
        for k in P.KINDS:
            if b - last.get(k, -99) < 10:
                continue
            r = P.detect(k, S, e)
            if not r or not P.broke(r, S.c[b]):
                continue
            last[k] = b
            res = P.outcome(S, b, r)
            if res is None:
                continue
            v20 = sum(S.v[b - 20:b]) / 20 if b >= 20 else 0
            vr = S.v[b] / v20 if v20 > 0 else None
            risk_pct = (S.c[b] - r["inv"]) * r["dir"] / S.c[b]
            base = []
            for _ in range(5):
                j = rnd.randrange(211, S.n - 41)
                en = S.c[j]
                fake = {"dir": r["dir"], "inv": en * (1 - r["dir"] * risk_pct)}
                o = P.outcome(S, j, fake)
                if o is not None:
                    base.append(o)
            sig[k].append((S.t[b], name, res, vr, sum(base) / len(base) if base else None))
    print(name, S.n, {k: len(v) for k, v in sig.items()}, round(time.time() - T0), flush=True)


def stat(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    w = sum(1 for r in rows if r[2] > 0)
    avg = sum(r[2] for r in rows) / n
    bs = [r[4] for r in rows if r[4] is not None]
    return {"n": n, "w": w, "wr": round(w / n * 100, 1), "avg": round(avg, 3), "base": round(sum(bs) / len(bs), 3) if bs else None}


out = {"at": int(time.time() * 1000), "src": "Yahoo, cours journaliers ajustés des vraies actions et matières (recherche du 5 déc. 2026)",
       "rules": "Entrée à la clôture de la cassure, stop à l'invalidation de la figure, cible à 2 fois le risque, 40 séances au plus, frais aller-retour 0,16 % déduits. Hasard : 5 entrées au hasard par cas, même action, même sens, même distance de stop.",
       "valid": "Validée si au moins 30 cas, gain moyen net positif, meilleur que le hasard, et positif sur chaque moitié de la période.",
       "kinds": {}}
days = [r[0] for v in sig.values() for r in v]
if days:
    out["from"], out["to"] = dt.date.fromordinal(dt.date(1970, 1, 1).toordinal() + min(days)).isoformat(), dt.date.fromordinal(dt.date(1970, 1, 1).toordinal() + max(days)).isoformat()
for k, rows in sig.items():
    rows.sort()
    s = stat(rows)
    h = len(rows) // 2
    s["h1"], s["h2"] = stat(rows[:h]).get("avg"), stat(rows[h:]).get("avg")
    vrows = [r for r in rows if r[3] is not None and r[3] >= 1.3]
    s["vol"] = stat(vrows)
    hv = len(vrows) // 2
    s["vol"]["h1"], s["vol"]["h2"] = stat(vrows[:hv]).get("avg"), stat(vrows[hv:]).get("avg")
    ok = lambda z: bool(z.get("n", 0) >= MINN and z["avg"] > 0 and z.get("base") is not None and z["avg"] > z["base"] and (z.get("h1") or 0) > 0 and (z.get("h2") or 0) > 0)
    s["ok"], s["ok_vol"] = ok(s), ok(s["vol"])
    by = {}
    for r in rows:
        x = by.setdefault(r[1], [0, 0])
        x[0] += 1
        x[1] += 1 if r[2] > 0 else 0
    s["by"] = by
    s["name"] = P.KINDS[k][0]
    out["kinds"][k] = s
if FAM:  # famille mesurée à part, rangée dans le même fichier
    cur = json.load(open("data/setups_lab.json", encoding="utf-8"))
    out["assets"] = sorted(data)
    cur.setdefault("fam", {})[FAM] = out
    out = cur
json.dump(out, open("data/setups_lab.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
if FAM:
    out = out["fam"][FAM]
for k, s in out["kinds"].items():
    print(k, {x: s.get(x) for x in ("n", "wr", "avg", "base", "h1", "h2", "ok")}, "vol", {x: s["vol"].get(x) for x in ("n", "wr", "avg", "base", "h1", "h2")}, s["ok_vol"])
print("fini", round(time.time() - T0), "s")
