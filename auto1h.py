"""Figeage automatique des projections, sur tous les actifs suivis (mesure seulement) :
1 h toutes les 3 heures ; fin de journée à 9 h, 15 h 30 et 19 h (heure de Paris, jours ouvrés) ; 3 jours une fois par jour (à partir de 10 h).
Les figées du collecteur de plus de 60 jours sont effacées (fonction purge_auto_freezes côté Supabase), pas les tiennes.

Pourquoi : un seul figeage manuel = un seul moment de marché. Pour savoir si nos pourcentages 1 h disent vrai, il faut
beaucoup de moments différents (nuit, matin, ouverture US, soir, week-end). Le collecteur fige donc lui-même, avec sa
version des scénarios (sans l'avis des réseaux, calculé seulement dans le navigateur), dans la même table que les figées
à la main (propriétaire « collecteur »). proba.py tranche les verdicts, ml.py ajoute l'avis de Chronos.
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, urllib.request
from datetime import datetime, timedelta
import scen

SBU = "https://lqefewiwrecdjommktgm.supabase.co/rest/v1/"
SBK = "sb_publishable_IMMxd7lqThb0elf0Z2JwNQ_3Da4tdWq"
NOW = int(time.time() * 1000)
EVERY_H = 3


def sb(method, path, body=None):
    req = urllib.request.Request(SBU + path, data=None if body is None else json.dumps(body).encode(), method=method,
                                 headers={"apikey": SBK, "Authorization": "Bearer " + SBK, "User-Agent": "perps-collector",
                                          "Content-Type": "application/json", "Prefer": "return=minimal"})
    with urllib.request.urlopen(req, timeout=20) as r:
        t = r.read()
        return json.loads(t) if t else None


def slots(p):
    """Créneaux de figeage ouverts à l'heure de Paris p : [(horizon, début du créneau)]."""
    out = [("1h", p.replace(hour=p.hour - p.hour % EVERY_H, minute=0, second=0, microsecond=0))]
    if p.weekday() < 5:
        for h, m in ((9, 0), (15, 30), (19, 0)):
            a = p.replace(hour=h, minute=m, second=0, microsecond=0)
            if a <= p < a + timedelta(minutes=45):
                out.append(("eod", a))
    if p.hour >= 10:
        out.append(("3j", p.replace(hour=10, minute=0, second=0, microsecond=0)))
    return out


def main():
    p = datetime.fromtimestamp(NOW / 1000, scen.PARIS)
    F = json.load(open(scen.FEED))
    by = ((F.get("proj") or {}).get("by")) or {}
    danger = F.get("danger") or []
    try:
        RCP = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "recale.json")))
    except Exception:
        RCP = None
    for hz, slot in slots(p):
        t0 = int(slot.timestamp() * 1000)
        try:
            have = sb("GET", "scen_freeze?owner=eq.collecteur&hz=eq.%s&at=gte.%d&select=coin&limit=500" % (hz, t0)) or []
        except Exception as e:
            print("figeage", hz, ": lecture impossible", type(e).__name__)
            continue
        done = {r["coin"] for r in have}
        end = NOW + 3600e3 if hz == "1h" else scen.end_of("3 jours" if hz == "3j" else "fin de journée", NOW)
        rows = []
        for c, P in by.items():
            if c in done:
                continue
            try:
                e = scen.build(P, c, danger, NOW, end)
            except Exception:
                e = None
            if not e or e["up"] is None or e["dn"] is None or not (e["dn"] < e["px"] < e["up"]):
                continue
            pr = e["pr"]
            try:
                rc = scen.build_rc(P, c, danger, NOW, end, hz, RCP) if RCP else None
            except Exception:
                rc = None
            rows.append({"owner": "collecteur", "grp": "auto@%d" % t0, "coin": c, "at": NOW, "hz": hz, "end_t": int(e["end"]),
                         "px": e["px"], "up": e["up"], "dn": e["dn"], "rh": e["rh"], "sl": e["sl"],
                         "scen": {"full": pr, "L": [{"k": k, "pr": round(v * 100)} for k, v in pr.items()], "m": "col",
                                  "f": {k: v for k, v in (e.get("f") or {}).items() if k in ("trend", "mom", "sent", "news", "book", "crowd")}},
                         "alt": {"rc": rc} if rc else None, "verdict": None, "verdict_at": None})
        for i in range(0, len(rows), 50):
            sb("POST", "scen_freeze", rows[i:i + 50])
        print("figeage automatique", hz, ":", len(rows), "actifs figés,", len(done), "déjà faits dans ce créneau")
    if p.hour == 4 and p.minute < 15:
        try:
            n = sb("POST", "rpc/purge_auto_freezes", {})
            print("purge des figées automatiques de plus de 60 jours :", n)
        except Exception as e:
            print("purge indisponible", type(e).__name__)


if __name__ == "__main__":
    main()
