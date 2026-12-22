# Lit les logos publics des tokens Hyperliquid et repère ceux qui sont noirs sur fond transparent
# (illisibles sur un fond sombre). Résultat : logos.json, sur cette branche seulement.
import io, json, time, urllib.parse, urllib.request
import cairosvg
from PIL import Image

UA = {"User-Agent": "perps-collector logos"}

def lire(url, corps=None, essais=3):
    for k in range(essais):
        try:
            r = urllib.request.Request(url, data=corps, headers=dict(UA, **({"Content-Type": "application/json"} if corps else {})))
            with urllib.request.urlopen(r, timeout=20) as f:
                return f.read()
        except Exception:
            if k == essais - 1:
                return None
            time.sleep(1.5 * (k + 1))

def mesure(svg):
    im = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg, output_width=64, output_height=64))).convert("RGBA")
    px = list(im.getdata())
    vus = [p for p in px if p[3] > 110]
    if not vus:
        return None
    lum = [(0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]) / 255 for p in vus]
    coins = [im.getpixel(c)[3] for c in ((1, 1), (62, 1), (1, 62), (62, 62))]
    return {"plein": round(len(vus) / len(px), 3), "lum": round(sum(lum) / len(lum), 3),
            "sombre": round(sum(1 for v in lum if v < 0.22) / len(lum), 3), "clair": round(sum(1 for v in lum if v > 0.6) / len(lum), 3),
            "coins_vides": sum(1 for a in coins if a < 40)}

meta = json.loads(lire("https://api.hyperliquid.xyz/info", b'{"type":"meta"}') or b'{"universe":[]}')
noms = [u["name"] for u in meta.get("universe", []) if not u.get("isDelisted")]
res, rates = {}, []
for n in noms:
    svg = lire("https://app.hyperliquid.xyz/coins/" + urllib.parse.quote(n) + ".svg")
    try:
        m = mesure(svg) if svg and b"<svg" in svg[:4000] else None
    except Exception:
        m = None
    if m:
        res[n] = m
    else:
        rates.append(n)
    time.sleep(0.08)
noirs = sorted(n for n, m in res.items() if m["sombre"] >= 0.55 and m["clair"] < 0.25)
json.dump({"lus": len(res), "total": len(noms), "noirs": noirs, "non_lus": rates, "mesures": res}, open("logos.json", "w"), ensure_ascii=False, indent=1, sort_keys=True)
print(len(res), "logos lus sur", len(noms), "| noirs :", noirs, "| non lus :", rates)
