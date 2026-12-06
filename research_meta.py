try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json,urllib.request,collections
def post(b):
    r=urllib.request.Request('https://api.hyperliquid.xyz/info',data=json.dumps(b).encode(),headers={'Content-Type':'application/json'})
    return json.load(urllib.request.urlopen(r,timeout=30))
m=post({'type':'meta','dex':'xyz'})
u=m['universe'];keys=collections.Counter(k for x in u for k in x)
print('cles',dict(keys))
for k in ('onlyIsolated','marginMode','isDelisted','growthMode'):
    print(k,collections.Counter(str(x.get(k)) for x in u))
for x in u[:80]:print(x.get('name'),x.get('maxLeverage'),x.get('onlyIsolated'),x.get('marginMode'),x.get('marginTableId'))
print('marginTables',json.dumps(m.get('marginTables'))[:1500])
