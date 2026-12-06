"""Essai à blanc de eliz.py (aucune écriture dans le dépôt) : vérifie que le module tourne et montre ce qu'il produit."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, runpy
os.makedirs("research", exist_ok=True)
runpy.run_path("eliz.py")
o = json.load(open("data/eliz.json"))
print(json.dumps({"open": o["open"], "all": o["all"]}, ensure_ascii=False)[:3000])
json.dump(o, open("research/eliztest.json", "w"))
