"""Lecture de X arrêtée (22 déc. 2026) : X a suspendu le compte secondaire (« code 64 »), et un appel a été fait en s'engageant à
arrêter cette lecture automatique. config.json → "x_lecture": false coupe TOUT accès à X (comptes, recherche, profils, abonnements).
Ce programme n'interroge pas X : il garde les derniers messages déjà reçus (actualités 18 h, influenceurs 30 jours).
Ne remettre "x_lecture": true qu'avec l'accord du propriétaire."""
import datetime as dt
import json
import os

F = "data/x_guest.json"
try:
    g = json.load(open(F, encoding="utf-8"))
except Exception:
    g = {}
now = dt.datetime.now(dt.timezone.utc)
lim = lambda h: (now - dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
g["at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
g["tweets"] = [t for t in g.get("tweets") or [] if isinstance(t, dict) and str(t.get("t")) > lim(18)]
g["influ"] = [t for t in g.get("influ") or [] if isinstance(t, dict) and str(t.get("t")) > lim(30 * 24)]
g["x_arret"] = g.get("x_arret") or now.strftime("%Y-%m-%d")
g["errors"], g["reads"] = {}, 0
for k in ("sweep", "search_tid", "budget_stop", "x_ok"):
    g.pop(k, None)
with open(F + ".tmp", "w", encoding="utf-8") as f:
    json.dump(g, f, ensure_ascii=False, separators=(",", ":"))
os.replace(F + ".tmp", F)
print("lecture de X arrêtée ; gardés :", len(g["tweets"]), "messages et", len(g["influ"]), "messages d'influenceurs")
