"""Le perp n'est pas l'action : les signaux finalistes (calculés sur l'action) mesurés sur les prix réels des perps HIP-3 (depuis nov. 2025) + funding réel."""
import json, gzip, glob, numpy as np, datetime as dt
exec(open("finals.py").read().split("P_STK =")[0])
MAP = {"SP500": "^GSPC", "XYZ100": "^NDX", "GOLD": "GC=F", "SILVER": "SI=F", "CL": "CL=F", "BRENTOIL": "BZ=F", "NATGAS": "NG=F", "COPPER": "HG=F",
       "SKHX": "000660.KS", "SKHY": "000660.KS", "SMSN": "005930.KS", "KIOXIA": "285A.T", "HYUNDAI": "005380.KS", "KR200": "^KS200", "JP225": "^N225",
       "PLATINUM": "PL=F", "PALLADIUM": "PA=F", "URANIUM": "URA"}
HD, HF = {}, {}
for f in glob.glob("/home/claude/rs/data/hl_*.json.gz"):
    j = json.load(gzip.open(f, "rt"))
    for k, v in j["d"].items():
        if k.startswith("xyz:"):
            u = MAP.get(k[4:], k[4:])
            if u not in HD or len(v) > len(HD[u]):
                HD[u] = {int(r[0] // 86400000): r[4] for r in v}
                HF[u] = j["f"].get(k, [])
fr = [r[1] for v in HF.values() for r in v]
print("funding HIP-3 moyen payé par un long : %.4f %% par jour" % (np.mean(fr) * 24 * 100), "| sur", len(HF), "marchés", flush=True)
for nm, gen in (("F3b", g3), ("F4", g4)):
    a, b = [], []
    for s in H3:
        if s not in HD:
            continue
        for t in gen(s, S[s]):
            d0 = int(S[s]["d"][t[5]]); d1 = int(S[s]["d"][t[6]])
            if d0 in HD[s] and d1 in HD[s]:
                a.append(t[3]); b.append(HD[s][d1] / HD[s][d0] - 1)
    a, b = np.array(a), np.array(b)
    if len(a) > 5:
        print("%s : %d trades sur la période des perps | action brut %+.2f %% | perp brut %+.2f %% | corrélation %.2f | perp net (frais 0,13 %% + funding réel) %+.2f %%" %
              (nm, len(a), a.mean() * 100, b.mean() * 100, np.corrcoef(a, b)[0, 1], (b.mean() - 0.0013 - np.mean(fr) * 24 * 5) * 100), flush=True)
