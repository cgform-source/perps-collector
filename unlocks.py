"""Unlocks : comportement du prix avant et après chaque fin de blocage d'actions (onglet Agenda du dashboard).

Pour chaque unlock daté (liste publique tirée des prospectus, data/unlocks_events.json) :
- prix du perp Hyperliquid (bougies 1 jour) comparé au Nasdaq-100 (xyz:XYZ100), jours de semaine seulement ;
- 20 et 5 séances avant (jusqu'à la veille), jour J, 1, 5 et 20 séances après (depuis la veille) ;
- courbe de J-20 à J+20 en base 100 la veille ;
- pour les unlocks à venir dans les 30 jours : 20 et 5 dernières séances.
Aucune probabilité tant qu'il y a moins de 10 unlocks mesurés. Sortie : data/unlocks_study.json (aucune donnée personnelle).
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, urllib.request
from datetime import datetime, timezone

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
EV, OUT = os.path.join(D, "unlocks_events.json"), os.path.join(D, "unlocks_study.json")
BENCH = "xyz:XYZ100"
UA = {"User-Agent": "Mozilla/5.0 (perps-collector)"}
DAY = 86400000


def post(body):
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps(body).encode(), headers={**UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read())


def daily(coin, start, end):
    """Clôtures quotidiennes (UTC) en jours de semaine : liste de (AAAA-MM-JJ, clôture)."""
    d = post({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1d", "startTime": start, "endTime": end}})
    out = {}
    for k in d or []:
        t = datetime.fromtimestamp(int(k["t"]) / 1000, tz=timezone.utc)
        if t.weekday() < 5:
            out[t.strftime("%Y-%m-%d")] = float(k["c"])
    return sorted(out.items())


def pct(a, b):
    return round((b / a - 1) * 100, 2) if a and b else None


def measure(ev, S, B):
    days = [d for d, _ in S]
    c, m = dict(S), dict(B)
    later = [i for i, d in enumerate(days) if d >= ev["d"]]
    if not later or later[0] < 1:
        return None
    i = later[0]
    v = days[i - 1]                       # la veille de l'unlock
    if v not in m:
        return None
    w = {}
    for k, o in (("b20", -20), ("b5", -5)):
        j = i - 1 + o
        if j >= 0 and days[j] in m:
            w[k] = [pct(c[days[j]], c[v]), pct(m[days[j]], m[v])]
    for k, o in (("j", 0), ("a1", 1), ("a5", 5), ("a20", 20)):
        j = i + o
        if j < len(days) and days[j] in m:
            w[k] = [pct(c[v], c[days[j]]), pct(m[v], m[days[j]])]
    curve = []
    for o in range(-20, 21):
        j = i - 1 + o
        if 0 <= j < len(days) and days[j] in m:
            curve.append([o, round(c[days[j]] / c[v] * 100, 2), round(m[days[j]] / m[v] * 100, 2)])
    return {"veille": v, "win": w, "curve": curve, "done": days[i] <= days[-1] and "a20" in w}


def main():
    now = int(time.time() * 1000)
    evs = json.load(open(EV)).get("events", [])
    try:
        B = daily(BENCH, now - 420 * DAY, now)
    except Exception as e:
        print("Nasdaq-100 indisponible :", e)
        return
    cache, rows = {}, []
    for ev in evs:
        c = ev["c"]
        try:
            if c not in cache:
                cache[c] = daily(c, now - 420 * DAY, now)
                time.sleep(0.4)
            S = cache[c]
        except Exception as e:
            print(c, "indisponible :", e)
            continue
        t = int(datetime.fromisoformat(ev["d"] + "T00:00:00+00:00").timestamp() * 1000)
        r = {"c": c, "d": ev["d"], "q": ev.get("q"), "t": ev.get("t", "")}
        if t <= now:
            mz = measure(ev, S, B)
            if mz:
                r.update(mz)
                r["state"] = "past"
        elif t - now <= 30 * DAY and len(S) >= 21:
            m = dict(B)
            last = S[-1][0]
            ap = {}
            for k, n in (("s20", 20), ("s5", 5)):
                a = S[-1 - n][0] if len(S) > n else None
                if a and a in m and last in m:
                    ap[k] = [pct(dict(S)[a], S[-1][1]), pct(m[a], m[last])]
            r.update({"state": "next", "approach": ap, "asof": last})
        else:
            r["state"] = "later"
        rows.append(r)
    past = [r for r in rows if r.get("state") == "past" and r.get("win")]
    agg = {"n": len(past)}
    for k in ("b20", "b5", "j", "a5", "a20"):
        xs = [r["win"][k][0] - r["win"][k][1] for r in past if k in r["win"] and None not in r["win"][k]]
        if xs:
            agg[k] = {"n": len(xs), "moy": round(sum(xs) / len(xs), 2), "neg": sum(1 for x in xs if x < 0)}
    out = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "bench": BENCH, "events": rows, "agg": agg,
           "note": "Écarts en points de pourcentage avec le Nasdaq-100 (xyz:XYZ100). Pas de probabilité sous 10 unlocks mesurés.",
           "ref": {"src": "Field et Hanka, Journal of Finance, 2001", "n": 1948, "car3": -1.5, "vol": 40}}
    json.dump(out, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
    print("unlocks mesurés :", len(past), "· à venir :", sum(1 for r in rows if r.get("state") == "next"))


if __name__ == "__main__":
    main()
