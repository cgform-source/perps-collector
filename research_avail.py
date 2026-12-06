"""Lecture seule : quels marchés liés au post-quantique existent sur Hyperliquid (tous les dex HIP-3 + perps crypto + spot)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, trader
os.makedirs("research", exist_ok=True)
WANT = {"NET", "CRWD", "PANW", "ZS", "FTNT", "AKAM", "OKTA", "S", "IBM", "IONQ", "RGTI", "QBTS", "QUBT", "LAES", "ARQQ", "BTQ", "QTUM",
        "MSFT", "GOOGL", "AMZN", "AAPL", "ORCL", "META", "NVDA", "COIN", "MSTR", "HOOD", "QRL", "ALGO", "CEL", "APT", "BTC", "ETH", "SOL"}
out = {}
dexs = [d["name"] for d in (trader.post({"type": "perpDexs"}) or []) if d]
for dx in [""] + dexs:
    try:
        meta, ctx = trader.post({"type": "metaAndAssetCtxs", "dex": dx} if dx else {"type": "metaAndAssetCtxs"})
    except Exception as e:
        out["erreur " + dx] = str(e)[:80]; continue
    for u, c in zip(meta["universe"], ctx):
        s = u["name"].split(":")[-1]
        if s in WANT and not u.get("isDelisted"):
            out.setdefault(s, []).append({"marche": u["name"], "levier": u.get("maxLeverage"), "vol24_musd": round(float(c.get("dayNtlVlm") or 0) / 1e6, 1)})
sp = trader.post({"type": "spotMeta"})
toks = {t["index"]: t["name"] for t in sp["tokens"]}
for p in sp["universe"]:
    names = [toks.get(i, "") for i in p["tokens"]]
    if names[0] in WANT:
        out.setdefault(names[0], []).append({"marche": "spot " + "/".join(names)})
print(json.dumps(out, ensure_ascii=False, indent=1))
json.dump(out, open("research/avail.json", "w"), ensure_ascii=False)
