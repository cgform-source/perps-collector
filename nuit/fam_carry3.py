"""Lot 5 ter : robustesse du portage couvert dans le temps.
(a) Binance, 2020-2026 : short perp + achat spot en permanence, cycles de 28 jours, coût d'un cycle complet compté à chaque cycle (prudent).
    Résultat par année : la règle tient-elle toutes les années ou seulement en marché haussier ?
(b) Hyperliquid : même règle sur les grandes cryptos, par trimestre, avec les coûts Hyperliquid.
Rendement sur capital : les deux jambes immobilisent le capital ; à levier 2 sur le short, 2/3 du capital va au spot -> rendement capital = 2/3 du rendement par cycle."""
import json, gzip, glob, numpy as np, datetime as dt
from collections import defaultdict
import lab

CYCLE_COST = 2 * (0.0007 + 0.0002) + 2 * lab.FEE_MKT
BF = {}
for f in glob.glob("/home/claude/rs/data/bn_*.json.gz"):
    BF.update(json.load(gzip.open(f, "rt"))["f"])
out = {"binance": {}, "hyperliquid": {}}
yr = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).year
for sym, rows in sorted(BF.items()):
    a = np.array(rows, dtype=float)
    t0 = a[0, 0]
    cyc = defaultdict(float)
    for t, r in a:
        cyc[int((t - t0) // (28 * 86400000))] += r
    by = defaultdict(list)
    for c, f in cyc.items():
        if c == max(cyc):
            continue
        by[yr(t0 + c * 28 * 86400000)].append(f - CYCLE_COST)
    out["binance"][sym] = {y: [round(float(np.mean(v)) * 100, 3), len(v), round(float(np.mean(np.array(v) > 0)), 2)] for y, v in sorted(by.items())}
    print(sym, " ".join("%d:%+.2f%%(%d,%d%%)" % (y, m, n, g * 100) for y, (m, n, g) in out["binance"][sym].items()), flush=True)
exec(open("fam_hl.py").read().split("# H0")[0].replace("print(len(mk)", "pass  # print(len(mk)"))
for m in ("BTC", "ETH", "SOL", "HYPE"):
    if m not in FD:
        continue
    ds = sorted(FD[m])
    q = defaultdict(list)
    for i in range(0, len(ds) - 28, 28):
        f = sum(FD[m].get(ds[i] + j, 0) for j in range(28))
        t = dt.datetime.fromtimestamp(ds[i] * 86400, dt.timezone.utc)
        q["%d-T%d" % (t.year, (t.month - 1) // 3 + 1)].append(f - CYCLE_COST)
    out["hyperliquid"][m] = {k: round(float(np.mean(v)) * 100, 3) for k, v in sorted(q.items())}
    print("HL", m, " ".join("%s:%+.2f" % kv for kv in out["hyperliquid"][m].items()), flush=True)
json.dump(out, open("/home/claude/rs/res_fam_carry3.json", "w"))
