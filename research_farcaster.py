"""Essai hors production : combien des influenceurs suivis publient aussi sur Farcaster (réseau ouvert, lecture sans compte) ?
Documentation : docs.farcaster.xyz/reference/farcaster/api (GET /fc/account-verifications, sans authentification) et docs.pinata.cloud/farcaster/hubs.
N'affiche que des comptages, jamais le contenu des messages."""
import json, re, time, urllib.request, urllib.parse, collections

C = json.load(open("config.json"))
INF = {h.lower().lstrip("@"): h for h in C["influencers"]}
AUTRES = {h.lower().lstrip("@"): h for k in ("accounts", "tick_accounts", "favoris") for h in (C.get(k) or []) if isinstance(h, str)}
print("influenceurs :", len(INF), "· autres comptes de la configuration :", len(AUTRES))


def j(url, essais=3):
    for i in range(essais):
        try:
            r = urllib.request.Request(url, headers={"User-Agent": "perps-collector (essai, lecture publique)", "Accept": "application/json"})
            with urllib.request.urlopen(r, timeout=25) as f:
                return json.loads(f.read())
        except urllib.error.HTTPError as e:
            if e.code == 429 and i + 1 < essais:
                time.sleep(20)
                continue
            raise


# 1. les comptes X vérifiés sur Farcaster
t0, cur, vus, trouves, pages, tailles = time.time(), None, 0, {}, 0, collections.Counter()
err = None
while time.time() - t0 < 1500:
    u = "https://api.farcaster.xyz/fc/account-verifications?platform=x&limit=1000" + ("&cursor=" + urllib.parse.quote(cur) if cur else "")
    try:
        d = j(u)
    except Exception as e:
        err = f"{type(e).__name__} {getattr(e, 'code', '')}"
        break
    V = ((d.get("result") or d).get("verifications")) or []
    pages += 1
    tailles[len(V)] += 1
    vus += len(V)
    for v in V:
        n = str(v.get("platformUsername") or "").lower()
        if n in INF or n in AUTRES:
            trouves.setdefault(n, []).append(v.get("fid"))
    if pages in (1, 2, 10, 50) or pages % 100 == 0:
        print(f"page {pages} : {len(V)} lignes, {vus} vues, {len(trouves)} trouvés, {time.time() - t0:.0f} s")
    cur = ((d.get("next") or {}).get("cursor")) or ((d.get("result") or {}).get("next") or {}).get("cursor")
    if not cur or not V:
        break
    time.sleep(.15)
print("vérifications lues :", vus, "pages", pages, "tailles", tailles.most_common(3), "erreur", err, "fin de liste", not cur, f"{time.time() - t0:.0f} s")
inf = {n: f for n, f in trouves.items() if n in INF}
print("influenceurs trouvés :", len(inf), "/", len(INF), "· autres :", len(trouves) - len(inf))

# 2. leur activité (heure Farcaster : secondes depuis le 1er janvier 2021)
E0 = 1609459200
HUBS = ["https://hub.pinata.cloud", "https://snap.farcaster.xyz:3381", "https://crackle.farcaster.xyz:3381", "https://hoyt.farcaster.xyz:2281", "https://hub.merv.fun"]
hub = None
for h in HUBS:
    try:
        d = j(h + "/v1/castsByFid?fid=3&pageSize=5&reverse=true", 1)
        ts = max([(m.get("data") or {}).get("timestamp") or 0 for m in d.get("messages") or []] or [0])
        print("serveur", h, "répond ·", len(d.get("messages") or []), "messages · dernier il y a", round((time.time() - E0 - ts) / 3600, 1), "h")
        if ts and time.time() - E0 - ts < 20 * 86400 and not hub:
            hub = h
    except Exception as e:
        print("serveur", h, type(e).__name__, getattr(e, "code", ""), str(getattr(e, "reason", ""))[:80])
if hub:
    now = time.time() - E0
    L = []
    for n, fids in sorted(trouves.items()):
        n7 = n30 = tick = 0
        der = 0
        for fid in list(dict.fromkeys(fids))[:3]:
            try:
                d = j(f"{hub}/v1/castsByFid?fid={fid}&pageSize=100&reverse=true")
            except Exception as e:
                print("  ", n, type(e).__name__, getattr(e, "code", ""))
                continue
            for m in d.get("messages") or []:
                x = m.get("data") or {}
                b = x.get("castAddBody") or {}
                if x.get("type") != "MESSAGE_TYPE_CAST_ADD":
                    continue
                a = now - (x.get("timestamp") or 0)
                der = max(der, x.get("timestamp") or 0)
                if a < 7 * 86400:
                    n7 += 1
                if a < 30 * 86400:
                    n30 += 1
                    if re.search(r"\$[A-Za-z][A-Za-z0-9]{1,9}\b", b.get("text") or ""):
                        tick += 1
            time.sleep(.1)
        L.append((n in INF, n30, n7, tick, round((now - der) / 86400) if der else None, n))
    for g, nom in ((True, "influenceurs"), (False, "autres comptes")):
        M = [x for x in L if x[0] == g]
        print(nom, ": trouvés", len(M), "· au moins 1 message en 30 jours :", sum(1 for x in M if x[1]), "· au moins 5 :", sum(1 for x in M if x[1] >= 5), "· au moins 1 message avec un $token en 30 jours :", sum(1 for x in M if x[3]), "· messages avec $token :", sum(x[3] for x in M))
    print("détail (influenceur ?, 30 j, 7 j, avec $token, dernier il y a N jours, compte)")
    for x in sorted(L, reverse=True)[:60]:
        print("  ", x)
