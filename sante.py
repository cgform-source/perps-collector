"""Santé des sources du tableau de bord (fenêtre « Vérification ») : pour chaque source, la dernière lecture réussie, l'état des 14 derniers jours et le début de la panne en cours.
Lancé en fin de passage, après tableau.py. Lit seulement les fichiers du collecteur et l'état publié par le relais des alertes. Écrit feed.sante et data/sante.json.
Une source : ok (dernière lecture réussie récente), retard (elle a dépassé son délai habituel) ou panne (plus de trois fois ce délai)."""
try:
    import jsonsain  # noqa: F401
except Exception:
    pass
import datetime as dt, json, os, urllib.request
from zoneinfo import ZoneInfo

F_FEED, F_SANTE = "data/feed.json", "data/sante.json"
RELAIS = "https://perps-flash.cryptoradar-pilot.workers.dev/"
PARIS = ZoneInfo("Europe/Paris")
JOURS = 14


def jload(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def jsave(p, o):
    json.dump(o, open(p + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(p + ".tmp", p)


def ms(v):
    """une date du flux (millisecondes, secondes ou texte ISO) en millisecondes"""
    if isinstance(v, (int, float)) and v > 0:
        return int(v if v > 1e11 else v * 1000)
    try:
        return int(dt.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:
        return None


def relais(chemin, lecteur=None):
    try:
        if lecteur:
            return lecteur(chemin)
        with urllib.request.urlopen(urllib.request.Request(RELAIS + chemin, headers={"User-Agent": "perps-collector"}), timeout=20) as r:
            return json.loads(r.read())
    except Exception:
        return {}


def sources(F, R, DEP, OFF, FST, now):
    """clé → (dernière lecture réussie ou None, délai normal en minutes, raison). La raison ne sert que si la lecture n'a pas réussi à ce passage."""
    E = F.get("errors") or {}
    passage = ms(F.get("generated"))
    ligne = {r.get("k"): r for r in ((F.get("status") or {}).get("rows") or [])}
    bloc = lambda k: ms((F.get(k) or {}).get("at")) if isinstance(F.get(k), dict) else None
    st, src = R.get("st") or {}, DEP.get("src") or {}
    dep = lambda k: (ms((src.get(k) or {}).get("ok")), 60, (src.get(k) or {}).get("err"))
    o = OFF.get("st") or {}

    def off(k):  # documents officiels lus par le relais : état noté toutes les 20 min, dernière réussite gardée
        x = o.get(k) or {}
        return (ms(x.get("t")) if x.get("ok") else ms(x.get("last"))), 60, (None if x.get("ok") else f"refus {x.get('code') or x.get('err') or ''}".strip())

    def rang(k, lim):
        x = ligne.get(k) or {}
        return (ms(x.get("at")) if x.get("at") and not (x.get("err") and x.get("lvl") == "erreur") else None), lim, x.get("err")
    sec = F.get("sec") or {}
    xl = ligne.get("x") or {}
    n_st = sum(1 for k in E if k.startswith("stocktwits:"))
    pages = [x for x in (bloc("predict"), bloc("pmk")) if x]
    return {
        "col": (passage, 45, None),
        "st": (ms(st.get("_sug_ok")) if n_st < 6 else None, 60, f"{n_st} lectures refusées" if n_st else None),
        "bs": (ms((R.get("bluesky") or {}).get("ok")), 75, (R.get("bluesky") or {}).get("err")),
        "xr": (ms((R.get("tree") or {}).get("ok")), 130, (R.get("tree") or {}).get("err")),
        "tp": (passage if F.get("trump") and not E.get("trump") else None, 60, E.get("trump")),
        "wg": dep("WatcherGuru"), "fj": dep("FinancialJuice"), "zh": dep("zerohedge"),
        "tw": (ms(xl.get("at")), 120, xl.get("err")),
        "gn": (bloc("gnews"), 150, None),
        "se": off("sec"), "prn": off("prn"), "gnw": off("gnw"), "bw": off("bw"),
        "fd": (passage if F.get("fed") and not E.get("fed") else None, 60, E.get("fed")),
        "gd": (ms(F.get("risks_at")), 180, F.get("risks_why")),
        "sd": (ms(sec.get("at")) if not sec.get("blocked") and not sec.get("why") else None, 200, sec.get("why")),
        "cr": rang("cours", 45), "no": rang("notes", 720), "ob": rang("analystes", 1560),
        "pm": (max(pages) if pages else None, 90, None),
        "pj": (bloc("proj"), 45, None), "pb": (bloc("proba"), 60, None), "fi": (bloc("setups"), 60, None), "sg": (bloc("signals"), 60, None), "ra": (bloc("radar"), 60, None),
        "al": (ms(F.get("danger_at")), 45, None), "re": (bloc("react"), 60, None), "ch": (bloc("chronos"), 180, None), "jo": (bloc("scen_cal"), 60, None),
        "ral": (ms(FST.get("run")), 45, None),
    }


def etat(age, lim):
    """seule compte la dernière lecture réussie : un refus isolé n'est pas une panne"""
    return "panne" if age is None or age > 3 * lim else "retard" if age > lim else "ok"


def calcule(F, S, R, DEP, OFF, FST, now):
    jour = lambda t: dt.datetime.fromtimestamp(t / 1000, PARIS).strftime("%Y-%m-%d")
    auj = jour(now)
    suite = [(dt.datetime.fromtimestamp(now / 1000, PARIS) - dt.timedelta(days=k)).strftime("%Y-%m-%d") for k in range(JOURS - 1, -1, -1)]
    by = S.setdefault("by", {})
    out = {}
    vus = sources(F, R, DEP, OFF, FST, now)
    for k, (t, lim, raison) in vus.items():
        x = by.setdefault(k, {})
        if t and t <= now + 5 * 60000:
            x["ok"] = max(t, x.get("ok") or 0)
        ok = x.get("ok")
        e = etat((now - ok) / 60000 if ok else None, lim)
        if e == "panne":
            x.setdefault("dep", ok or now)  # début : juste après la dernière lecture réussie
        elif e == "ok":
            x.pop("dep", None)
            x.pop("avant", None)
        J = x.setdefault("j", {})
        n, b = J.get(auj) if isinstance(J.get(auj), list) else (0, 0)
        J[auj] = [n + 1, b + (1 if e == "ok" else .5 if e == "retard" else 0)]
        for d in list(J):
            if d < suite[0]:
                del J[d]
        x["e"] = e
        bar = lambda v: " " if v is None else v if isinstance(v, str) else "." if v[1] / v[0] >= .85 else "x" if v[1] / v[0] <= .2 else "o"
        o = {"e": e, "ok": ok, "l": lim}
        if e != "ok":
            o["d"] = "".join(bar(J.get(d)) for d in suite)
            if x.get("dep"):
                o["dep"] = x["dep"]
            if x.get("avant"):
                o["avant"] = 1  # la panne a commencé avant le début du relevé
            if raison:
                o["err"] = str(raison)[:140]
        out[k] = o
    for k in list(by):
        if k not in vus:
            del by[k]
    return out


def main():
    F = jload(F_FEED, None)
    if not F:
        return
    now = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    S = jload(F_SANTE, {})
    out = calcule(F, S, jload("data/reseaux.json", {}), jload("data/depeches.json", {}), relais("off"), relais("status"), now)
    F2 = jload(F_FEED, None) or F
    F2["sante"] = {"at": now, "by": out}
    jsave(F_FEED, F2)
    S["at"] = now
    jsave(F_SANTE, S)
    ko = [k for k, v in out.items() if v["e"] == "panne"]
    print("santé :", len(out), "sources ·", len(ko), "en panne", ko, "· en retard", [k for k, v in out.items() if v["e"] == "retard"])


if __name__ == "__main__":
    main()
