"""Diagnostic (lecture seule) : pourquoi certains marchés de la liste n'ont pas de projection."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, trader
os.makedirs("research", exist_ok=True)
out = {}
mx, cx = trader.post({"type": "metaAndAssetCtxs", "dex": "xyz"})
names = {u["name"]: c for u, c in zip(mx["universe"], cx)}
for s in ("ANT", "UBER", "SHOP", "SNOW", "SNDK"):
    c = "xyz:" + s
    r = {"listé": c in names, "delisté": bool(next((u.get("isDelisted") for u in mx["universe"] if u["name"] == c), False))}
    for iv, d in (("1h", 21), ("1d", 230), ("1d", 60)):
        try:
            k = trader.candles(c, iv, d)
            r[iv + "_" + str(d)] = len(k)
            if k: r["premier_" + iv] = time.strftime("%Y-%m-%d", time.gmtime(k[0]["t"] / 1000))
        except Exception as e:
            r[iv + "_" + str(d)] = "erreur " + str(e)[:80]
        time.sleep(1)
    out[s] = r
print(json.dumps(out, ensure_ascii=False, indent=1))
json.dump(out, open("research/diag_proj.json", "w"), ensure_ascii=False)
