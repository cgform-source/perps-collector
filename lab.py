"""Laboratoire (phase 0) : mesure honnête du moteur, en mode challenger. Ne modifie RIEN du moteur en production.

Ce que ce script mesure, sur ~7 mois de bougies 1 h Hyperliquid (sans regard vers le futur) et sur le journal en direct :
  - résultat de chaque trade APRÈS FRAIS (aller-retour + glissement), avec intervalle de confiance ;
  - profils de sortie : moteur actuel (swing), journée (fermé avant la nuit, rien le week-end), scalp 4 h ;
  - long contre short, par classe d'actifs, par setup, par séance d'entrée, par volatilité ;
  - emplacement de l'entrée : sur un niveau, près d'un niveau, au milieu (idée n° 1 du brief à vérifier) ;
  - challenger « score global » (le moteur sans filtre de tendance lent) ;
  - challenger « rebond sur niveau » dans les deux sens, avec des niveaux v1 (actuels) et v2 (1 h + 4 h + jour) ;
  - témoin « entrée au milieu » (doit donner environ zéro moins les frais : vérifie que la mesure est juste).
Verdict d'un groupe : favorable si tout l'intervalle est au-dessus de 0, défavorable s'il est sous 0, sinon indéterminé.
Résultat : data/lab.json.
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, time, bisect, random, math, datetime as dt
from zoneinfo import ZoneInfo
import trader

COINS = ["BTC", "ETH", "SOL", "HYPE", "XRP", "DOGE", "BNB", "SUI", "LINK", "AVAX",
         "xyz:NVDA", "xyz:AAPL", "xyz:MSFT", "xyz:AMZN", "xyz:GOOGL", "xyz:META", "xyz:TSLA", "xyz:AMD", "xyz:PLTR",
         "xyz:COIN", "xyz:MSTR", "xyz:NFLX", "xyz:HOOD", "xyz:ORCL", "xyz:AVGO", "xyz:MU", "xyz:INTC",
         "xyz:GOLD", "xyz:SILVER", "xyz:CL", "xyz:SP500"]
STEP_H = 4
H, D = 3600000, 86400000
PAR = ZoneInfo("Europe/Paris")
NY = ZoneInfo("America/New_York")
FEE_RT = 0.0016            # aller-retour : 0,06 % de frais par côté + 0,02 % de glissement par côté (prudent)
FEE_SENS = [0.0008, 0.0016, 0.0030]
FEE_MAKER = 0.0002         # ordre limite (teneur de marché) : ~0,015 % chez Hyperliquid, arrondi à 0,02 % par côté, sans glissement
FEE_TAKER = 0.0008         # ordre au marché ou stop : 0,06 % + 0,02 % de glissement par côté
MIN_N = 30                 # sous ce nombre de trades, le verdict est « indéterminé (échantillon faible) »
T0 = time.time()
random.seed(7)


def fetch(coin, interval, n):
    end = int(time.time() * 1000)
    step = H if interval == "1h" else D
    for k in range(3):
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
            print("  retry", coin, interval, type(e).__name__)
            time.sleep(15)
    return []


import os
if os.environ.get("LAB_COINS"):  # tests locaux : liste réduite
    COINS = os.environ["LAB_COINS"].split(",")
DATA = {}
for c in COINS:
    h1 = fetch(c, "1h", 5000); time.sleep(6)
    d1 = fetch(c, "1d", 700); time.sleep(3)
    if len(h1) > 800 and len(d1) > 80:
        DATA[c] = (h1, d1)
    print(c, len(h1), len(d1), flush=True)


def cls_of(coin):
    return "crypto" if ":" not in coin else ("indice/matière" if coin.split(":")[-1] in trader.NOT_STOCK else "action")


def daily_upto(d1, h1, i):
    now = h1[i]["t"] + H
    day0 = (now - 1) // D * D
    ts = [k["t"] for k in d1]
    j = bisect.bisect_left(ts, day0)
    hs = [k for k in h1[max(0, i - 30):i + 1] if k["t"] >= day0]
    out = d1[max(0, j - 240):j]
    if hs:
        out = out + [{"t": day0, "o": hs[0]["o"], "h": max(k["h"] for k in hs), "l": min(k["l"] for k in hs), "c": hs[-1]["c"], "v": sum(k["v"] for k in hs)}]
    return out


def bench_at(coin, t):
    if coin not in DATA:
        return None
    h1, d1 = DATA[coin]
    ts = [k["t"] for k in h1]
    i = bisect.bisect_right(ts, t - H) - 1
    if i < 0:
        return None
    cl = [k["c"] for k in daily_upto(d1, h1, i)]
    if len(cl) < 55:
        return None
    e50 = trader.ema(cl, 50)[-1]
    e200 = trader.ema(cl, 200)[-1] if len(cl) >= 200 else None
    px = cl[-1]
    tr_ = 1 if px > e50 and (e200 is None or e50 > e200) else -1 if px < e50 and (e200 is None or e50 < e200) else 0
    return tr_, ((cl[-1] / cl[-21] - 1) * 100 if len(cl) > 21 else None)


# ---------------------------------------------------------------- niveaux v2 : 1 h + 4 h + jour, réactions comptées
def levels_v2(h1w, c4, c1d, px, a4):
    pts = ([(p, 1.0) for _, _, p in trader.swings(h1w[-400:], 3)] + [(p, 1.5) for _, _, p in trader.swings(c4[-180:], 2)]
           + [(p, 2.0) for _, _, p in trader.swings(c1d[-150:], 2)])
    pts.sort()
    tol = max(a4 * 0.35, px * 0.0015)
    cl = []
    for p, w in pts:
        if cl and p - cl[-1]["v"] / cl[-1]["w"] <= tol:
            cl[-1]["v"] += p * w; cl[-1]["w"] += w; cl[-1]["n"] += 1
        else:
            cl.append({"v": p * w, "w": w, "n": 1})
    lv = [{"p": z["v"] / z["w"], "s": z["w"], "n": z["n"]} for z in cl if z["n"] >= 3 or z["w"] >= 3]
    sup = sorted([z for z in lv if z["p"] < px], key=lambda z: -z["p"])[:3]
    res = sorted([z for z in lv if z["p"] > px], key=lambda z: z["p"])[:3]
    return sup, res


# ---------------------------------------------------------------- outils de mesure
def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]


def boot_ci(trs, key="net", B=800):
    """Intervalle à 95 % de la moyenne, en tirant des JOURS entiers (les trades d'un même jour sont liés entre eux)."""
    if len(trs) < 5:
        return None
    days = {}
    for t in trs:
        days.setdefault(t["day"], []).append(t[key])
    blocks = list(days.values())
    if len(blocks) < 3:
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


def summ(trs, key="net"):
    n = len(trs)
    if not n:
        return {"n": 0}
    w = sum(1 for t in trs if t["gross"] > 0)
    m = sum(t[key] for t in trs) / n
    ci = boot_ci(trs, key)
    if n < MIN_N or ci is None:
        verdict = "indéterminé (échantillon faible)"
    elif ci[0] > 0:
        verdict = "favorable"
    elif ci[1] < 0:
        verdict = "défavorable"
    else:
        verdict = "indéterminé"
    hold = sorted(t["hold"] for t in trs if t.get("hold") is not None)
    return {"n": n, "days": len({t["day"] for t in trs}), "win": w, "wr": round(w / n, 3), "wr_ci": wilson(w, n),
            "gross": round(sum(t["gross"] for t in trs) / n, 3), "net": round(m, 3), "net_ci": ci, "verdict": verdict,
            "fee": round(sum(t["fee"] for t in trs) / n, 3), "hold_med_h": hold[len(hold) // 2] if hold else None}


def group(trs, fn):
    g = {}
    for t in trs:
        k = fn(t)
        if k is not None:
            g.setdefault(k, []).append(t)
    return {k: summ(v) for k, v in sorted(g.items(), key=lambda kv: -len(kv[1]))}


def session(coin, t):
    if ":" in coin and cls_of(coin) == "action" or coin == "xyz:SP500":
        d = dt.datetime.fromtimestamp(t / 1000, NY)
        if d.weekday() >= 5:
            return "bourse fermée (week-end)"
        m = d.hour * 60 + d.minute
        return ("pré-ouverture" if 240 <= m < 570 else "ouverture (1re heure et demie)" if 570 <= m < 660 else
                "séance" if 660 <= m < 960 else "après clôture" if 960 <= m < 1200 else "bourse fermée (nuit)")
    d = dt.datetime.fromtimestamp(t / 1000, PAR)
    if d.weekday() >= 5:
        return "week-end"
    return "nuit (22 h-8 h)" if d.hour >= 22 or d.hour < 8 else "matin (8 h-15 h 30)" if d.hour * 60 + d.minute < 930 else "après-midi US (15 h 30-22 h)"


def day_close_ms(t):
    """22 h à Paris le jour de t (fermeture avant la nuit). None si week-end ou entrée après 20 h."""
    d = dt.datetime.fromtimestamp(t / 1000, PAR)
    if d.weekday() >= 5 or d.hour >= 20:
        return None
    return int(d.replace(hour=22, minute=0, second=0, microsecond=0).timestamp() * 1000)


def simulate(h1, i0, lg, fill, sl, tp1, tp2=None, t_end=None, partial=False, max_bars=None, on_close=False):
    """Suit un trade à partir de la bougie i0 (celle de l'entrée : seul le stop compte dessus).
    Bougie qui touche stop et cible : le stop est compté (prudence). Retourne (R brut, heures de détention, issue)."""
    risk = abs(fill - sl) or 1e-12
    sgn = 1 if lg else -1
    half_done = False
    stop = sl
    k0 = h1[i0]
    if not on_close and ((k0["l"] <= stop) if lg else (k0["h"] >= stop)):
        return -1.0, 1, "stop"
    bars = 0
    for j in range(i0 + 1, len(h1)):
        k = h1[j]
        bars += 1
        if t_end is not None and k["t"] + H > t_end:
            px = h1[j - 1]["c"]
            r = sgn * (px - fill) / risk
            return (0.5 + 0.5 * r if half_done else r), (h1[j - 1]["t"] + H - k0["t"]) / H, "clôture du soir"
        hit_sl = (k["l"] <= stop) if lg else (k["h"] >= stop)
        if hit_sl:
            r_sl = sgn * (stop - fill) / risk
            return ((0.5 + 0.5 * r_sl) if half_done else r_sl), (k["t"] + H - k0["t"]) / H, "stop"
        if partial and not half_done and ((k["h"] >= fill + risk) if lg else (k["l"] <= fill - risk)):
            half_done = True
            stop = fill  # stop remonté au prix d'entrée
            if ((k["h"] >= tp2) if lg else (k["l"] <= tp2)):
                return 0.5 + 0.5 * sgn * (tp2 - fill) / risk, (k["t"] + H - k0["t"]) / H, "cible 2"
            continue
        tgt = tp2 if partial else tp1
        if (k["h"] >= tgt) if lg else (k["l"] <= tgt):
            r = sgn * (tgt - fill) / risk
            return ((0.5 + 0.5 * r) if partial else r), (k["t"] + H - k0["t"]) / H, "cible"
        if max_bars and bars >= max_bars:
            r = sgn * (k["c"] - fill) / risk
            return ((0.5 + 0.5 * r) if half_done else r), (k["t"] + H - k0["t"]) / H, "fin du délai"
    return None, None, None


def mk(coin, lg, fill, sl, t_fill, gross, hold, extra):
    fee = FEE_RT * fill / (abs(fill - sl) or 1e-12)
    d = {"coin": coin, "cls": cls_of(coin), "side": "long" if lg else "short", "t": t_fill,
         "day": dt.datetime.fromtimestamp(t_fill / 1000, PAR).strftime("%Y-%m-%d"), "gross": round(gross, 3),
         "fee": round(fee, 3), "net": round(gross - fee, 3), "hold": round(hold, 1) if hold is not None else None,
         "sess": session(coin, t_fill), "stop_pct": round(abs(fill - sl) / fill * 100, 2)}
    d.update(extra)
    return d


def vol_of(t):
    """Régime de volatilité au moment de l'entrée (distance du stop en % du prix, seuils par classe) : trade comparable plus strict (A6)."""
    th = {"action": (1.2, 2.5), "crypto": (2.0, 4.0)}.get(t.get("cls"), (0.8, 1.6))
    x = t.get("stop_pct") or 0
    return t.get("cls", "?") + " · " + ("calme" if x < th[0] else "normale" if x < th[1] else "agitée")


def profiles_for(h1, i0, lg, fill, sl, tp, t_fill):
    """Mêmes entrée et stop que le moteur, sorties différentes."""
    risk = abs(fill - sl)
    s = 1 if lg else -1
    out = {}
    ce = day_close_ms(t_fill)
    if ce:
        for name, k in (("journée, cible 1 R", 1.0), ("journée, cible 1,5 R", 1.5)):
            r, hld, _ = simulate(h1, i0, lg, fill, sl, fill + s * k * risk, t_end=ce)
            if r is not None:
                out[name] = (r, hld)
        r, hld, _ = simulate(h1, i0, lg, fill, sl, None, fill + s * 2 * risk, t_end=ce, partial=True)
        if r is not None:
            out["journée, moitié à 1 R puis 2 R"] = (r, hld)
    r, hld, _ = simulate(h1, i0, lg, fill, sl, fill + s * risk, max_bars=4)
    if r is not None:
        out["scalp 4 h, cible 1 R"] = (r, hld)
    return out


# ---------------------------------------------------------------- 1) moteur rejoué (réglages en direct) + challenger « score global »
try:
    BT = json.load(open("data/backtest.json"))
except Exception:
    BT = {}
chosen = ((BT.get("variants") or {}).get(BT.get("chosen") or "") or {}).get("par") or {}
BASE_PAR = dict(trader.PARAM)
ENGINES = {"moteur actuel": {**BASE_PAR, **chosen},
           "challenger : score global (sans filtre de tendance lent)": {**BASE_PAR, **chosen, "mr": 0, "rej": 0}}

RES = {}
FAN_OUT = {}
for ename, par in ENGINES.items():
    FAN = {}
    trader.PARAM.clear(); trader.PARAM.update(par)
    trades, prof = [], {}
    for coin, (h1, d1) in DATA.items():
        crypto = ":" not in coin
        cls = cls_of(coin)
        ts1 = [k["t"] for k in h1]
        op = None
        recs = []
        for i in range(24 * 25, len(h1) - 1):
            if (h1[i]["t"] // H) % STEP_H:
                continue
            now = h1[i]["t"] + H + 5 * 60000
            c1h = h1[max(0, i - 503):i + 1]
            d = daily_upto(d1, h1, i)
            b = bench_at("BTC" if crypto else "xyz:SP500", now) if coin not in ("BTC", "xyz:SP500") else None
            bench = (b[0], "le bitcoin" if crypto else "le S&P 500", b[1]) if b else None
            a = trader.analyze(coin, c1h, d, {}, bench, {"crypto": crypto})
            if not a:
                continue
            op, fin = trader.track(op, a, c1h, now, coin, cls)
            recs += fin
            if op and op.get("t0") == now and "_loc" not in op:
                a4 = a["atr4h"]
                c4 = trader.agg(c1h, 4)
                s2, r2 = levels_v2(c1h, c4, d, a["px"], a4)
                op["_loc"] = {"a4": a4, "px": a["px"], "z1": (a.get("sup") or []) + (a.get("res") or []),
                              "z2": [z["p"] for z in s2 + r2], "vol": a4 / a["px"] if a["px"] else None}
        for r in recs:
            if r.get("status") not in ("stop", "cible1", "cible2", "expirée") or not r.get("fill") or not r.get("fill_t"):
                continue
            lg = r["bias"] == "long"
            i0 = bisect.bisect_left(ts1, r["fill_t"])
            if i0 >= len(h1):
                continue
            loc = r.get("_loc") or {}
            a4 = loc.get("a4") or r.get("atr") or 0
            fill = r["fill"]

            def dist1():
                ds = []
                for z in loc.get("z1") or []:
                    lo, hi = (z[0], z[1]) if isinstance(z, (list, tuple)) and len(z) >= 2 else (z, z)
                    ds.append(0 if lo <= fill <= hi else min(abs(fill - lo), abs(fill - hi)))
                return min(ds) / a4 if ds and a4 else None

            d1_ = dist1()
            d2_ = (min(abs(fill - p) for p in loc["z2"]) / a4) if loc.get("z2") and a4 else None
            place = lambda dd: None if dd is None else "sur un niveau" if dd <= 0.35 else "près d'un niveau" if dd <= 1.0 else "au milieu"
            ex = {"setup": r.get("setup"), "conf": r.get("conf"), "loc1": place(d1_), "loc2": place(d2_), "vol": loc.get("vol")}
            hold = (r["end"] - r["fill_t"]) / H if r.get("end") else None
            out_ = "cible" if str(r.get("status", "")).startswith("cible") else "stop" if r.get("status") == "stop" else "autre"
            trades.append(mk(coin, lg, fill, r["sl"], r["fill_t"], r.get("r", 0), hold, dict(ex, out=out_)))
            # stops élargis : mêmes entrée et 1re cible, stop reculé de 0,5 ou 1 ATR 4 h, même horizon (R mesuré sur le nouveau risque)
            tp_ = (r.get("tp") or [None])[0]
            if tp_ is not None and a4:
                for wn, wk in (("stop élargi +0,5 ATR 4 h", 0.5), ("stop élargi +1 ATR 4 h", 1.0)):
                    slw = r["sl"] - wk * a4 if lg else r["sl"] + wk * a4
                    rr, hld, oc = simulate(h1, i0, lg, fill, slw, tp_, max_bars=int(r.get("hz") or 96))
                    if rr is not None:
                        prof.setdefault(wn, []).append(mk(coin, lg, fill, slw, r["fill_t"], rr, hld, dict(ex, out="cible" if oc == "cible" else "stop" if oc == "stop" else "autre")))
            # éventail : issue à 1 h, à 22 h (Paris) et à 3 jours, cible 1 R contre stop du moteur
            risk_ = abs(fill - r["sl"]) or 1e-12
            t1r = fill + (risk_ if lg else -risk_)
            for hn, kw in (("1 h", {"max_bars": 1}), ("fin de journée", {"t_end": day_close_ms(r["fill_t"])}), ("3 jours", {"max_bars": 72})):
                if "t_end" in kw and not kw["t_end"]:
                    continue
                _, _, oc = simulate(h1, i0, lg, fill, r["sl"], t1r, **kw)
                if oc:
                    FAN.setdefault(r.get("setup") or "?", {}).setdefault(hn, []).append("cible" if oc == "cible" else "stop" if oc == "stop" else "rien")
            for pn, (rr, hld) in profiles_for(h1, i0, lg, fill, r["sl"], r.get("tp"), r["fill_t"]).items():
                prof.setdefault(pn, []).append(mk(coin, lg, fill, r["sl"], r["fill_t"], rr, hld, ex))
    # volatilité : tiers par actif (calme / normale / agitée)
    for L in [trades] + list(prof.values()):
        byc = {}
        for t in L:
            if t.get("vol"):
                byc.setdefault(t["coin"], []).append(t["vol"])
        for t in L:
            v = byc.get(t["coin"])
            if t.get("vol") and v and len(v) >= 6:
                s = sorted(v)
                t["volr"] = "calme" if t["vol"] <= s[len(s) // 3] else "agitée" if t["vol"] > s[2 * len(s) // 3] else "normale"
    allp = {"moteur (sorties actuelles, swing)": trades, **prof}
    RES[ename] = {
        "profils": {pn: summ(L) for pn, L in allp.items()},
        "frais": {**{f"{fr * 100:.2f} % aller-retour": summ([dict(t, net=round(t["gross"] - fr * t["fee"] / FEE_RT, 3)) for t in trades]) for fr in FEE_SENS},
                  "ordres limites (entrée et cible en limite, stop au marché)": summ([dict(t, net=round(t["gross"] - (FEE_MAKER + (FEE_MAKER if t.get("out") == "cible" else FEE_TAKER)) * t["fee"] / FEE_RT, 3)) for t in trades])},
        "limites_par_profil": {pn: summ([dict(t, net=round(t["gross"] - (FEE_MAKER + (FEE_MAKER if t.get("out") == "cible" else FEE_TAKER)) * t["fee"] / FEE_RT, 3)) for t in L])
                               for pn, L in allp.items() if L and "out" in L[0]},
        "par_profil": {pn: {"sens": group(L, lambda t: t["side"]), "classe": group(L, lambda t: t["cls"]),
                            "classe_sens": group(L, lambda t: f'{t["cls"]} · {t["side"]}'),
                            "setup": group(L, lambda t: t.get("setup")), "seance": group(L, lambda t: t["sess"]), "volatilite_classe": group(L, vol_of),
                            "volatilite": group(L, lambda t: t.get("volr")),
                            "emplacement_v1": group(L, lambda t: t.get("loc1")), "emplacement_v2": group(L, lambda t: t.get("loc2")),
                            "actif": group(L, lambda t: t["coin"])}
                       for pn, L in allp.items()},
    }
    print(ename, RES[ename]["profils"]["moteur (sorties actuelles, swing)"], f"{time.time() - T0:.0f}s", flush=True)
    if ename == "moteur actuel":
        for st_, H_ in FAN.items():
            FAN_OUT[st_] = {}
            for hn, L in H_.items():
                n = len(L)
                FAN_OUT[st_][hn] = {"n": n, **{k: {"p": round(L.count(k) / n, 3), "ci": wilson(L.count(k), n)} for k in ("cible", "stop", "rien")}} if n else {"n": 0}
trader.PARAM.clear(); trader.PARAM.update(BASE_PAR)


# ---------------------------------------------------------------- 2) challenger « rebond sur niveau » (long ET short) + témoin « milieu »
def level_strategy(which):
    trs = {"journée, cible 1 R": [], "journée, cible 1,5 R": [], "2 jours, niveau suivant": [],
           "limite sur le niveau, journée 1 R": [], "limite sur le niveau, journée 1,5 R": [], "limite sur le niveau, 2 jours niveau suivant": []}
    ctrl = []
    for coin, (h1, d1) in DATA.items():
        busy_until = 0
        busy2 = 0
        cache = (None, None, None)
        for i in range(24 * 25, len(h1) - 2):
            k, kp = h1[i], h1[i - 1]
            if k["t"] < busy_until:
                continue
            if cache[0] is None or (k["t"] // H) % 4 == 0:
                c1h = h1[max(0, i - 503):i + 1]
                c4 = trader.agg(c1h, 4)
                d = daily_upto(d1, h1, i)
                a4 = trader.atr(c4)[-1] if len(c4) > 20 else None
                if not a4:
                    continue
                if which == "v1":
                    s_, r_ = trader.levels(c4, d, k["c"], a4)
                else:
                    s_, r_ = levels_v2(c1h, c4, d, k["c"], a4)
                cache = (s_, r_, a4)
            s_, r_, a4 = cache
            if not a4:
                continue
            px = k["c"]
            ent = None
            sp = [z["p"] for z in s_ or [] if z["p"] < px]
            rp = [z["p"] for z in r_ or [] if z["p"] > px]
            S = max(sp) if sp else None
            R = min(rp) if rp else None
            if S and k["l"] <= S + 0.15 * a4 and px > S and kp["c"] > S + 0.3 * a4 and px > k["o"]:
                ent = (True, px, S - 0.5 * a4, R)
            elif R and k["h"] >= R - 0.15 * a4 and px < R and kp["c"] < R - 0.3 * a4 and px < k["o"]:
                ent = (False, px, R + 0.5 * a4, S)
            if k["t"] >= busy2:
                lim = None
                Rp = min([z["p"] for z in r_ or [] if z["p"] > kp["c"]] or [None]) if r_ else None
                Sp = max([z["p"] for z in s_ or [] if z["p"] < kp["c"]] or [None]) if s_ else None
                if Rp and kp["c"] < Rp - 0.3 * a4 and k["h"] >= Rp:
                    lim = (False, Rp, Rp + 0.5 * a4, Sp)
                elif Sp and kp["c"] > Sp + 0.3 * a4 and k["l"] <= Sp:
                    lim = (True, Sp, Sp - 0.5 * a4, Rp)
                if lim:
                    lg2, f2, sl2, nx2 = lim
                    rk2 = abs(f2 - sl2)
                    s2 = 1 if lg2 else -1
                    ex2 = {"setup": "limite sur " + ("support" if lg2 else "résistance")}
                    ce2 = day_close_ms(k["t"])
                    outs = []
                    if ce2:
                        for name, kk in (("limite sur le niveau, journée 1 R", 1.0), ("limite sur le niveau, journée 1,5 R", 1.5)):
                            outs.append((name, simulate(h1, i, lg2, f2, sl2, f2 + s2 * kk * rk2, t_end=ce2)))
                    tg2 = nx2 if nx2 and (nx2 - f2) * s2 >= 1.0 * rk2 else f2 + s2 * 2 * rk2
                    outs.append(("limite sur le niveau, 2 jours niveau suivant", simulate(h1, i, lg2, f2, sl2, tg2, max_bars=48)))
                    for name, (r2, h2, oc2) in outs:
                        if r2 is None:
                            continue
                        t_ = mk(coin, lg2, f2, sl2, k["t"], r2, h2, dict(ex2, out="cible" if oc2 == "cible" else "stop" if oc2 == "stop" else "autre"))
                        t_["net"] = round(t_["gross"] - (FEE_MAKER + (FEE_MAKER if t_["out"] == "cible" else FEE_TAKER)) * t_["fee"] / FEE_RT, 3)
                        trs[name].append(t_)
                    busy2 = k["t"] + 6 * H
            near = min([abs(px - p) for p in sp + rp] or [9e9]) / a4
            if ent is None and near > 1.0 and i % 12 == 0:  # témoin : entrées au milieu, dans les deux sens, même taille de stop
                for lg in (True, False):
                    sl = px - 0.9 * a4 if lg else px + 0.9 * a4
                    ce = day_close_ms(k["t"] + H)
                    if ce:
                        r, hld, _ = simulate(h1, i, lg, px, sl, px + (1 if lg else -1) * abs(px - sl), t_end=ce, on_close=True)
                        if r is not None:
                            ctrl.append(mk(coin, lg, px, sl, k["t"], r, hld, {}))
                continue
            if ent is None:
                continue
            lg, fill, sl, nxt = ent
            risk = abs(fill - sl)
            s = 1 if lg else -1
            ce = day_close_ms(k["t"] + H)
            ex = {"setup": "rebond " + ("support" if lg else "résistance")}
            if ce:
                for name, kk in (("journée, cible 1 R", 1.0), ("journée, cible 1,5 R", 1.5)):
                    r, hld, _ = simulate(h1, i, lg, fill, sl, fill + s * kk * risk, t_end=ce, on_close=True)
                    if r is not None:
                        trs[name].append(mk(coin, lg, fill, sl, k["t"], r, hld, ex))
            tgt = nxt if nxt and (nxt - fill) * s >= 1.0 * risk else fill + s * 2 * risk
            r, hld, _ = simulate(h1, i, lg, fill, sl, tgt, max_bars=48, on_close=True)
            if r is not None:
                trs["2 jours, niveau suivant"].append(mk(coin, lg, fill, sl, k["t"], r, hld, ex))
            busy_until = k["t"] + 6 * H
    out = {pn: {"total": summ(L), "sens": group(L, lambda t: t["side"]), "classe_sens": group(L, lambda t: f'{t["cls"]} · {t["side"]}'),
                "seance": group(L, lambda t: t["sess"]), "volatilite_classe": group(L, vol_of)} for pn, L in trs.items()}
    return out, ctrl


LEV = {}
CTRL = None
for which in ("v1", "v2"):
    LEV[which], ctrl = level_strategy(which)
    if which == "v2":
        CTRL = {"total": summ(ctrl), "sens": group(ctrl, lambda t: t["side"])}
    print("niveaux", which, {k: v["total"] for k, v in LEV[which].items()}, f"{time.time() - T0:.0f}s", flush=True)


# ---------------------------------------------------------------- 3) journal en direct (positions fictives réelles), après frais
LIVE = []
for m in ("2026-11", "2026-12", "2027-01", "2027-02"):
    try:
        LIVE += json.load(open(f"data/proj/{m}.json"))
    except Exception:
        pass
lt = []
for r in LIVE:
    if r.get("status") in ("stop", "cible1", "cible2", "expirée") and r.get("fill") and r.get("sl") and (r.get("fill_t") or r.get("t0")):
        lt.append(mk(r["coin"], r.get("bias") == "long", r["fill"], r["sl"], r.get("fill_t") or r.get("t0"), r.get("r", 0),
                     ((r.get("end") or 0) - (r.get("fill_t") or r.get("t0"))) / H if r.get("end") else None,
                     {"setup": r.get("setup"), "edge": r.get("edge"), "v": r.get("v")}))
LIVE_ST = {"total": summ(lt), "sens": group(lt, lambda t: t["side"]), "setup": group(lt, lambda t: t.get("setup")),
           "classe": group(lt, lambda t: t["cls"]),
           "déconseillé au départ": group(lt, lambda t: None if t.get("edge") is None else ("déconseillé (gain moyen annoncé < 0)" if t["edge"] < 0 else "conseillé"))}

span = [min(v[0][0]["t"] for v in DATA.values()), max(v[0][-1]["t"] for v in DATA.values())] if DATA else [0, 0]
OUT = {"at": int(time.time() * 1000), "from": span[0], "to": span[1], "coins": list(DATA), "step_h": STEP_H, "fee_rt": FEE_RT,
       "min_n": MIN_N, "engines": RES, "fan": FAN_OUT, "fee_limit": {"maker": FEE_MAKER, "taker": FEE_TAKER}, "levels": LEV, "control_middle": CTRL, "live": LIVE_ST,
       "notes": ["Résultats en R (1 R = la perte si le stop est touché).", "Frais : aller-retour 0,16 % du montant (0,06 % par côté + 0,02 % de glissement), convertis en R.",
                 "Intervalles à 95 % par tirage de jours entiers (les trades d'un même jour sont liés).",
                 "Profil journée : sortie au plus tard à 22 h (Paris), pas d'entrée après 20 h ni le week-end.",
                 "Bougie qui touche le stop et la cible : le stop est compté (prudence).",
                 "Ordres limites : entrée et cible à 0,02 % par côté sans glissement, stop au marché (0,08 %) ; suppose l'ordre exécuté dès que le prix touche.",
                 "Éventail : part des cas où la cible à 1 R, le stop ou rien n'est touché avant l'horizon (1 h, 22 h, 3 jours)."]}
json.dump(OUT, open("data/lab.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("fini", f"{time.time() - T0:.0f}s")
