try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import asyncio,json,time,websockets
async def main():
    async with websockets.connect('wss://api.hyperliquid.xyz/ws',max_size=None) as ws:
        for s in [{'type':'candle','coin':'xyz:NVDA','interval':'1m'},{'type':'candle','coin':'xyz:GOOGL','interval':'5m'},{'type':'allMids','dex':'xyz'},{'type':'trades','coin':'xyz:NVDA'}]:
            await ws.send(json.dumps({'method':'subscribe','subscription':s}))
        t0=time.time();n={}
        while time.time()-t0<45:
            try:m=json.loads(await asyncio.wait_for(ws.recv(),10))
            except asyncio.TimeoutError:print('timeout');continue
            ch=m.get('channel');n[ch]=n.get(ch,0)+1
            if n[ch]<=3:print(round(time.time()-t0,1),ch,json.dumps(m.get('data'))[:300])
        print('counts',n)
asyncio.run(main())
