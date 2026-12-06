"""Suivi EN DIRECT, fictif, de la règle « suivre la nuit à l'ouverture » (piste 3 de Luc, 4 déc.) — aucun ordre, aucun montant.
Règle (identique au test research_pistes.py) : pour chaque action xyz cotée à New York (60 plus gros volumes, hors matières
premières / indices / non cotées), mouvement de nuit M = prix à 9 h 30 NY (clôture de la bougie 15 min de 9 h 15) / prix à la
clôture de la veille (bougie de 15 h 45) − 1. Si |M| ≥ 0,5 % : position fictive dans le sens de M à 9 h 30, sortie à 11 h 30 NY
(clôture de la bougie de 11 h 15), frais 0,13 % aller-retour. Résultat par action et moyenne du jour.
Écrit data/nuit.json (public : uniquement des prix de marché)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, urllib.request, urllib.error, datetime as dtm
from zoneinfo import ZoneInfo

URL = "https://api.hyperliquid.xyz/info"
NY = ZoneInfo("America/New_York")
FEE = .0013
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "nuit.json")
NON_ACTIONS = {"GOLD", "SILVER", "CL", "BRENTOIL", "COPPER", "NATGAS", "SP500", "XYZ100", "ANT", "SPCX", "OPENAI", "PLATINUM", "PALLADIUM", "URANIUM", "EUR", "JPY", "DXY"}


def post(b):
    for k in range(5):
        try:
            r = urllib.request.Request(URL, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
            out = json.load(urllib.request.urlopen(r, timeout=20))
            time.sleep(.25)
            return out
        except urllib.error.HTTPError as e:
            if e.code != 429 or k == 4:
                raise
            time.sleep(4 * (k + 1))


def ts(d, h, m):
    return int(dtm.datetime(d.year, d.month, d.day, h, m, tzinfo=NY).timestamp() * 1000)


def main():
    now = dtm.datetime.now(NY)
    try:
        D = json.load(open(PATH))
    except Exception:
        D = {"jours": {}}
    today = now.date()
    key = today.isoformat()
    J = D["jours"].get(key)
    if now.weekday() >= 5 or now.time() < dtm.time(9, 31) or (J and J.get("fini")):
        print("rien à faire", now.strftime("%H:%M"))
        return
    x = post({"type": "metaAndAssetCtxs", "dex": "xyz"})
    act = [u["name"] for u, c in sorted(zip(x[0]["universe"], x[1]), key=lambda z: -float(z[1].get("dayNtlVlm") or 0)) if not u.get("isDelisted")][:60]
    act = [c for c in act if c.split(":")[1] not in NON_ACTIONS]
    J = J or {"signaux": []}
    if not J["signaux"] and not J.get("sans_signal"):
        for c in act:
            try:
                d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "15m", "startTime": int(time.time() * 1000) - 5 * 86400000, "endTime": int(time.time() * 1000)}})
            except Exception as e:
                print(c, e); continue
            T = {int(k["t"]): float(k["c"]) for k in d}
            o = T.get(ts(today, 9, 15))
            prev = today - dtm.timedelta(days=1)
            pc = None
            for _ in range(5):
                if prev.weekday() < 5 and ts(prev, 15, 45) in T:
                    pc = T[ts(prev, 15, 45)]; break
                prev -= dtm.timedelta(days=1)
            if not o or not pc:
                continue
            M = o / pc - 1
            if abs(M) >= .005:
                J["signaux"].append({"c": c, "M": round(M, 5), "sens": 1 if M > 0 else -1, "entree": o})
        if not J["signaux"]:
            J["sans_signal"] = True
        J["at_signaux"] = int(time.time() * 1000)
    if now.time() >= dtm.time(11, 31):
        tot = []
        for s in J["signaux"]:
            try:
                d = post({"type": "candleSnapshot", "req": {"coin": s["c"], "interval": "15m", "startTime": ts(today, 11, 0), "endTime": ts(today, 11, 45)}})
                T = {int(k["t"]): float(k["c"]) for k in d}
                ex = T.get(ts(today, 11, 15))
            except Exception as e:
                print(s["c"], e); ex = None
            if ex:
                s["sortie"] = ex
                s["net"] = round(s["sens"] * (ex / s["entree"] - 1) - FEE, 5)
                tot.append(s["net"])
        if tot or not J["signaux"]:
            J["moy_jour"] = round(sum(tot) / len(tot), 5) if tot else None
            J["fini"] = True
    D["jours"][key] = J
    fin = [j for j in D["jours"].values() if j.get("fini") and j.get("moy_jour") is not None]
    D["bilan"] = {"jours": len(fin), "moy_jour": round(sum(j["moy_jour"] for j in fin) / len(fin), 5) if fin else None,
                  "jours_gagnants": sum(1 for j in fin if j["moy_jour"] > 0), "cumul": round(sum(j["moy_jour"] for j in fin), 5) if fin else 0}
    D["at"] = int(time.time() * 1000)
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    json.dump(D, open(PATH, "w"), separators=(",", ":"))
    print(key, len(J["signaux"]), "signaux", "fini" if J.get("fini") else "en cours", D["bilan"])


if __name__ == "__main__":
    main()
