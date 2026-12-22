"""Essai hors production : que peut apporter Bluesky (service officiel, gratuit, sans compte) à la place de X ?

A. comptes d'actualité et de marché : existent-ils, sont-ils actifs, combien de messages par jour ?
B. influenceurs suivis sur X : lesquels ont un compte Bluesky du même nom, encore actif ?
C. recherche par symbole ($AAPL) : le service répond-il sans compte ?
D. flux en direct officiel (Jetstream) : combien de messages citent un symbole suivi, par heure ?
N'écrit que des comptages dans research/bsky.json. N'interroge jamais X."""
import collections
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = {"User-Agent": "perps-dashboard-collector/1.0", "Accept": "application/json"}
API = "https://public.api.bsky.app/xrpc/"
API2 = "https://api.bsky.app/xrpc/"
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
R = {"at": NOW.strftime("%Y-%m-%dT%H:%M:%SZ")}


def get(base, methode, params, timeout=20):
    u = base + methode + "?" + urllib.parse.urlencode(params, doseq=True)
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace")), 200
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(20)
                continue
            return None, e.code
        except Exception as e:
            err = type(e).__name__
            time.sleep(1 + i)
    return None, err if "err" in dir() else 429


def quand(t):
    try:
        return dt.datetime.fromisoformat(str(t).replace("Z", "+00:00")).astimezone(UTC)
    except Exception:
        return None


def activite(h):
    j, c = get(API, "app.bsky.feed.getAuthorFeed", {"actor": h, "limit": 100, "filter": "posts_no_replies"})
    if not j:
        return {"err": c}
    T = []
    for f in j.get("feed") or []:
        if f.get("reason"):
            continue
        t = quand(((f.get("post") or {}).get("record") or {}).get("createdAt"))
        if t:
            T.append(t)
    T.sort(reverse=True)
    if not T:
        return {"n24": 0, "n7": 0, "age_h": None}
    span = max((T[0] - T[-1]).total_seconds() / 86400, 0.04)
    return {"n24": sum(1 for t in T if (NOW - t).total_seconds() < 86400), "n7": sum(1 for t in T if (NOW - t).total_seconds() < 7 * 86400),
            "age_h": round((NOW - T[0]).total_seconds() / 3600, 1), "par_jour": round(len(T) / span, 1)}


def profils(L):
    out = {}
    for i in range(0, len(L), 25):
        j, c = get(API, "app.bsky.actor.getProfiles", {"actors": L[i:i + 25]})
        for p in (j or {}).get("profiles") or []:
            out[p["handle"].lower()] = p
        if not j:
            print("getProfiles", c)
    return out


# ---------- A. comptes d'actualité et de marché
CAND = """unusualwhales.bsky.social financialjuice.bsky.social livesquawknews.bsky.social watcher.guru fintwitter.bsky.social bloomberg.com cnbc.com
wsj.com yahoofinance.com reuters.com ft.com marketwatch.com barrons.com axios.com trendspider.com downtownjoshbrown.bsky.social
carlquintanilla.bsky.social firstsquawk.bsky.social deitaone.bsky.social walterbloomberg.bsky.social kobeissiletter.bsky.social
thekobeissiletter.bsky.social zerohedge.bsky.social zerohedge.com stocktwits.com stocktwits.bsky.social benzinga.com benzinga.bsky.social investing.com
seekingalpha.com theblock.co coindesk.com cointelegraph.com decrypt.co bitcoinmagazine.com lookonchain.bsky.social hyperliquid.bsky.social
whalealert.bsky.social federalreserve.gov sec.gov bls.gov whitehouse.gov semianalysis.com businessinsider.com forbes.com techmeme.com theinformation.com
nytimes.com apnews.com afp.com economist.com cnn.com politico.com semafor.com bespokeinvest.bsky.social thestalwart.bsky.social earningswhispers.bsky.social
wallstengine.bsky.social sawyermerritt.bsky.social stocknews.bsky.social markets.bloomberg.com opinion.bloomberg.com trending-stocks.bsky.social
trending-finance.bsky.social tradingview.com finviz.com koyfin.com quartr.com thetranscript.bsky.social nvidianews.bsky.social teslarati.com
electrek.co 9to5mac.com theverge.com macrumors.bsky.social optionsflow.bsky.social spotgamma.bsky.social goldmansachs.com deepseek.bsky.social openai.com
anthropic.com nvidia.bsky.social""".split()
RECH = """unusual whales|kobeissi letter|zerohedge|walter bloomberg|deltaone|first squawk|live squawk|financialjuice|watcher guru|stocktwits|benzinga|breaking market news|
market news feed|stock market news|options flow|earnings whispers|wall st engine|evan stock|tree news|tier10k|db news|the block|coindesk|cointelegraph|hyperliquid|
lookonchain|whale alert|crypto news|bitcoin news|semiconductor analyst|dylan patel|jukan|sawyer merritt|tesla news|nvidia news|gurgavin|stock talk|amit investing|
the transcript|quartr|hedgie|mr derivatives|roaring kitty|carl quintanilla|joe weisenthal|bespoke|spotgamma|macro charts|day trader|futures trader|commodities oil news|
gold silver news|fed news|nick timiraos|trump truth social|white house alerts|sec filings bot|insider trades|unusual options|bloomberg news|reuters business|trader|swing trader|
eliz trader|crypto trader|altcoin""".replace("\n", "").split("|")
vus = {}
for h, p in profils(CAND).items():
    vus[h] = p
for q in RECH:
    j, c = get(API, "app.bsky.actor.searchActors", {"q": q.strip(), "limit": 12})
    A = [a["handle"] for a in (j or {}).get("actors") or [] if a["handle"].lower() not in vus]
    vus.update(profils(A))
    if not j:
        print("searchActors", q, c)
gros = sorted(vus.values(), key=lambda p: -(p.get("followersCount") or 0))
R["A"] = []
for p in gros:
    f = p.get("followersCount") or 0
    if f < 1500 and p["handle"].lower() not in CAND:
        continue
    a = activite(p["handle"])
    if a.get("age_h") is None or a["age_h"] > 24 * 10:
        continue
    d = re.sub(r"\s+", " ", (p.get("description") or ""))[:110]
    R["A"].append({"h": p["handle"], "nom": p.get("displayName"), "fol": f, "verif": bool(((p.get("verification") or {}).get("verifiedStatus")) == "valid"), **a, "d": d})
print("=== A. comptes d'actualité et de marché actifs (", len(R["A"]), ")")
for x in R["A"][:170]:
    print(f'{x["h"]:44} abonnés {x["fol"]:>8} {"V" if x["verif"] else " "} 24h {x.get("n24"):>3} · {x.get("par_jour"):>6}/j · dernier il y a {x.get("age_h")} h | {x["nom"]} | {x["d"]}')

# ---------- B. influenceurs suivis sur X
INF = json.load(open("config.json", encoding="utf-8")).get("influencers") or []
norm = lambda s: re.sub(r"[^a-z0-9]", "", str(s).lower())
R["B"] = []
for x in INF:
    j, c = get(API, "app.bsky.actor.searchActors", {"q": x.strip("_"), "limit": 10})
    n = norm(x)
    for a in (j or {}).get("actors") or []:
        h = a["handle"].lower()
        if norm(h.split(".")[0]) == n or norm(h) == n or norm(h.rsplit(".", 1)[0]) == n:
            R["B"].append({"x": x, "h": a["handle"]})
P = profils([b["h"] for b in R["B"]])
for b in R["B"]:
    p = P.get(b["h"].lower()) or {}
    b.update(fol=p.get("followersCount"), posts=p.get("postsCount"), **activite(b["h"]))
R["B"].sort(key=lambda b: -(b.get("fol") or 0))
print("=== B. influenceurs X retrouvés sur Bluesky :", len(R["B"]), "/", len(INF), "· actifs sur 7 jours :", sum(1 for b in R["B"] if b.get("n7")))
for b in R["B"][:60]:
    print(b)

# ---------- C. recherche par symbole sans compte
R["C"] = {}
for base, nom in ((API, "public"), (API2, "api")):
    for q in ("$NVDA", "$TSLA", "$AMD", "$MU", "$BTC", "$PLTR"):
        j, c = get(base, "app.bsky.feed.searchPosts", {"q": q, "sort": "latest", "limit": 100})
        T = [quand((p.get("record") or {}).get("createdAt")) for p in (j or {}).get("posts") or []]
        T = sorted([t for t in T if t], reverse=True)
        R["C"][nom + " " + q] = {"code": c, "n": len(T), "h": round((T[0] - T[-1]).total_seconds() / 3600, 1) if len(T) > 1 else None}
print("=== C. recherche sans compte :", json.dumps(R["C"], ensure_ascii=False))

# ---------- D. flux en direct : rejeu de la dernière heure
try:
    import websocket  # websocket-client
    SYM = set("""NVDA ANT AMD MU SNDK GOOGL GOOG META TSLA MSFT AAPL AMZN PLTR BTC ETH SOL HYPE INTC ORCL COIN HOOD MSTR NFLX CRCL TSM ARM AVGO SPY QQQ GME BABA RIVN
    SPX NDX GLD SLV USO LLY COST IBM CRWV SMCI DELL WDC STX LRCX ASML AMAT QCOM MRVL""".split())
    MIN = int(os.environ.get("BSKY_MIN") or (sys.argv[1] if len(sys.argv) > 1 else 60))
    cur = int((time.time() - MIN * 60) * 1e6)
    t0 = time.time()
    ws = websocket.create_connection(f"wss://jetstream2.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post&cursor={cur}", timeout=25, header=["User-Agent: perps-dashboard-collector/1.0"])
    n = oct_ = 0
    cit, aut, ech, parsym = 0, collections.Counter(), [], collections.Counter()
    fin = time.time() * 1e6
    RX = re.compile(r"(?<![A-Za-z0-9$])\$([A-Za-z]{1,6})\b")
    while time.time() - t0 < 600:
        m = ws.recv()
        oct_ += len(m)
        n += 1
        if '"$' in m or " $" in m or "\\n$" in m:
            e = json.loads(m)
            r = ((e.get("commit") or {}).get("record")) or {}
            tx = r.get("text") or ""
            S = {s.upper() for s in RX.findall(tx)} & SYM
            if S and (e.get("commit") or {}).get("operation") == "create":
                cit += 1
                aut[e["did"]] += 1
                for s in S:
                    parsym[s] += 1
                ech.append({"did": e["did"], "rep": bool(r.get("reply")), "lg": r.get("langs"), "n": len(tx), "t": tx[:150].replace("\n", " ")})
        if n % 2000 == 0 and json.loads(m).get("time_us", 0) >= fin - 2e6:
            break
    ws.close()
    R["D"] = {"minutes": MIN, "lus": n, "Mo": round(oct_ / 1e6, 1), "s": round(time.time() - t0, 1), "citent": cit, "auteurs": len(aut),
              "bavards": aut.most_common(8), "sym": parsym.most_common(40)}
    print("=== D. flux en direct :", json.dumps(R["D"], ensure_ascii=False))
    for x in ech[:: max(1, len(ech) // 45)][:45]:
        print("   ·", x["lg"], "réponse" if x["rep"] else "", x["t"])
except Exception as e:
    R["D"] = {"err": f"{type(e).__name__}: {e}"[:200]}
    print("=== D.", R["D"])

os.makedirs("research", exist_ok=True)
json.dump(R, open("research/bsky.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
