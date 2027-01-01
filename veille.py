# Filet de sécurité de la collecte (1er janv. 2027).
# La collecte se relance elle-même à la fin de chaque passage ; si GitHub tombe à ce moment-là, la chaîne s'arrête, et avec elle
# EYE, la salle de crise et les alertes. GitHub lance de lui-même une tâche de ce dépôt toutes les 30 minutes environ :
# chacune regarde donc ici, en démarrant, si la collecte tourne encore, et la relance si elle s'est arrêtée.
# Aucune boucle : rien n'est lancé tant qu'une collecte tourne ou attend son tour, ni dans les 4 minutes qui suivent la dernière.
import json, os, subprocess, sys, time
from datetime import datetime, timezone

REPO = os.environ.get("GITHUB_REPOSITORY", "cgform-source/perps-collector")
URL = f"repos/{REPO}/actions/workflows/collect.yml"
ATTENTE = float(os.environ.get("VEILLE_ATTENTE", "5"))


def gh(*a):
    try:
        r = subprocess.run(["gh", "api", *a], capture_output=True, text=True, timeout=20)
        return r.returncode, r.stdout
    except Exception as e:
        return 1, str(e)[:120]


def etat(maintenant=None):
    """'tourne', 'vient de finir', 'arrêtée' ou 'illisible', avec l'âge de la dernière en minutes."""
    now = maintenant or datetime.now(timezone.utc)
    code, out = gh(URL + "/runs?per_page=6")
    if code:
        return "illisible", None
    try:
        runs = json.loads(out)["workflow_runs"]
        if any(r["status"] != "completed" for r in runs):
            return "tourne", 0
        fin = max(datetime.fromisoformat(r["updated_at"].replace("Z", "+00:00")) for r in runs)
    except Exception:
        return "illisible", None
    age = (now - fin).total_seconds() / 60
    return ("vient de finir" if age < 4 else "arrêtée"), round(age)


def main():
    e, age = etat()
    if e != "arrêtée":
        print("collecte :", e)
        return 0
    for essai in range(3):
        if essai:
            time.sleep(ATTENTE)
            if etat()[0] in ("tourne", "vient de finir"):  # une autre tâche l'a relancée entre-temps
                print("collecte : relancée par une autre tâche")
                return 0
        code, _ = gh("-X", "POST", URL + "/dispatches", "-f", "ref=main")
        if code == 0:
            print(f"::warning title=Collecte relancée::elle était arrêtée depuis {age} min")
            return 0
    print("collecte : arrêtée, GitHub refuse de la relancer pour l'instant")
    return 1


if __name__ == "__main__":
    sys.exit(main())
