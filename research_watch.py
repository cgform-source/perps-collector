"""Recherche C10, hors production : relève toutes les heures les positions ouvertes d'une liste de portefeuilles publics
Hyperliquid et note chaque ouverture, renforcement, allègement ou fermeture. Sert à vérifier, sur des entrées jamais vues,
si le prix part ensuite dans leur sens. Aucun effet sur le collecteur ni sur le dashboard.
Lit et écrit research/watch_state.json et research/watch_log.jsonl.gz (branche research-data)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import gzip, json, os, sys, time
import trader

GROUPS = {k: v for k, v in json.load(open("research_wallets.json")).items() if not k.startswith("_")}
DEXES = ["", "xyz"]
os.makedirs("research", exist_ok=True)
SP, LP = "research/watch_state.json", "research/watch_log.jsonl.gz"
try:
    prev = json.load(open(SP))
except Exception:
    prev = {}
now = int(time.time() * 1000)
cur, events, fails = {}, [], 0
for grp, addrs in GROUPS.items():
    for a in addrs:
        pos = {}
        ok = True
        for dex in DEXES:
            body = {"type": "clearinghouseState", "user": a}
            if dex:
                body["dex"] = dex
            try:
                d = trader.post(body, timeout=20)
            except Exception as e:
                print("  échec", a[:10], dex or "hl", type(e).__name__, flush=True)
                ok = False
                fails += 1
                break
            for p in (d or {}).get("assetPositions", []):
                q = p.get("position") or {}
                try:
                    sz = float(q.get("szi") or 0)
                except ValueError:
                    continue
                if sz:
                    pos[q["coin"]] = {"sz": sz, "px": float(q.get("entryPx") or 0), "v": abs(float(q.get("positionValue") or 0))}
            time.sleep(0.4)
        if not ok:
            if a in prev:
                cur[a] = prev[a]  # on garde l'état précédent : pas de fausse fermeture
            continue
        cur[a] = pos
        if a not in prev:
            continue  # premier relevé : référence, aucun événement
        old = prev[a]
        for c in set(old) | set(pos):
            o, n = old.get(c, {}).get("sz", 0.0), pos.get(c, {}).get("sz", 0.0)
            if o == n:
                continue
            if o == 0:
                kind = "ouvre"
            elif n == 0:
                kind = "ferme"
            elif (o > 0) != (n > 0):
                kind = "retourne"
            elif abs(n) > abs(o):
                kind = "renforce"
            else:
                kind = "allège"
            events.append({"t": now, "g": grp, "w": a, "c": c, "k": kind, "de": o, "a": n,
                           "px": (pos.get(c) or old.get(c) or {}).get("px"), "v": (pos.get(c) or {}).get("v", 0)})
if fails > len(cur) and not cur:
    print("aucune réponse, rien écrit")
    sys.exit(0)
json.dump(cur, open(SP, "w"), separators=(",", ":"))
if events:
    with gzip.open(LP, "at") as f:
        for e in events:
            f.write(json.dumps(e, separators=(",", ":")) + "\n")
print(len(cur), "portefeuilles,", len(events), "changements,", fails, "échecs")
