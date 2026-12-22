"""Essai hors production : dépêches avec Watcher Guru lu par son compte Bluesky officiel. Comptages seulement."""
import json, shutil, collections, datetime as dt
import depeches
A = json.load(open("data/depeches.json"))
shutil.copy("data/depeches.json", "/tmp/d.json")
R, E = depeches.collecte(chemin="/tmp/d.json")
print("états", E)
print("avant", collections.Counter(r["h"] for r in A["rows"]), "après", collections.Counter(r["h"] for r in R))
W = [r for r in R if r["h"] == "WatcherGuru"]
print("Watcher Guru : liens", collections.Counter(r["url"].split("/")[2] for r in W), "· textes en double", len(W) - len({depeches.cle(r["fr"]) for r in W}), "· dernier", W[0]["t"] if W else None)
R2, E2 = depeches.collecte(chemin="/tmp/d.json")
print("deuxième passage", collections.Counter(r["h"] for r in R2))
json.dump({"src": {}, "rows": []}, open("/tmp/e.json", "w"))
R3, E3 = depeches.collecte(chemin="/tmp/e.json")
W3 = [r for r in R3 if r["h"] == "WatcherGuru"]
print("sans historique : Watcher Guru", len(W3), "· longueur milieu", sorted(len(r["fr"]) for r in W3)[len(W3) // 2] if W3 else None, "· commence par JUST IN", sum(r["fr"].upper().startswith("JUST IN") for r in W3))
