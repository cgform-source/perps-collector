"""Agenda du dashboard : dividendes, divisions d'actions et événements des indices (gratuit, sans clé).

- Dividendes (date de détachement) et divisions d'actions des actions suivies : calendriers publics de Nasdaq,
  60 jours devant et 30 jours derrière, rafraîchis toutes les 12 h.
- Indices : « quatre sorcières » (3e vendredi de mars, juin, septembre, décembre, calculé) et événements datés
  maintenus à la main dans data/agenda_events.json (communiqués officiels, avec leur source).
Sortie : data/agenda.json (aucune donnée personnelle).
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, urllib.request
from datetime import date, datetime, timedelta, timezone

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
OUT, MAN = os.path.join(D, "agenda.json"), os.path.join(D, "agenda_events.json")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
      "Accept": "application/json, text/plain, */*"}
NOW = int(time.time() * 1000)


def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15) as r:
        return json.loads(r.read())


def stocks():
    try:
        F = json.load(open(os.path.join(D, "feed.json")))
        rows = (F.get("radar") or {}).get("rows") or []
        return {r["c"].split(":")[-1].upper(): r["c"] for r in rows if str(r.get("c", "")).startswith("xyz:")}
    except Exception:
        return {}


def pdate(s):
    s = str(s or "").strip()
    for f in ("%m/%d/%Y", "%Y-%m-%d", "%b %d, %Y"):
        try:
            return datetime.strptime(s, f).date()
        except Exception:
            pass
    return None


def third_friday(y, m):
    d = date(y, m, 15)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def main():
    old = json.load(open(OUT)) if os.path.exists(OUT) else {}
    S = stocks()
    ev, err = [], {}
    fresh = old.get("at_cal") and NOW - old["at_cal"] < 12 * 3600e3
    if fresh:
        ev = [e for e in old.get("ev", []) if e.get("k") in ("div", "split")]
    elif S:
        today = date.today()
        ok = 0
        for k in range(-30, 61):
            d = today + timedelta(days=k)
            if d.weekday() >= 5:
                continue
            try:
                j = get("https://api.nasdaq.com/api/calendar/dividends?date=" + d.isoformat())
                rows = ((((j or {}).get("data") or {}).get("calendar") or {}).get("rows")) or []
                ok += 1
                for r in rows:
                    s = str(r.get("symbol") or "").upper()
                    if s not in S:
                        continue
                    ex = pdate(r.get("dividend_Ex_Date")) or d
                    ev.append({"k": "div", "c": S[s], "d": ex.isoformat(), "v": r.get("dividend_Rate"), "pay": str(r.get("payment_Date") or "")[:12]})
            except Exception as e:
                err["dividendes"] = f"{d}: {type(e).__name__}"
            time.sleep(0.5)
        try:
            j = get("https://api.nasdaq.com/api/calendar/splits")
            rows = (((j or {}).get("data") or {}).get("rows")) or []
            for r in rows:
                s = str(r.get("symbol") or "").upper()
                if s not in S:
                    continue
                dd = pdate(r.get("executionDate") or r.get("payableDate") or r.get("exDate"))
                if dd:
                    ev.append({"k": "split", "c": S[s], "d": dd.isoformat(), "ratio": str(r.get("ratio") or "")[:12]})
        except Exception as e:
            err["divisions"] = type(e).__name__
        if ok < 10:                      # Nasdaq indisponible : on garde l'ancienne version et on réessaie au prochain passage
            ev = [e for e in old.get("ev", []) if e.get("k") in ("div", "split")]
        else:
            old["at_cal"] = NOW
    seen = set()
    ev = [e for e in ev if not ((e["k"], e["c"], e["d"]) in seen or seen.add((e["k"], e["c"], e["d"])))]
    y = date.today().year
    for yy in (y, y + 1):
        for m in (3, 6, 9, 12):
            f = third_friday(yy, m)
            if -31 <= (f - date.today()).days <= 120:
                ev.append({"k": "idx", "c": None, "d": f.isoformat(), "t": "« Quatre sorcières » : expiration trimestrielle des options et contrats à terme", "sub": "gros volumes toute la séance", "src": "3e vendredi du trimestre"})
    try:
        for e in json.load(open(MAN)).get("events", []):
            ev.append(dict(e, k=e.get("k", "idx")))
    except Exception as e:
        err["liste"] = type(e).__name__
    out = {"at": NOW, "at_cal": old.get("at_cal"), "ev": sorted(ev, key=lambda e: e["d"]), "errors": err}
    json.dump(out, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
    print("agenda :", len(ev), "événements", err or "")


if __name__ == "__main__":
    main()
