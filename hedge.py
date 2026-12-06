"""Phase 6 (K4) : une couverture aurait-elle protégé ? Mesure sur l'historique, sans rien changer en production.

Situation de départ : tu détiens l'actif (exemple : des actions tokenisées) et une « raison » apparaît.
On compare « garder seul » et « garder + short de la moitié sur le perp » pendant la durée de la raison,
frais compris (entrée et sortie du short au marché). Funding non compté (faible sur ces durées, il peut
jouer dans les deux sens) : c'est écrit dans la sortie.

Raisons mesurées :
- clôture 4 h sous un support majeur (jusqu'à 72 h, ou retour au-dessus du support en clôture 4 h),
- alerte grave du collecteur (72 h ; historique encore court).
Les résultats d'entreprise ne sont pas mesurés : pas d'historique fiable des dates ici.
Sortie : data/hedge.json (aucune donnée personnelle).
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, math, os, random, time
import trader

H = 3600000
FEE_TAKER = 0.0008
COINS = ["xyz:NVDA", "xyz:AAPL", "xyz:MSFT", "xyz:AMZN", "xyz:GOOGL", "xyz:META", "xyz:TSLA", "xyz:AMD", "xyz:PLTR",
         "xyz:COIN", "xyz:MSTR", "xyz:NFLX", "xyz:HOOD", "xyz:ORCL", "xyz:AVGO", "xyz:MU", "xyz:INTC", "xyz:SP500",
         "BTC", "ETH", "SOL", "HYPE"]
if os.environ.get("HEDGE_COINS"):
    COINS = os.environ["HEDGE_COINS"].split(",")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "hedge.json")
DANGER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "danger_state.json")
MIN_N = 30
random.seed(7)


def fetch(coin):
    end = int(time.time() * 1000)
    for k in range(3):
        try:
            d = trader.post({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1h", "startTime": end - 5000 * H, "endTime": end}}, timeout=40)
            cs = [{"t": int(x["t"]), "o": float(x["o"]), "h": float(x["h"]), "l": float(x["l"]), "c": float(x["c"]), "v": float(x.get("v") or 0)} for x in d]
            for ts, r in trader.SPLITS.get(coin, []):
                for x in cs:
                    if x["t"] < ts:
                        for f in ("o", "h", "l", "c"):
                            x[f] /= r
            return cs
        except Exception as e:
            print("  retry", coin, type(e).__name__)
            time.sleep(10)
    return []


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def boot(v, B=600):
    if len(v) < 5:
        return None
    m = []
    for _ in range(B):
        s = [v[random.randrange(len(v))] for _ in v]
        m.append(sum(s) / len(s))
    m.sort()
    return [round(m[int(.025 * B)], 2), round(m[int(.975 * B) - 1], 2)]


def effect(ret):
    """Effet en dollars, pour 1 000 $ détenus, d'un short de la moitié : gain du short moins frais."""
    return -0.5 * 1000 * ret - 500 * FEE_TAKER * 2


def summ(ev):
    n = len(ev)
    if not n:
        return {"n": 0, "verdict": "indéterminé"}
    eff = [e["eff"] for e in ev]
    prot = sum(1 for x in eff if x > 0)
    ci = boot(eff)
    avg = round(sum(eff) / n, 2)
    ver = "indéterminé" if n < MIN_N or not ci else ("a protégé en moyenne" if ci[0] > 0 else "a coûté en moyenne" if ci[1] < 0 else "indéterminé")
    return {"n": n, "protect": round(prot / n, 3), "protect_ci": wilson(prot, n), "avg": avg, "avg_ci": ci,
            "med_h": sorted(e["h"] for e in ev)[n // 2], "verdict": ver}


def main():
    sup_ev, dang_ev = [], []
    data = {}
    for c in COINS:
        h1 = fetch(c)
        time.sleep(4)
        if len(h1) < 600:
            print(c, "pas assez de données")
            continue
        data[c] = h1
        c4 = trader.agg(h1, 4)
        cool = 0
        for i in range(60, len(c4) - 1):
            k, kp = c4[i], c4[i - 1]
            if k["t"] < cool:
                continue
            a4 = trader.atr(c4[max(0, i - 60):i + 1])[-1]
            if not a4:
                continue
            lows = sorted(p for _, t, p in trader.swings(c4[max(0, i - 180):i], 2) if t == "L")
            # support majeur : creux testé au moins 2 fois (à 0,35 ATR près), juste sous la clôture précédente
            cand = [p for p in lows if p < kp["c"]]
            S = None
            for p in sorted(cand, reverse=True):
                if sum(1 for q in lows if abs(q - p) <= 0.35 * a4) >= 2:
                    S = p
                    break
            if not S or not (kp["c"] > S and k["c"] < S - 0.1 * a4):
                continue
            end = None
            for j in range(i + 1, min(len(c4), i + 19)):
                end = j
                if c4[j]["c"] > S:
                    break
            if end is None:
                continue
            ret = c4[end]["c"] / k["c"] - 1
            sup_ev.append({"c": c, "t": k["t"], "ret": ret, "eff": round(effect(ret), 2), "h": (c4[end]["t"] - k["t"]) // H + 4})
            cool = k["t"] + 72 * H
        print(c, len(h1), "événements", sum(1 for e in sup_ev if e["c"] == c), flush=True)
    # couverture par l'indice (idée skfolio : bêta) : shorter le S&P 500 à hauteur de bêta × la moitié détenue
    betas = {}
    sp = data.get("xyz:SP500")
    idx_ev = []
    if sp:
        spm = {k["t"]: k["c"] for k in sp}
        for c, h1 in data.items():
            if not c.startswith("xyz:") or c == "xyz:SP500":
                continue
            xs, ys = [], []
            for i in range(max(1, len(h1) - 720), len(h1)):
                a0, a1 = spm.get(h1[i - 1]["t"]), spm.get(h1[i]["t"])
                if a0 and a1:
                    xs.append(a1 / a0 - 1); ys.append(h1[i]["c"] / h1[i - 1]["c"] - 1)
            if len(xs) > 200:
                mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
                vx = sum((x - mx) ** 2 for x in xs)
                if vx > 0:
                    betas[c] = round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / vx, 2)
        for e in sup_ev:
            b_ = betas.get(e["c"])
            if b_ is None:
                continue
            t0, t1 = e["t"], e["t"] + e["h"] * H
            p0 = next((k["c"] for k in sp if k["t"] >= t0), None)
            p1 = next((k["c"] for k in reversed(sp) if k["t"] <= t1), None)
            if p0 and p1:
                r_sp = p1 / p0 - 1
                eff = -0.5 * 1000 * b_ * r_sp - 500 * abs(b_) * FEE_TAKER * 2
                idx_ev.append({"c": e["c"], "t": t0, "ret": r_sp, "eff": round(eff, 2), "h": e["h"]})
    try:
        A = json.load(open(DANGER)).get("alerts") or []
    except Exception:
        A = []
    for a in A:
        c = "xyz:" + str(a.get("asset") or "")
        h1 = data.get(c)
        t0 = a.get("first")
        if not h1 or not t0:
            continue
        i0 = next((i for i, k in enumerate(h1) if k["t"] >= t0), None)
        if i0 is None or i0 + 2 >= len(h1):
            continue
        j = min(len(h1) - 1, i0 + 72)
        ret = h1[j]["c"] / h1[i0]["o"] - 1
        dang_ev.append({"c": c, "t": t0, "ret": ret, "eff": round(effect(ret), 2), "h": j - i0})
    out = {"at": int(time.time() * 1000), "fee_side": FEE_TAKER, "min_n": MIN_N,
           "raisons": {"clôture 4 h sous un support majeur": summ(sup_ev), "alerte grave active": summ(dang_ev),
                       "résultats dans moins de 48 h": {"n": 0, "verdict": "non mesuré", "note": "pas d'historique fiable des dates de résultats"},
                       "clôture 4 h sous un support majeur, couverture par le S&P 500": summ(idx_ev)},
           "betas": betas,
           "notes": ["Effet en dollars pour 1 000 $ détenus, couverture de la moitié par un short du perp, frais d'entrée et de sortie compris.",
                     "Funding non compté : faible sur ces durées, il peut jouer dans les deux sens.",
                     "« A protégé » = le short a rapporté plus que ses frais pendant la durée de la raison."]}
    json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(out["raisons"], ensure_ascii=False))


if __name__ == "__main__":
    main()
