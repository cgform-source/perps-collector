"""Lot 7 : décoder les 65 day traders « humains » gagnants (ordres des 90 derniers jours).
Contexte de chaque ouverture de position sur les bougies 1 h Hyperliquid, comparé à des entrées au hasard sur les mêmes marchés.
Puis : la situation qui revient le plus chez eux est-elle gagnante comme règle à nous ? (moitié ancienne pour choisir, moitié récente pour juger)"""
import json, gzip, glob, numpy as np, datetime as dt
from collections import defaultdict, Counter
import lab

W = set(json.load(open("/home/claude/rs/daytraders.json")))
F = {}
for f in glob.glob("/home/claude/research/data/fills_p_*.json.gz"):
    for k, v in json.load(gzip.open(f, "rt")).items():
        if k in W:
            F[k] = v
HH = {}
for f in glob.glob("/home/claude/rs/data/hl_*.json.gz"):
    HH.update(json.load(gzip.open(f, "rt"))["h"])
B = {}
for m, rows in HH.items():
    a = np.array(rows, dtype=float)
    if len(a) > 500:
        B[m] = {"t": (a[:, 0] // 3600000).astype(int), "o": a[:, 1], "h": a[:, 2], "l": a[:, 3], "c": a[:, 4], "v": a[:, 5]}
        x = B[m]
        tr = x["h"] - x["l"]
        x["atr"] = np.r_[np.full(24, np.nan), np.convolve(tr, np.ones(24) / 24, "valid")[:-1]]   # ATR 1 h moyen des 24 h précédentes
        x["vm"] = np.r_[np.full(48, np.nan), np.convolve(x["v"], np.ones(48) / 48, "valid")[:-1]]
        x["ix"] = {t: i for i, t in enumerate(x["t"])}
print(len(F), "portefeuilles,", len(B), "marchés horaires", flush=True)


def ctx(m, hk, side):
    x = B[m]
    i = x["ix"].get(hk)
    if i is None or i < 50 or i + 5 >= len(x["c"]) or not x["atr"][i] > 0:
        return None
    a = x["atr"][i]
    ref = x["o"][i]            # prix à l'ouverture de l'heure d'entrée (connu)
    f = {"h": int(hk % 24), "wd": dt.datetime.fromtimestamp(hk * 3600, dt.timezone.utc).weekday(),
         "r1": side * (ref - x["o"][i - 1]) / a, "r4": side * (ref - x["o"][i - 4]) / a, "r24": side * (ref - x["o"][i - 24]) / a,
         "pos24": (ref - x["l"][i - 24:i].min()) / max(1e-12, x["h"][i - 24:i].max() - x["l"][i - 24:i].min()),
         "vol": x["v"][i - 1] / x["vm"][i] if x["vm"][i] > 0 else np.nan}
    if side < 0:
        f["pos24"] = 1 - f["pos24"]
    f["fw1"] = side * (x["c"][i] / ref - 1)
    f["fw4"] = side * (x["c"][i + 3] / ref - 1)
    return f


ENT = []
for w, fl in F.items():
    pos = defaultdict(float)
    seen = set()
    for t, c, di, sd, px, sz, sp, cp in fl:
        if c.startswith("@") or c not in B:
            continue
        if c not in seen:
            seen.add(c)
            pos[c] = sp
        q = sz if sd == "B" else -sz
        b, a = pos[c], pos[c] + q
        if abs(b) < 1e-12 and abs(a) > 1e-12:
            f = ctx(c, int(t // 3600000), 1 if a > 0 else -1)
            if f:
                f.update(w=w, m=c, t=int(t // 3600000), side=1 if a > 0 else -1)
                ENT.append(f)
        pos[c] = a
print("entrées avec contexte :", len(ENT), "sur", len(F), "portefeuilles", flush=True)
rng = np.random.default_rng(3)
RND = []
for e in ENT:
    x = B[e["m"]]
    for _ in range(3):
        i = int(rng.integers(60, len(x["t"]) - 6))
        f = ctx(e["m"], int(x["t"][i]), e["side"])
        if f:
            RND.append(f)


def desc(L, k):
    v = np.array([e[k] for e in L if np.isfinite(e[k])])
    return round(float(np.mean(v)), 3), round(float(np.median(v)), 3)


out = {"n": len(ENT), "n_hasard": len(RND)}
for k in ("r1", "r4", "r24", "pos24", "vol", "fw1", "fw4"):
    out[k] = {"eux": desc(ENT, k), "hasard": desc(RND, k)}
    print(k, out[k], flush=True)
hz = Counter(e["h"] for e in ENT)
hr = Counter(e["h"] for e in RND)
out["heures"] = {h: [round(hz[h] / len(ENT), 3), round(hr[h] / len(RND), 3)] for h in range(24)}
print("heures UTC sur-représentées :", sorted(((round(hz[h] / len(ENT) / max(1e-9, hr[h] / len(RND)), 2), h) for h in range(24)), reverse=True)[:6], flush=True)
print("long / short :", Counter(e["side"] for e in ENT), flush=True)
# situations : contre le mouvement des 4 dernières heures ou avec ; près du bas ou du haut de 24 h
for nm, f in (("contre le mouvement 4 h (r4 < -1 ATR)", lambda e: e["r4"] < -1), ("avec le mouvement 4 h (r4 > 1 ATR)", lambda e: e["r4"] > 1),
              ("près du bas de 24 h pour un achat / du haut pour une vente", lambda e: e["pos24"] < 0.2), ("près de l'autre extrême", lambda e: e["pos24"] > 0.8),
              ("volume de l'heure précédente > 2 × moyenne", lambda e: e["vol"] > 2)):
    a = [e for e in ENT if f(e)]
    b = [e for e in RND if f(e)]
    out[nm] = [round(len(a) / len(ENT), 3), round(len(b) / len(RND), 3), desc(a, "fw4") if a else None]
    print("%-60s eux %.3f hasard %.3f | rendement 4 h après leurs entrées %s" % (nm, out[nm][0], out[nm][1], out[nm][2]), flush=True)
json.dump(out, open("/home/claude/rs/res_fam_dt.json", "w"), ensure_ascii=False, default=float)
json.dump(ENT, open("/home/claude/rs/dt_entries.json", "w"), default=float)
