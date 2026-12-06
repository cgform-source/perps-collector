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
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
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


SER, EVS, LASTEV = {}, [], {}


# ------------------------------------------------------------------ recherche de réglages (honnête)
FEE_IN, FEE_TP, FEE_SL = 0.0008, 0.0002, 0.0008   # entrée au marché ; cible en ordre limite ; stop au marché (frais + glissement)
TGT = {"t1": "cible 1 actuelle", "t2": "cible 2 (niveau suivant)", "r1": "cible à 1 fois le risque", "r15": "cible à 1,5 fois le risque",
       "r2": "cible à 2 fois le risque", "lv": "niveau à au moins 1 fois le risque"}
STP = {0: "stop actuel", 0.5: "stop élargi de 0,5 ATR 4 h", 1.0: "stop élargi de 1 ATR 4 h"}
HZB = {24: "sortie au plus tard après 24 h", 72: "sortie au plus tard après 3 jours"}
FIL = {"tous": "tous les signaux", "tend": "seulement dans le sens de la tendance journalière", "risq": "seulement si le stop est à au moins 0,5 % du prix",
       "tend+risq": "tendance journalière et stop à au moins 0,5 %"}
TYP = {"tous": "4 types", "mr": "rebond et rejet seulement", "bk": "cassures seulement"}


def sim_one(h, l, c, lg, fill, sl, tg, nb):
    import numpy as np
    risk = abs(fill - sl)
    if risk <= 0 or len(c) < nb:
        return None
    hh, ll = h[:nb], l[:nb]
    hs = (ll <= sl) if lg else (hh >= sl)
    ht = (hh >= tg) if lg else (ll <= tg)
    i_s = int(np.argmax(hs)) if hs.any() else 10 ** 6
    i_t = int(np.argmax(ht)) if ht.any() else 10 ** 6
    sg = 1 if lg else -1
    if i_s <= i_t and i_s < 10 ** 6:
        g, fee, out, b = -1.0, FEE_IN + FEE_SL, "stop", i_s + 1
    elif i_t < 10 ** 6:
        g, fee, out, b = sg * (tg - fill) / risk, FEE_IN + FEE_TP, "cible", i_t + 1
    else:
        g, fee, out, b = sg * (c[nb - 1] - fill) / risk, FEE_IN + FEE_SL, "délai", nb
    fr = fee * fill / risk
    return g, g - fr, out, b


def search(span):
    """Cherche des réglages qui gagnent, sans se mentir : chaque réglage est choisi sur les 70 % les plus anciens de la période,
    puis jugé seulement sur les 30 % les plus récents, qu'il n'a jamais vus. Plus on essaie de réglages, plus l'un d'eux gagne par
    hasard sur le passé : seul le résultat sur la partie jamais vue compte."""
    import numpy as np
    if not EVS:
        return {"err": "aucun signal"}
    t_cut = span[0] + 0.7 * (span[1] - span[0])
    A = {c: (np.array([x["h"] for x in h1]), np.array([x["l"] for x in h1]), np.array([x["c"] for x in h1])) for c, h1 in SER.items()}
    res = {}  # (stop, cible, horizon) -> liste par événement
    for e in EVS:
        H_, L_, C_ = A[e["c"]]
        i = e["i"]
        h, l, c = H_[i + 1:i + 73], L_[i + 1:i + 73], C_[i + 1:i + 73]
        sg = 1 if e["lg"] else -1
        for dst in STP:
            sl = e["stop"] - sg * dst * e["a4"]
            rk = abs(e["fill"] - sl)
            for tk in TGT:
                if tk == "t1":
                    tg = e["t1"]
                elif tk == "t2":
                    tg = e["t2"] if e["t2"] is not None else e["t1"]
                elif tk in ("r1", "r15", "r2"):
                    tg = e["fill"] + sg * {"r1": 1, "r15": 1.5, "r2": 2}[tk] * rk
                else:
                    tg = next((x for x in (e["t1"], e["t2"]) if x is not None and sg * (x - e["fill"]) >= rk), e["fill"] + sg * 1.5 * rk)
                if sg * (tg - e["fill"]) <= 0:
                    continue
                for nb in HZB:
                    r = sim_one(h, l, c, e["lg"], e["fill"], sl, tg, nb)
                    if r:
                        res.setdefault((dst, tk, nb), []).append((e, r, rk / e["fill"]))
    fil = {"tous": lambda e, rp: True, "tend": lambda e, rp: e["tr"] == (1 if e["lg"] else -1),
           "risq": lambda e, rp: rp >= 0.005, "tend+risq": lambda e, rp: e["tr"] == (1 if e["lg"] else -1) and rp >= 0.005}
    typ = {"tous": lambda k: True, "mr": lambda k: k in ("rebond", "rejet"), "bk": lambda k: k in ("cassure", "cassure_haut")}
    rows = []
    for (dst, tk, nb), L in res.items():
        for fk, ff in fil.items():
            for yk, yf in typ.items():
                sel = [(e, r) for e, r, rp in L if ff(e, rp) and yf(e["k"])]
                tr_ = [{"net": r[1], "gross": r[0], "out": r[2], "bars": r[3], "day": e["t"] // D, "c": e["c"], "cls": e["cls"], "k": e["k"], "lg": e["lg"], "fee": r[0] - r[1], "rr": 0}
                       for e, r in sel if e["t"] < t_cut]
                te_ = [{"net": r[1], "gross": r[0], "out": r[2], "bars": r[3], "day": e["t"] // D, "c": e["c"], "cls": e["cls"], "k": e["k"], "lg": e["lg"], "fee": r[0] - r[1], "rr": 0}
                       for e, r in sel if e["t"] >= t_cut]
                if len(tr_) < 150:
                    continue
                rows.append({"id": f"{dst}|{tk}|{nb}|{fk}|{yk}", "lab": [STP[dst], TGT[tk], HZB[nb], FIL[fk], TYP[yk]],
                             "train": tr_, "test": te_, "m_tr": sum(x["net"] for x in tr_) / len(tr_)})
    rows.sort(key=lambda r: -r["m_tr"])
    seen, uniq = set(), []
    for r in rows:  # réglages qui donnent exactement les mêmes trades : un seul gardé
        sig = (len(r["train"]), round(r["m_tr"], 6), len(r["test"]), round(sum(x["net"] for x in r["test"]), 6))
        if sig not in seen:
            seen.add(sig)
            uniq.append(r)
    top = uniq[:12]
    out = []
    for r in top:
        a, b = summ(r["train"]), summ(r["test"])
        out.append({"id": r["id"], "lab": r["lab"], "train": {k: a.get(k) for k in ("n", "net", "net_ci", "cible", "stop", "delai")},
                    "test": {k: b.get(k) for k in ("n", "net", "net_ci", "verdict", "cible", "stop", "delai", "hold_med_h", "days")}})
    best = top[0] if top else None
    detail = None
    if best and best["test"]:
        detail = {"classe": group(best["test"], lambda t: t["cls"]), "sens": group(best["test"], lambda t: "long" if t["lg"] else "short"),
                  "type": group(best["test"], lambda t: t["k"])}
    ok = [o for o in out if (o["test"].get("net_ci") or [0])[0] > 0 and (o["test"].get("n") or 0) >= MIN_N]
    base = next((r for r in rows if r["id"] == "0|t1|72|tous|tous"), None)
    return {"tested": len(rows), "cut": int(t_cut), "fees": {"entree": FEE_IN, "cible": FEE_TP, "stop": FEE_SL},
            "base": {"train": summ(base["train"]), "test": summ(base["test"])} if base else None,
            "top": out, "detail": detail, "favorable": [o["id"] for o in ok],
            "note": "Réglages classés sur les 70 % les plus anciens de la période, puis jugés sur les 30 % les plus récents (jamais vus). "
                    "Avec autant d'essais, un réglage peut gagner par hasard sur le passé : seul le résultat sur la partie jamais vue compte, "
                    "et un réglage n'est retenu que si toute sa marge d'erreur y est au-dessus de 0. Mesure seulement, rien n'est changé en production."}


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
        SER[coin] = h1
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
                dd = daily_upto(d1, h1, i - 1)
                cl = [x["c"] for x in dd]
                tr = 0
                if len(cl) > 60:
                    e50 = trader.ema(cl, 50)
                    tr = 1 if cl[-1] > e50[-1] and e50[-1] > e50[-6] else -1 if cl[-1] < e50[-1] and e50[-1] < e50[-6] else 0
                cache = (c4, dd, a4, tr)
            c4, d, a4, tr = cache
            if not a4:
                continue
            free = k["t"] >= busy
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
                key = (coin, lg)
                if i - LASTEV.get(key, -99) >= 4:  # recherche de réglages : un déclenchement par sens et par 4 h
                    LASTEV[key] = i
                    EVS.append({"c": coin, "i": i, "lg": lg, "fill": fill, "stop": s["stop"], "t1": s["t1"], "t2": s.get("t2"), "a4": a4,
                                "tr": tr, "k": s["k"], "t": k["t"] + H, "cls": cls_of(coin)})
                if not free:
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
    try:
        OUT["search"] = search(span)
    except Exception as ex:
        OUT["search"] = {"err": f"{type(ex).__name__}: {ex}"[:160]}
    json.dump(OUT, open("data/replay.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("rejeu :", len(trs), "signaux,", f"{time.time() - T0:.0f}s")


if __name__ == "__main__":
    main()
