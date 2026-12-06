"""« Ça démarre » : tokens qui accélèrent (volume, mentions, comptes souvent en avance), et mesure 24 h après.

Trois signaux croisés, sans aucun conseil :
- volume de la dernière heure comparé à la moyenne horaire des 24 h (Dexscreener),
- mentions de la dernière heure par les comptes suivis comparées à la moyenne horaire des 24 h,
- au moins un compte « souvent en avance » (calls mesurés : au moins 4 calls, 60 % gagnants ou plus).
Chaque alerte (au moins 2 signaux) est notée avec son prix ; 24 h plus tard on note la variation.
Sortie : feed["demarre"] et data/demarre_log.json (aucune donnée personnelle).
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, math, os, time
from datetime import datetime

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FEED, LOG = os.path.join(D, "feed.json"), os.path.join(D, "demarre_log.json")
NOW = int(time.time() * 1000)


def ts(s):
    try:
        return int(datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:
        return 0


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def main():
    F = json.load(open(FEED))
    toks = F.get("tokens") or {}
    tw = F.get("influ") or []
    cs = (F.get("callstats") or {}).get("by") or []
    early = {r["h"] for r in cs if (r.get("n") or 0) >= 4 and (r.get("win") or 0) >= .6}
    m1, m24, who = {}, {}, {}
    for t in tw:
        tt = ts(t.get("t"))
        age = NOW - tt
        if age < 0 or age > 24 * 3600e3:
            continue
        for k in t.get("tickers") or []:
            m24[k] = m24.get(k, 0) + 1
            if age <= 3600e3:
                m1[k] = m1.get(k, 0) + 1
            if age <= 6 * 3600e3 and t.get("h") in early:
                who.setdefault(k, set()).add(t["h"])
    rows = []
    for k, tk in toks.items():
        v1, v24 = tk.get("vol1"), tk.get("vol24")
        vr = (v1 / (v24 / 24)) if v1 and v24 else None
        a1, a24 = m1.get(k, 0), m24.get(k, 0)
        base = max((a24 - a1) / 23, .2)
        mr = a1 / base if a1 else 0
        sig = []
        if vr and vr >= 3:
            sig.append("vol")
        if a1 >= 3 and mr >= 3:
            sig.append("men")
        if who.get(k):
            sig.append("early")
        if not sig:
            continue
        rows.append({"k": k, "name": tk.get("name"), "vr": round(vr, 1) if vr else None, "m1": a1, "mb": round(base, 1),
                     "early": sorted(who.get(k, []))[:3], "n": len(sig), "sig": sig, "px": tk.get("price"), "url": tk.get("url")})
    rows.sort(key=lambda r: (-r["n"], -(r["m1"] or 0), -(r["vr"] or 0)))
    rows = rows[:8]
    L = json.load(open(LOG)) if os.path.exists(LOG) else {"log": []}
    log = [r for r in L.get("log") or [] if NOW - r["t"] < 60 * 86400e3]
    recent = {(r["k"]) for r in log if NOW - r["t"] < 24 * 3600e3}
    for r in rows:
        if r["n"] >= 2 and r["px"] and r["k"] not in recent:
            log.append({"k": r["k"], "t": NOW, "px": r["px"], "n": r["n"]})
    for r in log:
        if "ch" not in r and NOW - r["t"] >= 24 * 3600e3:
            p = (toks.get(r["k"]) or {}).get("price")
            if p and NOW - r["t"] < 30 * 3600e3:
                r["ch"] = round(p / r["px"] - 1, 4)
            elif NOW - r["t"] >= 30 * 3600e3:
                r["ch"] = None
    json.dump({"log": log}, open(LOG, "w"), ensure_ascii=False, separators=(",", ":"))
    done = [r for r in log if isinstance(r.get("ch"), (int, float))]
    up = sum(1 for r in done if r["ch"] > 0)
    cal = {"n": len(done), "up": up, "ci": wilson(up, len(done)),
           "med": round(sorted(r["ch"] for r in done)[len(done) // 2], 4) if done else None, "min": 30}
    F = json.load(open(FEED))
    F["demarre"] = {"at": NOW, "rows": rows, "cal": cal, "early": sorted(early)}
    json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
    print("ça démarre : %d tokens, %d alertes mesurées" % (len(rows), len(done)))


if __name__ == "__main__":
    main()
