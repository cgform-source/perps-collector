"""Essai hors production : le compte Bluesky officiel de Watcher Guru (identifiant = son nom de domaine) peut-il remplacer l'aperçu Telegram ?
N'affiche que des comptages et des délais."""
import json, re, datetime as dt, urllib.request, collections
UA = {"User-Agent": "Mozilla/5.0 (compatible; perps-dashboard-collector/1.0)", "Accept": "application/json"}


def lire(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=25) as r:
        return r.read(8_000_000).decode("utf-8", "replace"), dict(r.headers)


def quand(s):
    return dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", str(s)).replace("Z", "+00:00"))


now = dt.datetime.now(dt.timezone.utc)
try:
    p = json.loads(lire("https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=watcher.guru")[0])
    print("profil", {k: p.get(k) for k in ("handle", "displayName", "followersCount", "postsCount", "createdAt", "did")}, "vérification", json.dumps(p.get("verification"))[:200], "étiquettes", p.get("labels"))
    print("description :", str(p.get("description"))[:200])
except Exception as e:
    print("profil", type(e).__name__, e)
try:
    print("domaine → identité :", lire("https://watcher.guru/.well-known/atproto-did")[0][:80])
except Exception as e:
    print("fichier d'identité sur le domaine :", type(e).__name__, getattr(e, "code", ""))
try:
    d = json.loads(lire("https://dns.google/resolve?name=_atproto.watcher.guru&type=TXT")[0])
    print("preuve dans le nom de domaine :", [a.get("data") for a in d.get("Answer") or []])
except Exception as e:
    print("dns", type(e).__name__)
B, cur = [], None
for _ in range(3):
    d = json.loads(lire("https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor=watcher.guru&limit=100&filter=posts_no_replies" + ("&cursor=" + cur if cur else ""))[0])
    for f in d.get("feed") or []:
        q = f["post"]
        if (f.get("reason") or {}).get("$type", "").endswith("reasonRepost") or q["author"]["handle"] != "watcher.guru":
            continue
        B.append((quand(q["record"]["createdAt"]), quand(q["indexedAt"]), q["record"].get("text") or "", q["uri"], (q.get("embed") or {}).get("$type")))
    cur = d.get("cursor")
    if not cur:
        break
B.sort(reverse=True)
print("messages Bluesky lus", len(B), "· dernier il y a", round((now - B[0][0]).total_seconds() / 60), "min · plus ancien il y a", round((now - B[-1][0]).total_seconds() / 3600), "h")
print("par jour", sorted(collections.Counter(b[0].strftime("%d/%m") for b in B).items())[-10:])
print("vides", sum(1 for b in B if len(b[2]) < 12), "· avec « JUST IN / BREAKING »", sum(1 for b in B if re.match(r"\s*(JUST IN|BREAKING|NEW|UPDATE)", b[2], re.I)), "· pièces jointes", collections.Counter(b[4] for b in B).most_common(4))
cle = lambda t: re.sub(r"[^a-z0-9]+", "", re.sub(r"^\s*(?:JUST IN|BREAKING|NEW|UPDATE)\s*:\s*", "", re.sub(r"[^\x00-\x7f]+", "", t), flags=re.I).lower())[:45]
TG = [r for r in json.load(open("data/depeches.json"))["rows"] if r["h"] == "WatcherGuru"]
D = json.load(open("data/depeches.json"))
print("Telegram : dépêches gardées (18 h)", len(TG), "état", D["src"].get("WatcherGuru"))
K = {cle(b[2]): b for b in B}
com, ret = 0, []
for r in TG:
    b = K.get(cle(r["fr"]))
    if b:
        com += 1
        ret.append((b[0] - quand(r["t"])).total_seconds())
ret.sort()
print("dépêches Telegram retrouvées sur Bluesky", com, "/", len(TG), "· écart en secondes (Bluesky moins Telegram) : milieu", ret[len(ret) // 2] if ret else None, "· extrêmes", (ret[0], ret[-1]) if ret else None)
lim = now - dt.timedelta(hours=18)
KT = {cle(r["fr"]) for r in TG}
rec = [b for b in B if b[0] > lim]
print("Bluesky sur 18 h", len(rec), "· absents de Telegram", sum(1 for b in rec if cle(b[2]) not in KT))
print("écart entre publication et indexation (s)", sorted(round((b[1] - b[0]).total_seconds(), 1) for b in B)[len(B) // 2])
for u in ("https://bsky.app/profile/watcher.guru/rss", "https://watcher.guru/news/feed", "https://watcher.guru/feed"):
    try:
        t, h = lire(u)
        it = re.findall(r"<item\b", t)
        dd = re.findall(r"<pubDate>(.*?)</pubDate>", t)
        print(u, "lignes", len(it), "dernière", dd[1 if len(dd) > len(it) else 0] if dd else None, "taille", len(t), h.get("Content-Type"))
    except Exception as e:
        print(u, type(e).__name__, getattr(e, "code", ""))
