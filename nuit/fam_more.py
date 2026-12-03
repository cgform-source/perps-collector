"""Lot 8 : flux forcés et liens entre marchés. Règles écrites avant. Test final non calculé ici.
L1 rééquilibrage de fin de mois : si les actions ont fait bien mieux que les obligations sur le mois, les fonds équilibrés doivent vendre des actions
   les derniers jours (et inversement). Mesuré sur SPY / QQQ / ^GSPC, sortie à la clôture du dernier jour du mois.
L2 paires : deux actions très corrélées (corrélation mesurée sur l'apprentissage uniquement) ; écart > 2 écarts-types sur 60 j -> on joue le retour, 5 j.
L3 BTC -> actions crypto : le mouvement du BTC du vendredi soir au dimanche soir prédit-il la séance du lundi (ouverture -> clôture) de COIN, MSTR, MARA, RIOT, HOOD ?
L4 cascades de liquidations crypto (Binance 1 h, 2018-2026) : heure < -3 ATR(24 h) avec volume > 3× -> achat à l'heure suivante, 4 / 12 / 24 h ; idem hausse -> vente."""
import json, gzip, glob, numpy as np, datetime as dt
from collections import defaultdict
import lab

S = lab.load_daily("yf_*.json.gz")
TF = lab.trades_from
lab.PER = {"appr": (2005, 2016), "valid": (2017, 2021), "final": (2022, 2026)}
RES = []


def run(name, fam, T, SS=S):
    r = lab.evaluate(name, fam, {}, T, SS)
    RES.append(r)
    print(lab.short(r), flush=True)


# ---------- L1
T_ = S["TLT"]
tl = dict(zip(T_["d"].tolist(), T_["c"].tolist()))
for idx in ("SPY", "QQQ", "^GSPC"):
    for th in (0.03, 0.05):
        for nd in (3, 5):
            x = S[idx]
            d = x["d"]
            dates = [dt.date(1970, 1, 1) + dt.timedelta(days=int(v)) for v in d]
            T = []
            for i in range(30, len(d) - 1):
                if dates[i + 1].month == dates[i].month:
                    continue          # i = dernier jour du mois
                e = i - nd           # entrée à la clôture, nd séances avant la fin
                m0 = e
                while m0 > 0 and dates[m0 - 1].month == dates[e].month:
                    m0 -= 1
                m0 -= 1               # clôture du mois précédent
                a, b = int(d[m0]), int(d[e])
                if a not in tl or b not in tl:
                    continue
                rel = (x["c"][e] / x["c"][m0] - 1) - (tl[b] / tl[a] - 1)
                if abs(rel) >= th:
                    T += TF(S, idx, [e], -int(np.sign(rel)), "c", nd, "c")
            run("L1 rééquilibrage fin de mois : écart actions-obligations > %d %%, contrer les %d dernières séances · %s" % (th * 100, nd, idx), "flux_forces", T)

# ---------- L2
STK = [s for s in S if s.isalpha() and len(S[s]["c"]) > 4000]
lr = {}
for s in STK:
    x = S[s]
    y = 1970 + x["d"] // 365.2425
    m = (y >= 2008) & (y <= 2016)
    if m.sum() > 1500:
        lr[s] = dict(zip(x["d"][m].tolist(), np.log(x["c"][m]).tolist()))
syms = sorted(lr)
common = sorted(set.intersection(*[set(lr[s]) for s in syms[:5]]))[::5]   # échantillon de dates communes
M = np.array([[lr[s].get(d, np.nan) for d in common] for s in syms])
R = np.diff(M, axis=1)
ok = ~np.isnan(R).any(1)
syms = [s for s, k in zip(syms, ok) if k]
C = np.corrcoef(R[ok])
np.fill_diagonal(C, 0)
pairs = []
used = set()
for i, j in sorted(zip(*np.triu_indices(len(syms), 1)), key=lambda ij: -C[ij]):
    if syms[i] in used or syms[j] in used:
        continue
    pairs.append((syms[i], syms[j]))
    used |= {syms[i], syms[j]}
    if len(pairs) >= 40:
        break
print("paires :", pairs[:10], flush=True)
for zt in (2.0, 2.5):
    T = []
    for a, b in pairs:
        xa, xb = S[a], S[b]
        db = {int(d): i for i, d in enumerate(xb["d"])}
        ia = [i for i, d in enumerate(xa["d"]) if int(d) in db]
        ib = [db[int(xa["d"][i])] for i in ia]
        sp = np.log(xa["c"][ia]) - np.log(xb["c"][ib])
        i = 80
        while i < len(sp) - 6:
            w = sp[i - 60:i + 1]
            z = (sp[i] - w.mean()) / (w.std() + 1e-12)
            if abs(z) >= zt:
                s_ = -int(np.sign(z))
                ta = TF(S, a, [ia[i]], s_, "c", 5, "c")
                tb = TF(S, b, [ib[i]], -s_, "c", 5, "c")
                if ta and tb:
                    t1, t2 = ta[0], tb[0]
                    T.append((a + "/" + b, t1[1], s_, (t1[3] + t2[3]) / 2, (t1[4] + t2[4]) / 2, t1[5], t1[6], "c", "c", (t1[9] + t2[9]) / 2))
                i += 6
            else:
                i += 1
    run("L2 paires très corrélées : écart > %g σ sur 60 j, retour 5 j (moitié par jambe)" % zt, "paires", T, None)

# ---------- L3
K = {}
for f in glob.glob("/home/claude/rs/data/bn_*.json.gz"):
    K.update(json.load(gzip.open(f, "rt"))["k"])
b = np.array(sorted(K["BTCUSDT"]), dtype=float)
bt = dict(zip((b[:, 0] // 3600000).astype(int).tolist(), b[:, 4].tolist()))
for th in (0.03, 0.06):
    for mode in ("suivre", "contrer"):
        T = []
        for s in ("COIN", "MSTR", "MARA", "RIOT", "HOOD"):
            if s not in S:
                continue
            x = S[s]
            for i in range(1, len(x["d"])):
                d = int(x["d"][i])
                if dt.date(1970, 1, 1) + dt.timedelta(days=d) and (d + 3) % 7 != 0:   # lundi
                    continue
                fri, sun = (d - 3) * 24 + 21, (d - 1) * 24 + 23
                if fri in bt and sun in bt:
                    r = bt[sun] / bt[fri] - 1
                    if abs(r) >= th:
                        sd = int(np.sign(r)) * (1 if mode == "suivre" else -1)
                        T += TF(S, s, [i - 1], sd, "o", 0, "c")
        lab.PER = {"appr": (2018, 2021), "valid": (2022, 2023), "final": (2024, 2026)}
        run("L3 BTC week-end > %d %% : %s lundi (ouverture -> clôture) sur actions crypto" % (th * 100, mode), "lead_lag", T)
        lab.PER = {"appr": (2005, 2016), "valid": (2017, 2021), "final": (2022, 2026)}

# ---------- L4
lab.PER = {"appr": (2018, 2021), "valid": (2022, 2023), "final": (2024, 2026)}
for s in sorted(K):
    pass
cut = lambda t: "appr" if t < dt.datetime(2022, 1, 1).timestamp() * 1000 else "valid" if t < dt.datetime(2024, 1, 1).timestamp() * 1000 else "final"
COST = 2 * lab.FEE_MKT
for k_ in (3.0, 4.0):
    for hold in (4, 12, 24):
        for mode in ("contrer", "suivre"):
            P = {"appr": ([], []), "valid": ([], [])}
            for s, rows in K.items():
                a = np.array(sorted(rows), dtype=float)
                tr = a[:, 2] - a[:, 3]
                atr = np.r_[np.full(24, np.nan), np.convolve(tr, np.ones(24) / 24, "valid")[:-1]]
                vm = np.r_[np.full(48, np.nan), np.convolve(a[:, 5], np.ones(48) / 48, "valid")[:-1]]
                mv = (a[:, 4] - a[:, 1]) / atr
                i = 50
                while i < len(a) - hold - 2:
                    if abs(mv[i]) >= k_ and a[i, 5] > 3 * vm[i]:
                        sd = -int(np.sign(mv[i])) * (1 if mode == "contrer" else -1)
                        p = cut(a[i, 0])
                        if p != "final":
                            g = sd * (a[i + hold, 4] / a[i + 1, 1] - 1)
                            P[p][0].append(g - COST - (0.0003 if sd > 0 else -0.00015) * hold / 24)
                            P[p][1].append(int(a[i, 0] // 86400000))
                        i += hold + 1
                    else:
                        i += 1
            out = {"name": "L4 cascade crypto 1 h > %g ATR et volume > 3× : %s, %d h" % (k_, mode, hold), "family": "cascades", "params": {}}
            for p in ("appr", "valid"):
                v, d = np.array(P[p][0]), np.array(P[p][1])
                if len(v) >= 20:
                    ci = lab.boot(v, d)
                    out[p] = {"n": len(v), "net": round(float(v.mean()) * 100, 4), "ci": [round(c * 100, 4) for c in ci], "ok": bool(ci[0] > 0)}
                else:
                    out[p] = {"n": len(v)}
            with open(lab.REG, "a") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
            RES.append(out)
            print("%-62s | A %s | V %s" % (out["name"][:62], out["appr"], out["valid"]), flush=True)
json.dump(RES, open("/home/claude/rs/res_fam_more.json", "w"), ensure_ascii=False, default=str)
print("essais :", len(RES), "| passent les deux :", sum(1 for r in RES if r["appr"].get("ok") and r["valid"].get("ok")))
