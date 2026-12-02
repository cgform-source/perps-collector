"""Rejeu des signaux du « point » sur l'historique (onglet Backtest du dashboard). Mesure seulement : ne change rien en production.

Pour chaque actif, heure par heure sur ~7 mois de bougies 1 h Hyperliquid, sans regard vers le futur :
  1. les niveaux sont recalculés comme le moteur (trader.levels, bougies 4 h et jour connues à ce moment-là) ;
  2. les deux signaux du point sont calculés avec la même règle que la page (signals.signals) ;
  3. un signal se déclenche quand une bougie 1 h clôture au-delà de son seuil ;
  4. on regarde ensuite, bougie par bougie, ce qui est touché en premier : la cible 1, le stop, ou rien en 3 jours.
Résultats en R (1 R = l'écart entre le seuil et le stop), frais estimés compris, intervalles de confiance à 95 %.
Aucun montant en dollars : ce sont des faits sur le passé, pas des trades simulés avec ton argent.
Résultat : data/replay.json.
"""
import json, os, time, math, random, bisect, datetime as dt
from zoneinfo import ZoneInfo
import trader
import signals as SG

COINS = ["BTC", "ETH", "SOL", "HYPE", "XRP", "DOGE", "BNB", "SUI", "LINK", "AVAX",
         "xyz:NVDA", "xyz:AAPL", "xyz:MSFT", "xyz:AMZN", "xyz:GOOGL", "xyz:META", "xyz:TSLA", "xyz:AMD", "xyz:PLTR",
         "xyz:COIN", "xyz:MSTR", "xyz:NFLX", "xyz:HOOD", "xyz:ORCL", "xyz:AVGO", "xyz:MU", "xyz:INTC",
         "xyz:GOLD", "xyz:SILVER", "xyz:CL", "xyz:SP500"]
H, D = 3600000, 86400000
PAR = ZoneInfo("Europe/Paris")
FEE_RT = 0.0016          # aller-retour : frais + glissement, prudent (comme le laboratoire)
MAX_BARS = 72            # 3 jours
MIN_N = 30
BUDGET = float(os.environ.get("REPLAY_BUDGET", "2400"))
T0 = time.time()
random.seed(11)
if os.environ.get("REPLAY_COINS"):
    COINS = os.environ["REPLAY_COINS"].split(",")


def fetch(coin, interval, n):
    end = int(time.time() * 1000)
    step = H if interval == "1h" else D
    for _ in range(3):
        try:
            d = trader.post({"type": "candleSnapshot", "req": {"coin": coin, "interval": interval, "startTime": end - n * step, "endTime": end}}, timeout=40)
            cs = [{"t": int(x["t"]), "o": float(x["o"]), "h": float(x["h"]), "l": float(x["l"]), "c": float(x["c"]), "v": float(x.get("v") or 0)} for x in d]
            for ts, r in trader.SPLITS.get(coin, []):
                for x in cs:
                    if x["t"] < ts:
                        for f in ("o", "h", "l", "c"):
                            x[f] /= r
                        x["v"] *= r
            return cs
        except Exception as e:
            print("  retry", coin, interval, type(e).__name__, flush=True)
            time.sleep(15)
    return []


def daily_upto(d1, h1, i):
    now = h1[i]["t"] + H
    day0 = (now - 1) // D * D
    j = bisect.bisect_left([k["t"] for k in d1], day0)
    hs = [k for k in h1[max(0, i - 30):i + 1] if k["t"] >= day0]
    out = d1[max(0, j - 240):j]
    if hs:
        out = out + [{"t": day0, "o": hs[0]["o"], "h": max(k["h"] for k in hs), "l": min(k["l"] for k in hs), "c": hs[-1]["c"], "v": sum(k["v"] for k in hs)}]
    return out


def cls_of(coin):
    return "crypto" if ":" not in coin else ("indice/matière" if coin.split(":")[-1] in trader.NOT_STOCK else "action")


def pseudo_proj(c4, d, px, a4):
    """Même forme que la projection du collecteur (trader.analyze) : zones ±0,15 ATR 4 h et niveaux comptés."""
    sup, res = trader.levels(c4, d, px, a4)
    zone = lambda z: [z["p"] - 0.15 * a4, z["p"] + 0.15 * a4]
    return {"sup": [zone(z) for z in sup[:2]], "res": [zone(z) for z in res[:2]], "atr4h": a4,
            "x": {"lv": {"sup": [[z["p"], z["n"]] for z in sup], "res": [[z["p"], z["n"]] for z in res]}}}


def follow(h1, i0, lg, fill, sl, t1):
    """Après la clôture de déclenchement (bougie i0) : cible 1, stop, ou fin du délai. Bougie qui touche les deux : stop (prudence)."""
    risk = abs(fill - sl) or 1e-12
    s = 1 if lg else -1
    for j in range(i0 + 1, min(len(h1), i0 + 1 + MAX_BARS)):
        k = h1[j]
        if (k["l"] <= sl) if lg else (k["h"] >= sl):
            return -1.0, j - i0, "stop", j
        if (k["h"] >= t1) if lg else (k["l"] <= t1):
            return s * (t1 - fill) / risk, j - i0, "cible", j
    j = min(len(h1), i0 + 1 + MAX_BARS) - 1
    if j - i0 < MAX_BARS:
        return None, None, None, j  # pas encore 3 jours de recul
    return s * (h1[j]["c"] - fill) / risk, MAX_BARS, "délai", j


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d_ = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d_
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d_
    return [round(c - h, 3), round(c + h, 3)]


def boot_ci(trs, B=800):
    days = {}
    for t in trs:
        days.setdefault(t["day"], []).append(t["net"])
    blocks = list(days.values())
    if len(trs) < 5 or len(blocks) < 3:
        return None
    ms = []
    for _ in range(B):
        s = n = 0
        for _ in range(len(blocks)):
            b = blocks[random.randrange(len(blocks))]
            s += sum(b); n += len(b)
        ms.append(s / n)
    ms.sort()
    return [round(ms[int(0.025 * B)], 3), round(ms[int(0.975 * B)], 3)]


def summ(trs):
    n = len(trs)
    if not n:
        return {"n": 0}
    out = {k: sum(1 for t in trs if t["out"] == k) for k in ("cible", "stop", "délai")}
    ci = boot_ci(trs)
    m = sum(t["net"] for t in trs) / n
    v = ("indéterminé (échantillon faible)" if n < MIN_N or ci is None else "favorable" if ci[0] > 0 else "défavorable" if ci[1] < 0 else "indéterminé")
    hold = sorted(t["bars"] for t in trs)
    rr = sorted(t["rr"] for t in trs)
    return {"rr_med": rr[len(rr) // 2], "n": n, "cible": out["cible"], "stop": out["stop"], "delai": out["délai"], "cible_ci": wilson(out["cible"], n),
            "gross": round(sum(t["gross"] for t in trs) / n, 3), "net": round(m, 3), "net_ci": ci, "verdict": v,
            "fee": round(sum(t["fee"] for t in trs) / n, 3), "hold_med_h": hold[len(hold) // 2], "days": len({t["day"] for t in trs})}


def group(trs, fn):
    g = {}
    for t in trs:
        g.setdefault(fn(t), []).append(t)
    return {k: summ(v) for k, v in sorted(g.items(), key=lambda kv: -len(kv[1]))}


def main():
    trs, span, done = [], [None, None], []
    for coin in COINS:
        if time.time() - T0 > BUDGET:
            print("budget atteint, arrêt à", coin)
            break
        h1 = fetch(coin, "1h", 5000); time.sleep(5)
        d1 = fetch(coin, "1d", 700); time.sleep(3)
        if len(h1) < 800 or len(d1) < 80:
            print(coin, "pas assez d'historique", flush=True)
            continue
        done.append(coin)
        span[0] = min(span[0] or h1[0]["t"], h1[24 * 25]["t"])
        span[1] = max(span[1] or 0, h1[-1]["t"])
        cache, busy, nsig = None, 0, 0
        for i in range(24 * 25, len(h1) - 1):
            kp, k = h1[i - 1], h1[i]
            # niveaux recalculés toutes les 4 h avec ce qui était connu (comme la projection du collecteur)
            if cache is None or (kp["t"] // H) % 4 == 0:
                c1h = h1[max(0, i - 504):i]
                c4 = trader.agg(c1h, 4)
                a4 = trader.atr(c4)[-1] if len(c4) > 20 else None
                cache = (c4, daily_upto(d1, h1, i - 1), a4)
            c4, d, a4 = cache
            if not a4 or k["t"] < busy:
                continue
            px = kp["c"]
            try:
                sg = SG.signals(pseudo_proj(c4, d, px, a4), px)
            except Exception:
                continue
            for lg, s in ((True, sg["up"]), (False, sg["dn"])):
                if not (s["trig"] and s["stop"] and s["t1"]):
                    continue
                if not ((px < s["trig"] <= k["c"]) if lg else (px > s["trig"] >= k["c"])):
                    continue
                fill = k["c"]
                risk = abs(fill - s["stop"])
                if risk <= 0 or (lg and s["stop"] >= fill) or (not lg and s["stop"] <= fill) or (lg and s["t1"] <= fill) or (not lg and s["t1"] >= fill):
                    continue
                gross, bars, out, j = follow(h1, i, lg, fill, s["stop"], s["t1"])
                if gross is None:
                    continue
                fee = FEE_RT * fill / risk
                trs.append({"c": coin, "cls": cls_of(coin), "k": s["k"], "lg": lg, "t": k["t"] + H, "day": (k["t"] + H) // D,
                            "gross": round(gross, 3), "net": round(gross - fee, 3), "fee": round(fee, 3), "out": out, "bars": bars,
                            "rr": round(abs(s["t1"] - fill) / risk, 2)})
                nsig += 1
                busy = h1[j]["t"] + H  # un seul signal suivi à la fois par actif
                break
        print(coin, len(h1), "bougies,", nsig, "signaux", f"{time.time() - T0:.0f}s", flush=True)
    NAME = {"rebond": "Rebond sur le support (long)", "cassure": "Cassure du support (short)",
            "cassure_haut": "Cassure de la résistance (long)", "rejet": "Rejet sous la résistance (short)"}
    last = sorted(trs, key=lambda t: -t["t"])[:40]
    OUT = {"at": int(time.time() * 1000), "from": span[0], "to": span[1], "coins": done, "fee_rt": FEE_RT, "max_h": MAX_BARS, "min_n": MIN_N,
           "total": summ(trs), "kind": {NAME.get(k, k): v for k, v in group(trs, lambda t: t["k"]).items()},
           "sens": group(trs, lambda t: "long" if t["lg"] else "short"), "classe": group(trs, lambda t: t["cls"]),
           "actif": group(trs, lambda t: t["c"]),
           "last": [{"c": t["c"], "t": t["t"], "k": t["k"], "out": t["out"], "r": t["gross"], "h": t["bars"]} for t in last],
           "notes": ["Même règle que « Le point » : niveaux du moteur, seuil franchi par une clôture 1 h, cible 1 et stop affichés.",
                     "Résultats en R : 1 R = l'écart entre le seuil et le stop. Aucun montant en dollars.",
                     "Frais estimés : aller-retour 0,16 % du prix (frais + glissement), convertis en R.",
                     "Bougie qui touche le stop et la cible : le stop est compté (prudence). Sans issue en 3 jours : clôture à 72 h.",
                     "Un seul signal suivi à la fois par actif. Intervalles à 95 % par tirage de jours entiers."]}
    json.dump(OUT, open("data/replay.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("rejeu :", len(trs), "signaux,", f"{time.time() - T0:.0f}s")


if __name__ == "__main__":
    main()
