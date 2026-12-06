"""Écart du week-end : le perp action qui cote pendant le week-end annonce-t-il l'ouverture du lundi ?

Test honnête sur tout l'historique horaire des perps actions Hyperliquid (dex xyz) :
- F = prix du perp à la clôture de Wall Street le vendredi (16 h à New York),
- S = prix du perp le lundi à 9 h à New York (30 min avant l'ouverture),
- O = prix du perp le lundi à 11 h à New York (1 h 30 après l'ouverture).
Écart = S / F - 1, gardé seulement s'il fait au moins 0,5 %. « Refermé » si au moins la moitié de l'écart a disparu à O.
Résultat : k refermés sur n, intervalle de Wilson à 95 %, comparé à la même mesure sur les nuits de semaine
(un écart se referme rarement par hasard en 2 heures : la référence n’est pas 50 %). Lundis fériés exclus. Sortie : data/weekend.json.
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, math, os, time, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
OUT = os.path.join(D, "weekend.json")
NY = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0 (perps-collector)", "Content-Type": "application/json"}
HOL = {"2026-01-19", "2026-02-16", "2026-05-25", "2026-09-07", "2027-01-18", "2027-02-15", "2027-05-31"}
NOT = {"SP500", "XYZ100", "GOLD", "SILVER", "CL", "BRENTOIL", "COPPER", "NATGAS", "PLATINUM", "PALLADIUM", "URANIUM", "EUR", "JPY", "JP225", "KR200", "GBP", "DXY", "VIX"}


def post(b):
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps(b).encode(), headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read())


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def at(H, dt):
    """Clôture de la bougie horaire qui se termine à dt (UTC)."""
    t = int(dt.astimezone(timezone.utc).timestamp() * 1000) - 3600000
    return H.get(t)


def main():
    old = json.load(open(OUT)) if os.path.exists(OUT) else {}
    now = int(time.time() * 1000)
    if old.get("at") and now - old["at"] < 20 * 3600e3:
        print("week-end : à jour")
        return
    try:
        meta = post({"type": "meta", "dex": "xyz"})
        coins = [u["name"] for u in meta.get("universe", []) if not u.get("isDelisted") and u["name"].split(":")[-1] not in NOT]
    except Exception as e:
        print("week-end : liste indisponible", e)
        return
    rows, per, base = [], {}, [0, 0]
    for c in coins:
        try:
            d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "1h", "startTime": now - 200 * 86400000, "endTime": now}})
        except Exception:
            continue
        H = {int(k["t"]): float(k["c"]) for k in d or []}
        if len(H) < 200:
            continue
        t0 = datetime.fromtimestamp(min(H) / 1000, tz=NY)
        day = (t0 + timedelta(days=(4 - t0.weekday()) % 7)).date()
        while True:
            mon = day + timedelta(days=3)
            if datetime(mon.year, mon.month, mon.day, 11, tzinfo=NY).timestamp() * 1000 > now:
                break
            if mon.isoformat() not in HOL:
                F = at(H, datetime(day.year, day.month, day.day, 16, tzinfo=NY))
                S = at(H, datetime(mon.year, mon.month, mon.day, 9, tzinfo=NY))
                O = at(H, datetime(mon.year, mon.month, mon.day, 11, tzinfo=NY))
                if F and S and O:
                    g = S / F - 1
                    if abs(g) >= 0.005:
                        closed = (S - O) / (S - F) >= 0.5
                        rows.append({"c": c, "d": mon.isoformat(), "g": round(g * 100, 2), "ok": closed})
                        p = per.setdefault(c, [0, 0])
                        p[1] += 1
                        p[0] += 1 if closed else 0
            for dd in range(4):                  # référence : les nuits de semaine (lundi→mardi … jeudi→vendredi), même mesure
                a_ = day + timedelta(days=3 + dd)
                b_ = a_ + timedelta(days=1)
                if a_.isoformat() in HOL or b_.isoformat() in HOL or datetime(b_.year, b_.month, b_.day, 11, tzinfo=NY).timestamp() * 1000 > now:
                    continue
                F2 = at(H, datetime(a_.year, a_.month, a_.day, 16, tzinfo=NY))
                S2 = at(H, datetime(b_.year, b_.month, b_.day, 9, tzinfo=NY))
                O2 = at(H, datetime(b_.year, b_.month, b_.day, 11, tzinfo=NY))
                if F2 and S2 and O2 and abs(S2 / F2 - 1) >= 0.005:
                    base[1] += 1
                    base[0] += 1 if (S2 - O2) / (S2 - F2) >= 0.5 else 0
            day += timedelta(days=7)
        time.sleep(0.3)
    n = len(rows)
    k = sum(1 for r in rows if r["ok"])
    up = [r for r in rows if r["g"] > 0]
    dn = [r for r in rows if r["g"] < 0]
    out = {"at": now, "n": n, "k": k, "ci": wilson(k, n),
           "up": {"n": len(up), "k": sum(1 for r in up if r["ok"]), "ci": wilson(sum(1 for r in up if r["ok"]), len(up))},
           "dn": {"n": len(dn), "k": sum(1 for r in dn if r["ok"]), "ci": wilson(sum(1 for r in dn if r["ok"]), len(dn))},
           "base": {"n": base[1], "k": base[0], "ci": wilson(base[0], base[1])}, "per": {c: {"n": v[1], "k": v[0]} for c, v in per.items()}, "last": rows[-40:],
           "def": "Écart = perp lundi 9 h (New York) / perp vendredi 16 h - 1, au moins 0,5 %. Refermé = au moins la moitié de l’écart disparue à 11 h (New York)."}
    json.dump(out, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
    print("week-end :", k, "refermés sur", n, out["ci"], "· nuits de semaine :", base)


if __name__ == "__main__":
    main()
