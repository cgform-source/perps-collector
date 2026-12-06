"""Collecte du carnet d'ordres pendant la séance US (piste 4 de Luc, 4 déc.) — données publiques Hyperliquid, aucun ordre.
Toutes les 60 s, pour ~30 marchés : les 20 meilleurs niveaux de chaque côté (fin) et 20 niveaux regroupés (large, ±1 % environ).
Écrit research/carnet_AAAA-MM-JJ.json.gz (publié sur la branche research-data). Sert à tester plus tard si les « murs »
d'ordres et leur position expliquent qu'un bord de range tienne ou casse."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, time, gzip, os, urllib.request, urllib.error, datetime as dtm

URL = "https://api.hyperliquid.xyz/info"
FIN = int(os.environ.get("CARNET_FIN_UTC", "2105"))  # HHMM UTC


def post(b):
    for k in range(5):
        try:
            r = urllib.request.Request(URL, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
            return json.load(urllib.request.urlopen(r, timeout=15))
        except urllib.error.HTTPError as e:
            if e.code != 429 or k == 4:
                raise
            time.sleep(3 * (k + 1))


def marches():
    out = []
    x = post({"type": "metaAndAssetCtxs", "dex": "xyz"})
    out += [u["name"] for u, c in sorted(zip(x[0]["universe"], x[1]), key=lambda z: -float(z[1].get("dayNtlVlm") or 0)) if not u.get("isDelisted")][:22]
    m = post({"type": "metaAndAssetCtxs"})
    out += [u["name"] for u, c in sorted(zip(m[0]["universe"], m[1]), key=lambda z: -float(z[1].get("dayNtlVlm") or 0)) if not u.get("isDelisted")][:8]
    return out


def lv(side):
    return [[float(l["px"]), round(float(l["sz"]), 4), int(l["n"])] for l in side]


M = marches()
day = dtm.datetime.utcnow().strftime("%Y-%m-%d")
path = "research/carnet_%s.json.gz" % day
os.makedirs("research", exist_ok=True)
D = {"marches": M, "snaps": []}
print(len(M), "marchés", flush=True)
while True:
    now = dtm.datetime.utcnow()
    if now.hour * 100 + now.minute >= FIN:
        break
    t0 = time.time()
    for c in M:
        try:
            a = post({"type": "l2Book", "coin": c})
            b = post({"type": "l2Book", "coin": c, "nSigFigs": 4})
            D["snaps"].append({"c": c, "t": int(a.get("time") or time.time() * 1000), "fin": [lv(a["levels"][0]), lv(a["levels"][1])], "large": [lv(b["levels"][0]), lv(b["levels"][1])]})
        except Exception as e:
            print(c, str(e)[:80], flush=True)
    if len(D["snaps"]) % (len(M) * 30) < len(M):
        json.dump(D, gzip.open(path, "wt"), separators=(",", ":"))
        print(now.strftime("%H:%M"), len(D["snaps"]), "photos", flush=True)
    time.sleep(max(1, 60 - (time.time() - t0)))
json.dump(D, gzip.open(path, "wt"), separators=(",", ":"))
print("fin", len(D["snaps"]), "photos")
