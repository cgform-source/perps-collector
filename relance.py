try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
# GitHub ne déclenche les tâches planifiées (cron) de ce dépôt qu'au hasard : une toutes les 30 min environ, toutes tâches confondues.
# (Celles-là servent de filet : chacune relance la collecte si elle s'est arrêtée, voir veille.py.)
# À chaque collecte, ce script regarde quand chaque tâche a tourné pour la dernière fois
# et la relance si elle est due. Aucune donnée personnelle, aucun ordre.
import json, os, subprocess, time
from datetime import datetime, timezone, timedelta

REPO = os.environ.get("GITHUB_REPOSITORY", "cgform-source/perps-collector")
NOW = datetime.now(timezone.utc)

# nom du fichier -> règle
TACHES = {
    "research_watch.yml": {"toutes_min": 60},
    "ml.yml": {"toutes_min": 60},
    "research_live.yml": {"jours": [0, 1, 2, 3, 4], "apres": (21, 37)},  # lun-ven, 21 h 37 UTC
    "lab.yml": {"jours": [0], "apres": (5, 23)},  # lundi
    "replay.yml": {"jours": [0], "apres": (6, 47)},  # lundi
    "crise.yml": {"toutes_min": 15},  # salle de crise : à chaque collecte
    "voir.yml": {"toutes_min": 60},  # il décide seul s'il fait le passage complet ou léger
    "eye.yml": {"toutes_min": 30},  # EYE : trades fictifs sur toutes les figures, même PC éteint
    "nuit_idees.yml": {"jours": [0, 1, 2, 3, 4, 5, 6], "apres": (0, 40)},  # chaque nuit, 1 h 40 en hiver à Paris
    "carnet.yml": {"jours": [0, 1, 2, 3, 4], "apres": (14, 25)},  # lun-ven, avant l'ouverture US (14 h 30 UTC en hiver)
}


def gh(*a):
    r = subprocess.run(["gh", "api", *a], capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout


def derniere(wf):
    code, out = gh(f"repos/{REPO}/actions/workflows/{wf}/runs?per_page=1")
    if code:
        return None
    runs = json.loads(out).get("workflow_runs") or []
    if not runs:
        return datetime(2000, 1, 1, tzinfo=timezone.utc)
    return datetime.fromisoformat(runs[0]["created_at"].replace("Z", "+00:00"))


def due(regle, last):
    if "toutes_min" in regle:
        return NOW - last >= timedelta(minutes=regle["toutes_min"] - 5)
    if NOW.weekday() not in regle["jours"]:
        return False
    h, m = regle["apres"]
    seuil = NOW.replace(hour=h, minute=m, second=0, microsecond=0)
    return NOW >= seuil and last < seuil


for wf, regle in TACHES.items():
    try:
        last = derniere(wf)
        if last is None:
            print(wf, "illisible")
            continue
        if due(regle, last):
            code = 1
            for essai in range(3):  # GitHub répond parfois « HTTP 500 » : trois essais, jamais deux passages en double
                if essai:
                    time.sleep(3)
                    vu = derniere(wf)
                    if vu and vu > last:
                        code = 0
                        break
                code, _ = gh("-X", "POST", f"repos/{REPO}/actions/workflows/{wf}/dispatches", "-f", "ref=main")
                if code == 0:
                    break
            print(wf, "relancée" if code == 0 else "échec", "(dernière :", last.isoformat()[:16], ")")
        else:
            print(wf, "pas encore due (dernière :", last.isoformat()[:16], ")")
    except Exception as e:
        print(wf, "erreur", str(e)[:120])
