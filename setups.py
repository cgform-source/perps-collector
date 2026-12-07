"""Setups graphiques en direct (bougies jour des perps HIP-3) : figures en formation, cassures en cours ou confirmées,
suivi en direct du résultat de chaque cassure, notification à la cassure confirmée (texte sans prix).
Règles : patterns.py (les mêmes qu'au laboratoire, data/setups_lab.json). Écrit feed.setups et data/setups_track.json."""
try:
    import jsonsain  # noqa: F401  JSON sans demi-emoji
except Exception:
    pass
import json, os, time, datetime as dt
import patterns as P

NOW = int(time.time() * 1000)
DAY = 86400000
ASSETS = ["AAPL", "AMD", "AMZN", "AVGO", "BABA", "COIN", "COST", "CRWV", "GOOGL", "HOOD", "INTC", "META", "MSFT", "MSTR", "MU", "NBIS",
          "NFLX", "NVDA", "ORCL", "PLTR", "SKHX", "SKHY", "SNDK", "SPCX", "TSLA", "ANT", "GOLD", "SILVER", "CL", "BRENTOIL", "COPPER", "NATGAS", "SP500", "XYZ100",
          "BTC", "ETH", "SOL", "HYPE", "XRP", "DOGE", "BNB", "AVAX", "LINK", "SUI"]
CRYPTO = {"BTC", "ETH", "SOL", "HYPE", "XRP", "DOGE", "BNB", "AVAX", "LINK", "SUI"}
ALL_DAYS = {"ANT", "SPCX"} | CRYPTO  # pas de fermeture de marché : week-ends gardés
FAMILY = dict({c: "crypto" for c in CRYPTO}, CL="petrole", BRENTOIL="petrole", COPPER="matieres", NATGAS="matieres", SP500="indices", XYZ100="indices")  # mesurées à part au laboratoire
FAMNAME = {"actions": "l’historique de tes actions, de l’or et de l’argent", "crypto": "l’historique des 10 cryptos suivies", "matieres": "l’historique du cuivre et du gaz naturel", "indices": "l’historique du S&P 500 et du Nasdaq 100", "petrole": "l’historique du pétrole (WTI et Brent)"}
TITLES = {"base": "cassure d’une base serrée", "pull": "rebond confirmé sur un support", "bflag": "cassure d’un drapeau haussier",
          "asc": "cassure d’un triangle ascendant", "cup": "cassure d’une tasse avec anse", "dtop": "cassure d’un double sommet",
          "desc": "cassure d’un triangle descendant", "sflag": "cassure d’un drapeau baissier"}  # sans action cotée derrière : le perp est le seul marché, week-ends compris


def jload(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def jsave(p, o):
    tmp = p + ".tmp"
    json.dump(o, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, p)


def fetch(coin):
    try:
        import trader
        return trader.candles(coin, "1d", 340)
    except Exception as e:
        print("setups: bougies", coin, type(e).__name__, str(e)[:80])
        return None


def series(cs, coin):
    bars = []
    for k in cs or []:
        t = int(k["t"])
        if coin.split(":")[-1] not in ALL_DAYS and dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc).weekday() >= 5:
            continue  # week-end : la vraie action ne cote pas (même règle qu'au laboratoire)
        bars.append([t, k["o"], k["h"], k["l"], k["c"], k.get("v") or 0])
    return bars


def main():
    F = jload("data/feed.json", None)
    if not F:
        print("setups: pas de feed")
        return
    LAB = jload("data/setups_lab.json", {})
    LK = LAB.get("kinds") or {}
    SC = jload("data/setups_cache.json", {"d1": {}, "at": {}})  # bougies jour sur 340 jours (le cache des projections n'en garde que 230)
    proj = ((F.get("proj") or {}).get("by")) or {}
    TR = jload("data/setups_track.json", {"open": {}, "done": [], "seen": {}})
    out, push = {}, []
    fetched = 0
    for a in ASSETS:
        coin = a if a in CRYPTO else "xyz:" + a
        fam = FAMILY.get(a, "actions")
        LKF = ((LAB.get("fam") or {}).get(fam) or {}).get("kinds") if fam != "actions" else LK
        LKF = LKF or {}
        cs = SC["d1"].get(coin)
        if not cs or NOW - SC["at"].get(coin, 0) > 3600000:  # une relecture complète par heure au plus
            if fetched < 45:
                got = fetch(coin)
                fetched += 1
                time.sleep(0.5)
                if got and len(got) >= 200:
                    cs = got
                    SC["d1"][coin], SC["at"][coin] = got, NOW
        if not cs or len(cs) < 200:
            continue
        last = cs[-1]
        px = float(((proj.get(coin) or {}).get("px")) or last["c"])
        bars = series(cs, coin)
        if len(bars) < 80:
            continue
        S = P.Series(bars)
        done = S.t[-1] + DAY <= NOW  # la dernière bougie gardée est-elle terminée ?
        comp = S.n - 1 if done else S.n - 2
        nxt_t = S.t[comp + 1] if comp + 1 < S.n else S.t[comp] + DAY
        T = lambda j: S.t[j] if j < S.n else nxt_t + (j - comp - 1) * DAY
        found = []
        for k in P.KINDS:
            best = None
            for b in range(comp, comp - 6, -1):  # cassure confirmée récente (clôture d'une séance au-delà du niveau)
                r = P.detect(k, S, b - 1)
                if r and P.broke(r, S.c[b]):
                    d, en = r["dir"], S.c[b]
                    risk = (en - r["inv"]) * d
                    if risk <= 0:
                        break
                    tg = en + d * 2 * risk
                    seq = S.c[b + 1:comp + 1] + [px]
                    hi = max(S.h[b + 1:comp + 1] + [px]) if d > 0 else min(S.l[b + 1:comp + 1] + [px])
                    if any((c - r["inv"]) * d < 0 for c in seq):
                        state = "annulee"
                    elif (hi - tg) * d >= 0:
                        state = "cible"
                    else:
                        state = "confirmee"
                    v20 = sum(S.v[b - 20:b]) / 20
                    best = dict(r, state=state, b=b, en=en, tg=tg, vr=round(S.v[b] / v20, 2) if v20 > 0 else None)
                    break
            if not best:
                r = P.detect(k, S, comp)
                if r:
                    best = dict(r, state="cassure" if P.broke(r, px) else "formation", b=None, en=None, tg=None, vr=None)
            if best:
                found.append(best)
        rows = []
        for r in found:
            k = r["kind"]
            lk = LKF.get(k) or {}
            vol_ok = r["vr"] is not None and r["vr"] >= 1.3
            if lk.get("ok"):
                valid, why = True, "validée"
            elif lk.get("ok_vol"):
                if r["state"] in ("confirmee", "cible", "annulee"):
                    valid = vol_ok
                    why = "validée (volume en hausse à la cassure)" if vol_ok else "à titre indicatif : volume trop faible à la cassure"
                else:
                    valid, why = None, "comptera si le volume monte à la cassure"
            else:
                valid, why = False, "à titre indicatif"
            lines = [[T(a_), round(p1, 4), T(b_), round(p2, 4), st] for a_, p1, b_, p2, st in r.get("lines", [])]
            marks = [[T(j), round(p, 4), w] for j, p, w in r.get("marks", [])]
            row = {"k": k, "name": P.KINDS[k][0], "dir": r["dir"], "state": r["state"], "lvl": round(r["lvl"], 4), "inv": round(r["inv"], 4),
                   "since": T(r["start"]), "valid": valid, "why": why, "lines": lines, "marks": marks, "info": r.get("info") or {},
                   "vol": "perp", "fam": fam,
                   "lab": {"n": lk.get("n"), "wr": lk.get("wr"), "avg": lk.get("avg"), "base": lk.get("base"), "ok": lk.get("ok"), "ok_vol": lk.get("ok_vol"),
                           "from": ((LAB.get("fam") or {}).get(fam) or {}).get("from") if fam != "actions" else LAB.get("from"),
                           "to": ((LAB.get("fam") or {}).get(fam) or {}).get("to") if fam != "actions" else LAB.get("to"), "on": FAMNAME[fam]}}
            if r.get("curve"):
                c_ = r["curve"]
                row["curve"] = [T(c_[0]), round(c_[1], 4), T(c_[2]), round(c_[3], 4), T(c_[4]), round(c_[5], 4)]
            if r.get("box"):
                bx = r["box"]
                row["box"] = [T(bx[0]), round(bx[1], 4), T(bx[2]), round(bx[3], 4)]
            if r["b"] is not None:
                row.update({"t_brk": S.t[r["b"]], "en": round(r["en"], 4), "tg": round(r["tg"], 4), "vr": r["vr"]})
                tid = coin + "|" + k + "|" + str(S.t[r["b"]])
                if tid not in TR["seen"]:
                    TR["seen"][tid] = NOW
                    TR["open"][tid] = {"c": coin, "k": k, "d": r["dir"], "t": S.t[r["b"]], "en": r["en"], "inv": r["inv"], "tg": r["tg"], "valid": bool(valid)}
                    if r["state"] == "confirmee" and valid is True:  # notification seulement pour une figure validée par le laboratoire
                        push.append({"k": "setup:" + tid, "t": NOW, "asset": a,
                                     "title": a + " : " + TITLES.get(k, "cassure d’une figure"),
                                     "body": ("Figure validée par le laboratoire." if valid else "Figure à titre indicatif : elle ne compte pas dans le verdict.") + " Ouvre le dashboard en vue Jour."})
            rows.append(row)
        order = {"confirmee": 0, "cassure": 1, "formation": 2, "cible": 3, "annulee": 4}
        rows.sort(key=lambda x: (order.get(x["state"], 9), not x["valid"]))
        if rows:
            out[coin] = rows[:3]
    # suivi en direct des cassures (même trade fictif qu'au laboratoire)
    for tid, o in list(TR["open"].items()):
        coin = o["c"]
        cs = SC["d1"].get(coin)
        if not cs:
            continue
        after = [k for k in cs if int(k["t"]) > o["t"]]
        res = None
        for k in after[:56]:
            if (o["d"] > 0 and k["l"] <= o["inv"]) or (o["d"] < 0 and k["h"] >= o["inv"]):
                res = -1.0
                break
            if (o["d"] > 0 and k["h"] >= o["tg"]) or (o["d"] < 0 and k["l"] <= o["tg"]):
                res = 2.0
                break
        if res is None and NOW - o["t"] > 56 * DAY and after:
            risk = (o["en"] - o["inv"]) * o["d"]
            res = (after[min(len(after), 56) - 1]["c"] - o["en"]) * o["d"] / risk if risk > 0 else 0.0
        if res is not None:
            fr = 0.0016 * o["en"] / max(1e-9, (o["en"] - o["inv"]) * o["d"])
            TR["done"].append(dict(o, r=round(res - fr, 3), end=NOW))
            del TR["open"][tid]
    TR["done"] = TR["done"][-400:]
    TR["seen"] = {k: v for k, v in TR["seen"].items() if NOW - v < 200 * DAY}
    live = {}
    for d in TR["done"]:
        x = live.setdefault(d["k"], {"n": 0, "w": 0, "sum": 0.0})
        x["n"] += 1
        x["w"] += 1 if d["r"] > 0 else 0
        x["sum"] += d["r"]
    for x in live.values():
        x["avg"] = round(x.pop("sum") / x["n"], 3)
    lab = {k: {"name": v.get("name"), "n": v.get("n"), "wr": v.get("wr"), "avg": v.get("avg"), "base": v.get("base"), "ok": v.get("ok"),
               "ok_vol": v.get("ok_vol"), "vol": {x: (v.get("vol") or {}).get(x) for x in ("n", "wr", "avg", "base")}} for k, v in LK.items()}
    F2 = jload("data/feed.json", None) or F
    F2["setups"] = {"at": NOW, "by": out, "lab": lab, "lab_from": LAB.get("from"), "lab_to": LAB.get("to"), "lab_rules": LAB.get("rules"),
                    "lab_valid": LAB.get("valid"), "live": live, "open": len(TR["open"]), "push": push,
                    "note": "Bougies jour du perp, week-ends retirés pour les actions (comme au laboratoire). Volume : celui du perp."}
    jsave("data/feed.json", F2)
    jsave("data/setups_track.json", TR)
    jsave("data/setups_cache.json", SC)
    print("setups:", sum(len(v) for v in out.values()), "figures sur", len(out), "actifs ;", len(push), "notification(s) ;", "suivi ouvert", len(TR["open"]))


if __name__ == "__main__":
    main()
