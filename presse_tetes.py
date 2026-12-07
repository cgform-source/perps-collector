"""Titres de presse (Google Actualités, déjà relevés par extras.py) des 72 dernières heures, par action, dans un petit fichier
lu par la voie rapide perps-flash toutes les 10 min pour ouvrir ou fermer les « dossiers » (fusion, procès, FDA…).
Aucune donnée personnelle. Sortie : data/press_heads.json."""
import json, os, time
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
NOW = int(time.time() * 1000)
try:
    F = json.load(open(os.path.join(D, "feed.json"), encoding="utf-8"))
except Exception:
    F = {}
by = {}
for s, L in (((F.get("gnews") or {}).get("by")) or {}).items():
    keep = [{"t": x.get("t"), "title": str(x.get("title") or "")[:240], "src": str(x.get("src") or "")[:40], "url": str(x.get("url") or "")[:400]}
            for x in (L or []) if isinstance(x, dict) and x.get("title") and NOW - float(x.get("t") or 0) < 72 * 3600 * 1000]
    if keep:
        by[s] = keep[:15]
json.dump({"at": NOW, "by": by}, open(os.path.join(D, "press_heads.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("presse_tetes :", sum(len(v) for v in by.values()), "titres,", len(by), "actions")
