# Lit les logos publics des tokens Hyperliquid et prépare une page que Chrome dessine et mesure,
# pour repérer ceux qui sont noirs sur fond transparent (illisibles sur un fond sombre).
# Résultat : logos.json et planche.png, sur cette branche seulement.
import base64, html, json, re, subprocess, sys, time, urllib.parse, urllib.request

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

meta = json.loads(lire("https://api.hyperliquid.xyz/info", b'{"type":"meta"}') or b'{"universe":[]}')
noms = [u["name"] for u in meta.get("universe", []) if not u.get("isDelisted")]
img = {}
for n in noms:
    b = lire("https://app.hyperliquid.xyz/coins/" + urllib.parse.quote(n) + ".svg")
    if b and b"<svg" in b:
        img[n] = "data:image/svg+xml;base64," + base64.b64encode(b).decode()
    time.sleep(0.08)

PAGE = """<!doctype html><meta charset=utf-8><style>body{margin:0;background:#0f1a1f;color:#cfe;font:12px sans-serif;width:1500px}
#g{display:grid;grid-template-columns:repeat(10,1fr);gap:8px;padding:10px}.c{display:grid;grid-template-columns:52px 52px;gap:4px;justify-content:center;text-align:center}.c b{grid-column:1/3}
.c img{width:44px;height:44px;padding:4px;border-radius:10px}.c img+img{background:#fff}pre{display:none}</style><div id=g></div><pre id=r></pre><script>
const D=__D__,O={};(async()=>{for(const n in D){const i=new Image();i.src=D[n];try{await i.decode()}catch(e){O[n]=null;continue}
const c=document.createElement('canvas');c.width=c.height=64;const x=c.getContext('2d');x.drawImage(i,0,0,64,64);const p=x.getImageData(0,0,64,64).data;let v=0,s=0,cl=0,lu=0;
for(let k=0;k<p.length;k+=4){if(p[k+3]<110)continue;v++;const l=(.2126*p[k]+.7152*p[k+1]+.0722*p[k+2])/255;lu+=l;if(l<.22)s++;if(l>.6)cl++}
O[n]=v?{plein:+(v/4096).toFixed(3),lum:+(lu/v).toFixed(3),sombre:+(s/v).toFixed(3),clair:+(cl/v).toFixed(3)}:null;
if(O[n]&&O[n].sombre>=.5&&O[n].clair<.1){const d=document.createElement('div');d.className='c';d.innerHTML='<img src="'+D[n]+'"><img src="'+D[n]+'"><b>'+n+'</b>';g.append(d)}}
r.textContent='DEBUT'+JSON.stringify(O)+'FIN'})()</script>"""
open("/tmp/planche.html", "w").write(PAGE.replace("__D__", json.dumps(img)))
C = ["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--window-size=1500,900", "--virtual-time-budget=30000"]
dom = subprocess.run(C + ["--dump-dom", "file:///tmp/planche.html"], capture_output=True, text=True, timeout=120).stdout
m = re.findall(r"DEBUT(\{.*?\})FIN", dom, re.S)
O = json.loads(html.unescape(m[-1])) if m else {}
subprocess.run(C + ["--screenshot=planche.png", "file:///tmp/planche.html"], timeout=120)
json.dump({"lus": sum(1 for v in O.values() if v), "total": len(noms), "non_lus": [n for n in noms if not O.get(n)], "mesures": O}, open("logos.json", "w"), ensure_ascii=False, indent=1, sort_keys=True)
print(sum(1 for v in O.values() if v), "logos mesurés sur", len(noms))
if not O:
    sys.exit("mesure vide")
