"""Réaction du prix aux news, avec apprentissage : pour chaque alerte (collecteur et voie rapide) et chaque titre de presse
sur un actif suivi, le prix du perp au moment de la news puis 15 min, 1 h, 4 h et 1 jour après. Les statistiques par type
de news (catégorie d'alerte, source de presse) se mettent à jour à chaque passage : ampleur habituelle, part des cas où le
prix est allé dans le sens annoncé. Le dashboard s'en sert pour peser les news. Écrit data/react.json et feed.react."""
try:
    import jsonsain  # noqa: F401
except Exception:
    pass
import json, os, re, time, urllib.request
import statistics as st

NOW = int(time.time() * 1000)
M = 60000
HZ = {"15m": 15, "1h": 60, "4h": 240, "1j": 1440}
FLASH = "https://perps-flash.cryptoradar-pilot.workers.dev/"
MAXREQ = 30


def jload(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def jsave(p, o):
    json.dump(o, open(p + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(p + ".tmp", p)


def post(body):
    r = urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=25) as x:
        return json.loads(x.read())


try:
    from danger import classify as _cls  # mêmes règles que les alertes, pour donner un sens aux titres de presse
except Exception:
    _cls = None


def press_dir(title):
    if not _cls:
        return 0, ""
    try:
        r = _cls({"en": title, "fr": ""})
        cats = r.get("cats") or []
        if r.get("clear"):
            return 1, "cleared"
        if cats and not r.get("deny"):
            top = sorted(cats, key=lambda x: -x[2])[0]  # (catégorie, famille, gravité, sens)
            return (1 if top[3] > 0 else -1), top[0]
    except Exception:
        pass
    return 0, ""


def main():
    F = jload("data/feed.json", None)
    if not F:
        return
    D = jload("data/react.json", {"ev": {}})
    EV = D["ev"]
    names = {}
    for c in ((F.get("proj") or {}).get("by") or {}):
        if c.startswith("xyz:"):
            names[c.split(":")[1]] = c
    # 1) nouvelles alertes (collecteur)
    for a in F.get("danger") or []:
        try:
            if a.get("denied"):
                continue
            c = a.get("coin") or ("xyz:" + a["asset"])
            k = "A:" + str(a["id"])
            if k in EV:
                continue
            kind = a.get("kind") or ("good" if (a.get("dir") or -1) > 0 else "bad")
            EV[k] = {"c": c, "t": int(a.get("first") or a.get("det")), "type": "alerte", "kind": kind, "cat": a.get("cat") or "",
                     "dir": 1 if kind == "good" else -1, "src": "collecteur", "head": str(a.get("head") or "")[:200], "url": a.get("url"), "m": {}}
        except Exception:
            continue
    # 2) voie rapide (Cloudflare)
    try:
        req = urllib.request.Request(FLASH, headers={"User-Agent": "perps-collector"})
        fl = json.loads(urllib.request.urlopen(req, timeout=15).read())
    except Exception:
        fl = []
    for a in fl if isinstance(fl, list) else []:
        try:
            k = "F:" + str(a["id"])
            c = "xyz:" + str(a["asset"])
            if k in EV or c.split(":")[1] not in names:
                continue
            kind = a.get("kind") or "bad"
            EV[k] = {"c": c, "t": int(a["first"]), "type": "voie rapide", "kind": kind, "cat": a.get("cat") or "", "dir": 1 if kind == "good" else -1,
                     "src": str((a.get("srcs") or [a.get("src") or ""])[0])[:40], "head": str(a.get("head") or "")[:200], "url": a.get("url"), "m": {}}
        except Exception:
            continue
    # 3) titres de presse
    for sym, rows in ((F.get("gnews") or {}).get("by") or {}).items():
        c = names.get(sym)
        if not c:
            continue
        for r in rows or []:
            try:
                t = int(r["t"])
                if NOW - t > 3 * 86400000:
                    continue
                title = str(r.get("title") or "")
                k = "P:" + sym + ":" + re.sub(r"\W+", "", title.lower())[:60]
                if k in EV:
                    continue
                d, cat = press_dir(title)
                EV[k] = {"c": c, "t": t, "type": "presse", "kind": "good" if d > 0 else "bad" if d < 0 else "", "cat": cat, "dir": d,
                         "src": str(r.get("src") or "presse")[:30], "head": title[:200], "url": r.get("url"), "m": {}}
            except Exception:
                continue
    # 4) prix après la news (une relecture par palier atteint : 1 h, 4 h, 1 jour)
    nreq = 0
    todo = sorted([(k, e) for k, e in EV.items() if not e.get("done")], key=lambda x: -x[1]["t"])
    for k, e in todo:
        age = (NOW - e["t"]) / M
        if age < 20:
            continue
        need = max([h for h, mins in HZ.items() if age >= mins + 5] or ["15m"], key=lambda h: HZ[h])
        if e.get("lvl") == need:
            continue
        if nreq >= MAXREQ:
            break
        try:
            cs = post({"type": "candleSnapshot", "req": {"coin": e["c"], "interval": "15m", "startTime": e["t"] - 86400000, "endTime": min(NOW, e["t"] + 1500 * M)}})
            nreq += 1
            time.sleep(0.35)
        except Exception:
            continue
        cs = [(int(x["t"]), float(x["c"])) for x in cs or []]
        if len(cs) < 10:
            continue
        before = [x for x in cs if x[0] + 15 * M <= e["t"]]
        if not before:
            continue
        p0 = before[-1][1]
        e["p0"] = p0
        for h, mins in HZ.items():
            tt = e["t"] + mins * M
            aft = [x for x in cs if x[0] + 15 * M <= tt + 1]
            if age >= mins + 5 and aft and aft[-1][0] + 15 * M > e["t"]:
                e["m"][h] = round((aft[-1][1] / p0 - 1) * 100, 3)
        # ampleur habituelle d'une heure sur la journée précédente (bruit de fond)
        ret = [abs(before[i][1] / before[i - 4][1] - 1) * 100 for i in range(4, len(before))]
        if len(ret) >= 20:
            e["noise"] = round(st.median(ret), 3)
        e["lvl"] = need
        if need == "1j":
            e["done"] = True
    # ménage : 90 jours
    for k in [k for k, e in EV.items() if NOW - e["t"] > 90 * 86400000]:
        del EV[k]
    # 5) apprentissage : par catégorie d'alerte, par source de presse, par actif
    def grp(key_fn):
        G = {}
        for e in EV.values():
            if "1h" not in e["m"]:
                continue
            key = key_fn(e)
            if not key:
                continue
            G.setdefault(key, []).append(e)
        out = {}
        for key, L in G.items():
            n = len(L)
            m1 = [e["m"]["1h"] for e in L]
            m4 = [e["m"]["4h"] for e in L if "4h" in e["m"]]
            amp = [abs(e["m"]["1h"]) / e["noise"] for e in L if e.get("noise")]
            dirs = [e for e in L if e["dir"]]
            hit = [1 if e["m"]["1h"] * e["dir"] > max(0.1, 0.5 * (e.get("noise") or 0)) else 0 for e in dirs]
            r = {"n": n, "abs1h": round(st.mean(abs(x) for x in m1), 2), "amp": round(st.median(amp), 2) if amp else None}
            if dirs:
                r["nd"] = len(dirs)
                r["hit"] = round(sum(hit) / len(dirs) * 100)
                r["sig1h"] = round(st.mean(e["m"]["1h"] * e["dir"] for e in dirs), 2)
                d4 = [e["m"]["4h"] * e["dir"] for e in dirs if "4h" in e["m"]]
                r["sig4h"] = round(st.mean(d4), 2) if d4 else None
            if m4:
                r["abs4h"] = round(st.mean(abs(x) for x in m4), 2)
            out[key] = r
        return out

    stats = {
        "cat": grp(lambda e: (e["type"] != "presse" or e["cat"]) and (e["cat"] or e["kind"] or None)),
        "src": grp(lambda e: e["src"] if e["type"] == "presse" else None),
        "type": grp(lambda e: e["type"]),
        "asset": grp(lambda e: e["c"]),
    }
    learn = {}
    for cat, r in stats["cat"].items():
        if r.get("nd", 0) >= 15:
            h = r["hit"]
            learn[cat] = {"w": 1.25 if h >= 60 else 0.6 if h <= 45 else 1.0, "n": r["nd"], "hit": h}
    rows = sorted(EV.items(), key=lambda x: -x[1]["t"])[:80]
    D.update({"ev": EV, "at": NOW})
    jsave("data/react.json", D)
    F2 = jload("data/feed.json", None) or F
    F2["react"] = {"at": NOW, "rows": [dict(id=k, **{x: e.get(x) for x in ("c", "t", "type", "kind", "cat", "dir", "src", "head", "url", "p0", "m", "noise")}) for k, e in rows],
                   "stats": stats, "learn": learn, "n": len(EV),
                   "note": "Prix du perp Hyperliquid (bougies 15 min). Sens juste : le prix a bougé dans le sens de la news au-delà de la moitié du bruit habituel d'une heure. Poids appris à partir de 15 cas par type."}
    jsave("data/feed.json", F2)
    print("react:", len(EV), "news suivies ;", nreq, "relectures ;", len(learn), "types appris")


if __name__ == "__main__":
    main()
