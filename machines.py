# État des machines du dépôt, pour la salle des machines du tableau de bord (1er janv. 2027).
# À chaque collecte : pour chaque tâche, le dernier passage réussi, le dernier raté, la durée habituelle, le nombre de passages en 24 h.
# Écrit data/machines.json (1 Ko). Aucune donnée personnelle, aucun marché, aucun ordre.
import json, os, subprocess, sys, time, urllib.request
from datetime import datetime, timezone

REPO = os.environ.get("GITHUB_REPOSITORY", "cgform-source/perps-collector")
# fichier -> (nom court, minutes au bout desquelles la machine est jugée arrêtée)
SUIVIES = {"collect.yml": ("col", 50), "eye.yml": ("eye", 100), "crise.yml": ("cri", 70), "voir.yml": ("voi", 200), "ml.yml": ("ml", 200)}
SORTIE = "data/machines.json"


def ms(s):
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)


def lire(wf):
    for essai in range(2):
        try:
            r = subprocess.run(["gh", "api", f"repos/{REPO}/actions/workflows/{wf}/runs?per_page=100"], capture_output=True, text=True, timeout=25)
            if r.returncode == 0:
                return json.loads(r.stdout)["workflow_runs"]
        except Exception:
            pass
        time.sleep(2 * (essai == 0))
    return None


def veilleur():
    # le veilleur (Cloudflare) surveille la collecte ; la collecte surveille le veilleur, et recopie ici ce qu'il a vu
    try:
        q = urllib.request.Request("https://perps-veille.cryptoradar-pilot.workers.dev/etat", headers={"User-Agent": "perps-collector"})
        with urllib.request.urlopen(q, timeout=15) as r:
            d = json.loads(r.read() or b"{}")
        if d.get("v") == 1 and d.get("t"):
            return {"t": int(d["t"]), "m": d.get("m") or {}, "j": [x for x in (d.get("j") or []) if isinstance(x, list) and len(x) == 3][-60:], "exo": str(d.get("exo") or "")[:7]}
    except Exception:
        pass
    return None


def depot(avant, now):
    # la taille du dépôt, un point par jour, pour savoir quand il sera plein
    L = [x for x in (avant or []) if isinstance(x, list) and len(x) == 2][-60:]
    try:
        r = subprocess.run(["gh", "api", f"repos/{REPO}", "--jq", ".size"], capture_output=True, text=True, timeout=20)
        ko, jour = int(r.stdout.strip()), int(now // 864e5)
    except Exception:
        return L
    if ko > 0:
        L = [x for x in L if x[0] != jour] + [[jour, ko]]
    return L


def milieu(L):
    L = sorted(L)
    return L[len(L) // 2] if L else 0


def lenteur(L):
    # L : durées des passages réussis, du plus ancien au plus récent. Plus lente que d'habitude : les trois derniers passages durent presque deux fois plus que les précédents, et une minute de plus au moins
    if len(L) < 13:
        return None
    avant, ici = milieu(L[:-3][-60:]), milieu(L[-3:])
    return [round(ici), round(avant)] if ici > 1.7 * avant and ici - avant > 60 else None


def resume(runs, now, seuil):
    fini = [r for r in runs if r["status"] == "completed" and r["conclusion"] in ("success", "failure", "timed_out", "startup_failure")]
    bons = [r for r in fini if r["conclusion"] == "success"]
    rates = [r for r in fini if r["conclusion"] != "success"]
    jour = [r for r in fini if now - ms(r["created_at"]) < 864e5]
    durees = sorted((ms(r["updated_at"]) - ms(r.get("run_started_at") or r["created_at"])) / 1000 for r in bons[:15])
    ok = max((ms(r["updated_at"]) for r in bons), default=0)
    ko = max((ms(r["updated_at"]) for r in rates), default=0)
    suite = 0  # ratés de suite, du plus récent au plus ancien
    for r in sorted(fini, key=lambda r: r["created_at"], reverse=True):
        if r["conclusion"] == "success":
            break
        suite += 1
    st = "arret" if ok and now - ok > seuil * 6e4 else "rate" if suite else "ok"
    R = {"ok": ok, "ko": ko, "d": round(durees[len(durees) // 2]) if durees else 0, "n": len(jour), "f": sum(1 for r in jour if r["conclusion"] != "success"), "s": suite, "st": st, "h": sorted(ms(r["created_at"]) for r in jour)[-3:]}
    le = lenteur([(ms(r["updated_at"]) - ms(r.get("run_started_at") or r["created_at"])) / 1000 for r in sorted(bons, key=lambda r: r["created_at"])])
    if le:
        R["le"] = le
    return R


def main(now=None, lecture=lire, sortie=SORTIE, ronde=veilleur, taille=depot):
    now = now or int(time.time() * 1000)
    try:
        vieux = json.load(open(sortie, encoding="utf-8"))
    except Exception:
        vieux = {}
    avant = vieux.get("m") or {}
    M = {}
    for wf, (k, seuil) in SUIVIES.items():
        runs = lecture(wf)
        if runs is None:  # GitHub ne répond pas : on garde ce qu'on savait, en le disant
            if k in avant:
                M[k] = dict(avant[k], vu=avant[k].get("vu") or now)
            continue
        M[k] = resume(runs, now, seuil)
        if k == "col" and os.environ.get("T0", "").isdigit():  # la collecte attend la fin du quart d'heure : sa vraie durée est celle du travail
            M[k]["d"] = max(0, round(now / 1000 - int(os.environ["T0"])))
            M[k]["hd"] = [x for x in (avant.get(k) or {}).get("hd") or [] if isinstance(x, (int, float))][-63:] + [M[k]["d"]]
            le = lenteur(M[k]["hd"])
            M[k].pop("le", None)
            if le:
                M[k]["le"] = le
    if not M:
        print("machines : illisibles")
        return 1
    os.makedirs(os.path.dirname(sortie) or ".", exist_ok=True)
    tmp = sortie + ".tmp"
    D = {"v": 1, "at": now, "m": M, "g": taille(vieux.get("g"), now)}
    ve = ronde() or vieux.get("ve")
    if ve:
        D["ve"] = ve
    json.dump(D, open(tmp, "w", encoding="utf-8"), separators=(",", ":"))
    os.replace(tmp, sortie)
    print("machines :", ", ".join(f"{k} {v['st']} ({v['n']} passages, {v['f']} ratés)" for k, v in M.items()))
    return 0


NOMS = {"eye": ("EYE", "est arrêté", "Les trades fictifs attendent."), "cri": ("La salle de crise", "est arrêtée", "Les alertes de danger attendent.")}


def alertes(d, now=None):
    """Messages à envoyer : une machine qui ne donne plus rien depuis trop longtemps (une fois par arrêt, puis toutes les 12 h)."""
    now = now or int(time.time() * 1000)
    out = []
    if not isinstance(d, dict) or now - (d.get("at") or 0) > 36e5:
        return out
    for k, (nom, quoi, suite) in NOMS.items():
        m = (d.get("m") or {}).get(k) or {}
        if m.get("st") != "arret" or m.get("vu") or not m.get("ok"):
            continue
        h = int((now - m["ok"]) // 36e5)
        if h < 2:
            continue
        out.append({"k": f"mach:{k}:{m['ok']}:{h // 12}", "type": "mach", "title": f"{nom} {quoi} depuis {h} h", "body": suite + " Relance automatique en cours : rien à faire, sauf si ce message revient.", "tag": "mach:" + k, "url": "/"})
    return out


if __name__ == "__main__":
    sys.exit(main())
