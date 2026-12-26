"""mesure hors production : la loi log-périodique (date de fin d'une bulle) sur des cours journaliers anciens. Totaux seulement, aucun nom ni prix."""
import json, os, subprocess, sys, time, random
import yfinance as yf
S = int(os.environ.get("RSHARD") or 0); N = max(1, int(os.environ.get("RNSHARDS") or 1))
A = ("AAPL MSFT NVDA AMZN GOOGL META TSLA AMD MU INTC AVGO QCOM TXN AMAT LRCX KLAC MRVL ON SMCI DELL ORCL CRM ADBE NOW SNOW PLTR NET DDOG CRWD ZS PANW OKTA MDB SHOP SQ PYPL COIN HOOD MSTR RIOT MARA CLSK HUT "
     "NFLX DIS ROKU SPOT UBER LYFT ABNB DASH SNAP PINS RBLX U TTD ZM DOCU TWLO TEAM WDAY INTU ADSK SNPS CDNS ASML TSM ARM STX WDC NTAP HPQ IBM CSCO ANET JNPR GLW COHR LITE CIEN VRT ETN GEV "
     "ENPH SEDG FSLR RUN PLUG FCEL BE NEE CEG VST SMR OKLO CCJ UEC LEU XOM CVX OXY SLB HAL DVN MRO APA FCX NEM GOLD AEM AA CLF X NUE MOS CF BA GE RTX LMT NOC RKLB ASTS LUNR "
     "JPM BAC C WFC GS MS SCHW V MA AXP BLK SOFI AFRM UPST LC PFE MRNA BNTX NVAX LLY NVO UNH CVS WBA ABBV BMY GILD REGN VRTX BIIB ILMN CRSP EDIT BEAM NTLA HIMS "
     "WMT COST TGT HD LOW NKE LULU SBUX MCD CMG DPZ CAVA CELH MNST KO PEP PM MO GM F RIVN LCID NIO XPEV LI BABA JD PDD BIDU TME BILI GME AMC BBBY KOSS CVNA W ETSY EBAY CHWY "
     "BTC-USD ETH-USD SOL-USD XRP-USD DOGE-USD ADA-USD AVAX-USD LINK-USD DOT-USD LTC-USD BCH-USD NEAR-USD ATOM-USD UNI-USD AAVE-USD FIL-USD TRX-USD XLM-USD ETC-USD ALGO-USD "
     "GC=F SI=F CL=F NG=F HG=F ^GSPC ^NDX ^SOX ^RUT").split()
L = [x for i, x in enumerate(A) if i % N == S]; D = {}
for i in range(0, len(L), 40):
    d = yf.download(L[i:i + 40], period="12y", interval="1d", auto_adjust=True, group_by="ticker", progress=False, threads=True)
    for s in L[i:i + 40]:
        try: c = d[s]["Close"].dropna(); c = c[c.index < "2026-12-13"]
        except Exception: continue
        if len(c) > 300: D[len(D)] = [round(float(x), 6) for x in c.values]
print("marchés", len(D)); json.dump(D, open("/tmp/d.json", "w"))
open("/tmp/m.mjs", "w").write(r"""
import fs from 'fs'; const LPPL=new Function(fs.readFileSync(process.argv[2],'utf8')+';return LPPL')();const D=JSON.parse(fs.readFileSync('/tmp/d.json')),R=[],B=[];let nl=0;
for(const k of Object.keys(D)){const P=D[k],Y=P.map(Math.log);let av=0,der=-99;for(let i=130;i<P.length-60;i+=2){
  const m60=Y[i]-Y[i-60],fu=P.slice(i+1,i+61),h=x=>Math.min(...fu.slice(0,x))/P[i]-1,mx=Math.max(...fu.slice(0,40)),im=fu.indexOf(mx)+1,o={c:0,m60:+m60.toFixed(3),b10:+h(10).toFixed(4),b20:+h(20).toFixed(4),b40:+h(40).toFixed(4),r5:+(fu[4]/P[i]-1).toFixed(4),r10:+(fu[9]/P[i]-1).toFixed(4),r20:+(fu[19]/P[i]-1).toFixed(4),r40:+(fu[39]/P[i]-1).toFixed(4),im};
  if(m60>.12&&i%6===4)B.push(o);if(m60<.03){av=0;continue}/* une bulle a d'abord monté */
  const z=LPPL.lis(Y,i);nl++;if(z.conf>=.1&&i-der>=1&&(av<.1||z.conf>=.3&&av<.3||z.conf>=.5&&av<.5)){R.push(Object.assign(o,{c:+z.conf.toFixed(2),av:+av.toFixed(2),tc:+z.tc.toFixed(1),t0:+z.t0.toFixed(1),t1:+z.t1.toFixed(1),k:+k}));der=i}av=z.conf}}
fs.writeFileSync(process.argv[3],JSON.stringify({R,B,nl}));console.log('lectures',nl,'alertes',R.length,'témoins',B.length)""")
t = time.time(); os.makedirs("research", exist_ok=True); print(subprocess.run(["node", "/tmp/m.mjs", os.path.abspath("research_lppl.js"), os.path.abspath(f"research/bulle_{S}.json")], capture_output=True, text=True, timeout=6600)); print(round(time.time() - t), "s")
