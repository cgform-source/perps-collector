"""Figeage automatique des projections 1 h, toutes les 3 heures, sur tous les actifs suivis (mesure seulement).

Pourquoi : un seul figeage manuel = un seul moment de marché. Pour savoir si nos pourcentages 1 h disent vrai, il faut
beaucoup de moments différents (nuit, matin, ouverture US, soir, week-end). Le collecteur fige donc lui-même, avec sa
version des scénarios (sans l'avis des réseaux, calculé seulement dans le navigateur), dans la même table que les figées
à la main (propriétaire « collecteur »). proba.py tranche les verdicts, ml.py ajoute l'avis de Chronos.
"""
import json, os, time, urllib.request
from datetime import datetime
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


def main():
    p = datetime.fromtimestamp(NOW / 1000, scen.PARIS)
    slot = p.replace(hour=p.hour - p.hour % EVERY_H, minute=0, second=0, microsecond=0)
    t0 = int(slot.timestamp() * 1000)
    have = sb("GET", "scen_freeze?owner=eq.collecteur&hz=eq.1h&at=gte.%d&select=coin&limit=500" % t0) or []
    done = {r["coin"] for r in have}
    F = json.load(open(scen.FEED))
    by = ((F.get("proj") or {}).get("by")) or {}
    danger = F.get("danger") or []
    rows = []
    for c, P in by.items():
        if c in done:
            continue
        try:
            e = scen.build(P, c, danger, NOW, NOW + 3600e3)
        except Exception:
            e = None
        if not e or e["up"] is None or e["dn"] is None or not (e["dn"] < e["px"] < e["up"]):
            continue
        pr = e["pr"]
        rows.append({"owner": "collecteur", "grp": "auto@%d" % t0, "coin": c, "at": NOW, "hz": "1h", "end_t": int(e["end"]),
                     "px": e["px"], "up": e["up"], "dn": e["dn"], "rh": e["rh"], "sl": e["sl"],
                     "scen": {"full": pr, "L": [{"k": k, "pr": round(v * 100)} for k, v in pr.items()], "m": "col",
                              "f": {k: v for k, v in (e.get("f") or {}).items() if k in ("trend", "mom", "sent", "news", "book", "crowd")}},
                     "verdict": None, "verdict_at": None})
    for i in range(0, len(rows), 50):
        sb("POST", "scen_freeze", rows[i:i + 50])
    print("figeage 1 h automatique :", len(rows), "actifs figés,", len(done), "déjà faits dans ce créneau")


if __name__ == "__main__":
    main()
