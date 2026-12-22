"""Essai hors production (branche reseaux-essai) : lance la vraie collecte avec le nouveau module « Réseaux » et compte ce que la page affichera. N'enregistre rien sur main."""
import collections
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import time

UTC = dt.timezone.utc
AV = json.load(open("data/feed.json", encoding="utf-8"))
shutil.copy("data/feed.json", "/tmp/avant.json")


def lance(n, *a, t=600):
    t0 = time.time()
    r = subprocess.run(["python", n, *a], capture_output=True, text=True, timeout=t)
    print(f"--- {n} : code {r.returncode} en {time.time() - t0:.0f} s"); print((r.stdout + r.stderr)[-700:])


def bilan(F, titre):
    now = dt.datetime.now(UTC)
    age = lambda t: (now - dt.datetime.fromisoformat(str(t).replace("Z", "+00:00")).astimezone(UTC)).total_seconds() / 3600
    X, S = F.get("x") or {}, F.get("stocktwits") or {}
    acc = [t for L in (X.get("accounts") or {}).values() for t in L]
    print("=====", titre, "· feed", os.path.getsize("data/feed.json") // 1024, "ko · stocktwits", len(json.dumps(S, ensure_ascii=False)) // 1024, "ko · x", len(json.dumps(X, ensure_ascii=False)) // 1024, "ko")
    M = [str(c).split(":")[-1] for c in (F.get("proj") or {}).get("by") or {}]
    tot = vide = 0
    for s in M:
        st = [t for t in S.get(s) or [] if (t.get("fol") or 0) >= 1000]
        nm = re.compile(r"\$" + s + r"\b", re.I)
        tk = (X.get("tickers") or {}).get(s) or []
        xx = {t.get("url"): t for t in tk + [t for t in acc if nm.search(t.get("fr") or "")]}
        x = list(xx.values())[:12]
        n = len(st) + len(x)
        tot += n; vide += n == 0
        A = [age(t["t"]) for t in st + x]
        print(f"{s:9} affichés {n:3} = StockTwits {len(st):2} + X/Bluesky/dépêches {len(x):2} | le plus récent {min(A):.1f} h" if A else f"{s:9} VIDE", "|", " ".join(sorted({t['h'] for t in x})[:6]), "| traduits", sum(1 for t in st + x if t.get("o_fr")))
    print(titre, ": total", tot, "messages ·", vide, "marché(s) vide(s) sur", len(M))


bilan(AV, "AVANT")
lance("collect.py")
F = json.load(open("data/feed.json", encoding="utf-8"))
F.setdefault("proj", AV.get("proj"))
bilan(F, "APRES")
print("erreurs :", json.dumps({k: v for k, v in (F.get("errors") or {}).items() if "callpx" not in k}, ensure_ascii=False)[:900])
E = json.load(open("data/reseaux.json", encoding="utf-8"))
print("état :", {k: {q: v for q, v in E[k].items() if q != "rows"} for k in ("tree", "bluesky")}, {k: v for k, v in E["st"].items() if k.startswith("_")}, "404 :", [k for k, v in E["st"].items() if isinstance(v, dict) and v.get("err") == 404], "· taille", os.path.getsize("data/reseaux.json") // 1024, "ko")
print("exemples X / Bluesky :")
for s in ("NVDA", "TSLA", "SP500", "CL", "HYPE", "COIN", "SPCX"):
    for t in ((F.get("x") or {}).get("tickers") or {}).get(s, [])[:4]:
        print("  ", s, "@" + t["h"], t.get("via") or "X", t["t"][5:16], "|", (t.get("fr") or "")[:120])
print("exemples StockTwits :")
for s in ("NVDA", "SNDK", "GOLD", "BTC", "SP500"):
    for t in F["stocktwits"].get(s, [])[:5]:
        print("  ", s, "@" + t["h"], t["fol"], "♥", t["eng"], t["t"][5:16], "|", (t.get("fr") or "")[:120].replace("\n", " "))
# alertes : mêmes entrées qu'en production, avant puis après
json.dump(F, open("data/feed.json", "w", encoding="utf-8"), ensure_ascii=False)
AL = lambda D: [(a.get("asset"), a.get("cat"), a.get("kind"), a.get("lvl") or a.get("sev")) for a in ((D.get("danger") or {}).get("alerts") or (D.get("danger") if isinstance(D.get("danger"), list) else []) or [])]
print("alertes avant :", AL(AV)[:30])
lance("danger.py")
print("alertes après :", AL(json.load(open("data/feed.json", encoding="utf-8")))[:30])
t0 = time.time(); lance("collect.py"); G = json.load(open("data/feed.json", encoding="utf-8")); G.setdefault("proj", AV.get("proj")); bilan(G, "DEUXIEME PASSAGE")
E = json.load(open("data/reseaux.json", encoding="utf-8")); print("fils relus au 2e passage :", E["st"].get("_lus"))
os.makedirs("research", exist_ok=True)
