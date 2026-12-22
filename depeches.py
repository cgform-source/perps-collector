"""Dépêches lues à leur source officielle, gratuites et sans compte (22 déc. 2026).

X refuse presque toutes les lectures du compte secondaire depuis le 10 déc. au soir : ces flux publics prennent le relais.
- FinancialJuice : flux RSS officiel (dépêches de marché en direct)
- Watcher Guru : son compte Bluesky officiel (l'identifiant est son nom de domaine, vérifié par Bluesky). Mêmes messages que sur Telegram,
  à la même seconde ; Telegram n'est plus lu, ses conditions interdisent la lecture par un programme
- ZeroHedge : flux RSS officiel de son site
Ne jamais lire de chaîne Telegram. Chaque source est indépendante : si l'une ne répond pas, ses dépêches déjà lues restent (18 h).
"""
import datetime as dt
import html
import json
import re
import urllib.request
from email.utils import parsedate_to_datetime

F_DEP = "data/depeches.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; perps-dashboard-collector/1.0)"}
GARDE_H = 18      # âge maximum d'une dépêche, en heures
MAX_SRC = 90      # nombre maximum gardé par source
# tableaux et analyses réservées : pas des dépêches
NON = re.compile(r"FJElite|Interest Rate Probabilit|Implied Volatilit|Correlation Matrix|Currency Strength Chart|Options? Expir(?:y|ies)|"
                 r"^\s*(?:FX|Forex|Commodities|US|EU|UK|Asia\w*)\s+(?:Options?|Market Wrap|Economic Calendar)", re.I)
EMOJI = re.compile("[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\uFE0F\u200D\u20E3]+")


# rubriques de ZeroHedge utiles aux marchés (ni politique intérieure, ni faits divers)
ZH_RUB = re.compile(r"zerohedge\.com/(?:markets|economics|energy|commodities|crypto|technology|ai|the-market-ear)/", re.I)


def lire(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read(3_000_000).decode("utf-8-sig", "replace")


def _net(t):
    t = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", str(t or ""), flags=re.I)))
    return re.sub(r"[ \t]*\n\s*", "\n", re.sub(r"[ \t]+", " ", EMOJI.sub("", t))).strip()


def _balise(x, nom):
    m = re.search(rf"<{nom}\b[^>]*>(.*?)</{nom}>", x, re.S | re.I)
    v = m.group(1).strip() if m else ""
    return re.sub(r"^<!\[CDATA\[(.*?)\]\]>$", r"\1", v, flags=re.S)


def rss(txt, h, coupe="", garde=None):
    out = []
    for x in re.findall(r"<item\b[^>]*>(.*?)</item>", txt, re.S | re.I)[:150]:
        ti, ln = _net(html.unescape(_balise(x, "title"))), html.unescape(_balise(x, "link")).strip()
        if coupe and ti.startswith(coupe):
            ti = ti[len(coupe):].strip()
        try:
            t = parsedate_to_datetime(_balise(x, "pubDate")).astimezone(dt.timezone.utc)
        except Exception:
            continue
        if len(ti) < 12 or not ln.startswith("https://") or NON.search(ti) or (garde and not garde.search(ln)):
            continue
        out.append({"h": h, "t": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "url": ln.split("?xy=")[0], "fr": ti[:400]})
    return out


WG_ID = "did:plc:3h2ole6by5d5l6wz3ijrixz4"   # identité permanente du compte ; le nom de domaine watcher.guru la confirme (enregistrement _atproto)


def bluesky(txt, h, ident, nom):
    """Messages d'un compte Bluesky (lecture publique et sans compte). Seuls ceux du bon compte, au nom de domaine vérifié, sont gardés."""
    out = []
    for f in json.loads(txt).get("feed") or []:
        p = f.get("post") or {}
        a, r = p.get("author") or {}, p.get("record") or {}
        if f.get("reason") or a.get("did") != ident or a.get("handle") != nom:
            continue
        tx = _net(r.get("text"))
        tx = re.sub(r"\n?\s*(?:Source:\s*WG News Terminal|@WatcherGuru)\s*(?=\n|$)", "", tx, flags=re.I).strip()
        tx = re.sub(r"^(?:JUST IN|BREAKING|NEW|UPDATE)\s*:\s*", "", tx, flags=re.I).strip()
        try:
            q = dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", str(r.get("createdAt"))).replace("Z", "+00:00")).astimezone(dt.timezone.utc)
        except Exception:
            continue
        k = str(p.get("uri") or "").rsplit("/", 1)[-1]
        if len(tx) >= 12 and k:
            out.append({"h": h, "t": q.strftime("%Y-%m-%dT%H:%M:%SZ"), "url": f"https://bsky.app/profile/{nom}/post/{k}", "fr": tx[:400]})
    return out


SOURCES = [
    ("FinancialJuice", "https://www.financialjuice.com/feed.ashx?xy=rss", lambda s: rss(s, "FinancialJuice", "FinancialJuice:")),
    ("WatcherGuru", "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor=" + WG_ID + "&limit=60&filter=posts_no_replies",
     lambda s: bluesky(s, "WatcherGuru", WG_ID, "watcher.guru")),
    ("zerohedge", "https://cms.zerohedge.com/fullrss2.xml", lambda s: rss(s, "zerohedge", garde=ZH_RUB)),
]


def cle(t):
    return re.sub(r"[^a-z0-9]+", "", str(t or "").lower())[:60]


def collecte(maintenant=None, lecteur=lire, chemin=F_DEP):
    """Lit les sources, complète avec les dépêches déjà connues, garde 18 h. Renvoie (dépêches, état par source)."""
    now = maintenant or dt.datetime.now(dt.timezone.utc)
    lim, haut = (now - dt.timedelta(hours=GARDE_H)).strftime("%Y-%m-%dT%H:%M:%SZ"), (now + dt.timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        avant = json.load(open(chemin, encoding="utf-8"))
    except Exception:
        avant = {}
    etat, rows, connus = dict(avant.get("src") or {}), [], [r for r in (avant.get("rows") or []) if isinstance(r, dict)]
    # changement de source : une dépêche déjà connue par son ancien lien Telegram garde ce lien (sinon la même info passerait pour une nouvelle)
    tg = {(r.get("h"), cle(r.get("fr"))) for r in connus if str(r.get("url")).startswith("https://t.me/")}
    for h, url, fn in SOURCES:
        e = dict(etat.get(h) or {})
        try:
            L = fn(lecteur(url))
            if not L:
                raise ValueError("aucune dépêche lisible")
            e.update(ok=now.strftime("%Y-%m-%dT%H:%M:%SZ"), n=len(L))
            e.pop("err", None)
            rows += [r for r in L if (h, cle(r["fr"])) not in tg]
        except Exception as ex:
            e["err"] = f"{type(ex).__name__} {getattr(ex, 'code', '') or str(ex)[:60]}".strip()[:90]
        etat[h] = e
    rows += connus
    vus, out, nb = set(), [], {}
    for r in sorted(rows, key=lambda r: str(r.get("t")), reverse=True):
        k = r.get("url")
        if not k or k in vus or not (lim < str(r.get("t")) <= haut) or nb.get(r["h"], 0) >= MAX_SRC:
            continue
        vus.add(k)
        nb[r["h"]] = nb.get(r["h"], 0) + 1
        out.append({q: r[q] for q in ("h", "t", "url", "fr")})
    try:
        tmp = chemin + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "src": etat, "rows": out}, f, ensure_ascii=False, separators=(",", ":"))
        import os
        os.replace(tmp, chemin)
    except Exception:
        pass
    return out, etat


def melange(tweets, dep):
    """Ajoute les dépêches aux messages de X, sans répéter un texte que X a déjà donné."""
    deja = {cle(t.get("o_fr") or t.get("fr")) for t in tweets if isinstance(t, dict)}
    deja |= {cle(re.sub(r"^\s*(?:JUST IN|BREAKING|NEW|UPDATE)\s*:\s*", "", str(t.get("o_fr") or t.get("fr") or ""), flags=re.I)) for t in tweets if isinstance(t, dict)}
    return [r for r in dep if cle(r["fr"]) not in deja]
