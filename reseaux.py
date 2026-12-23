"""Messages des réseaux sociaux pour le module « Réseaux » de l'onglet Terminal, sans compte et sans lire X (22 déc. 2026).

Avant : X remplissait presque seul ce module ; StockTwits n'y donnait que les 15 derniers messages de 16 actifs, et le module
ne garde que les comptes de 1 000 abonnés et plus : il restait 0 à 7 messages. Désormais :
- StockTwits, contributeurs reconnus : fil public « suggested » (choisi par StockTwits), lu à chaque passage ;
- StockTwits, un fil par marché : les 43 marchés du tableau de bord ; un marché calme est relu moins souvent ;
- les meilleurs messages restent 48 h (4 jours pour un marché calme) : ils sont repris du feed.json précédent, sans fichier en plus ;
- Tree News (flux public documenté : docs.treeofalpha.com) : vrais messages X et Truth Social de grands comptes (Elon Musk, Trump,
  Maison-Blanche, SEC, Coinbase, Hyperliquid…). Historique lu une fois par heure au plus : leur documentation demande de ne pas
  l'interroger en boucle. Aucun accès à X ;
- Bluesky (service officiel, sans compte) : quelques professionnels des marchés et grandes rédactions, seulement les messages qui
  parlent d'un marché suivi.
Chaque source est indépendante et se coupe dans config.json → "reseaux": {"stocktwits": false, "tree": false, "bluesky": false}."""
import collections
import datetime as dt
import html
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

UTC = dt.timezone.utc
UA = {"User-Agent": "Mozilla/5.0 (compatible; perps-dashboard-collector/1.0)", "Accept": "application/json"}
F_ETAT = "data/reseaux.json"
CRYPTO = {"BTC", "ETH", "SOL", "HYPE", "XRP", "DOGE", "BNB", "SUI", "LINK", "AVAX"}
# marché du tableau de bord → fil StockTwits (les matières premières et les indices passent par leur fonds coté)
FONDS = {"GOLD": "GLD", "SILVER": "SLV", "CL": "USO", "BRENTOIL": "BNO", "COPPER": "CPER", "NATGAS": "UNG", "SP500": "SPY", "XYZ100": "QQQ", "SKHX": "SKHY"}
# autres écritures d'un même marché chez les contributeurs (contrats à terme, indices, fonds voisins)
AUTRES = {"GC_F": "GOLD", "XAUUSD": "GOLD", "IAU": "GOLD", "SI_F": "SILVER", "CL_F": "CL", "WTI": "CL", "USOIL": "CL", "BZ_F": "BRENTOIL", "HG_F": "COPPER", "COPX": "COPPER", "NG_F": "NATGAS",
          "ES_F": "SP500", "SPX": "SP500", "VOO": "SP500", "NQ_F": "XYZ100", "NDX": "XYZ100", "GOOG": "GOOGL"}
BASE = ("NVDA AMD MU SNDK GOOGL META TSLA MSFT AAPL AMZN PLTR ANT AVGO BABA COIN COST CRWV HOOD INTC MSTR NBIS NFLX ORCL SPCX SKHX SKHY "
        "GOLD SILVER CL BRENTOIL COPPER NATGAS SP500 XYZ100 BTC ETH SOL HYPE XRP DOGE BNB SUI LINK AVAX").split()
# nom reconnu dans un texte, quand le symbole n'est pas écrit avec le dollar (mêmes règles prudentes que la voie rapide)
NOMS = {k: re.compile(v, 0 if k in ("AMD", "AAPL", "INTC", "ORCL", "CL", "SP500") else re.I) for k, v in {
    "NVDA": r"\bnvidia\b|jensen\s+huang", "AMD": r"\bAMD\b|Advanced Micro|Lisa Su\b", "MU": r"\bmicron\b", "SNDK": r"\bsandisk\b",
    "GOOGL": r"\bgoogle\b|\balphabet\b", "META": r"meta\s+platforms|\bfacebook\b|\binstagram\b|whatsapp|zuckerberg", "TSLA": r"\btesla\b",
    "MSFT": r"\bmicrosoft\b", "AAPL": r"\bApple\b|\biPhone\b|Tim Cook", "AMZN": r"\bamazon\b", "PLTR": r"\bpalantir\b", "ANT": r"\banthropic\b",
    "AVGO": r"\bbroadcom\b", "BABA": r"\balibaba\b", "COIN": r"\bcoinbase\b", "COST": r"\bcostco\b", "CRWV": r"\bcoreweave\b", "HOOD": r"\brobinhood\b",
    "INTC": r"\bIntel\b(?!\s+(?:agenc|communit|official|report|chief))", "MSTR": r"microstrategy|\bstrategy\s+inc\b|michael\s+saylor", "NBIS": r"\bnebius\b",
    "NFLX": r"\bnetflix\b", "ORCL": r"\bOracle\b(?!\s+(?:price|feed|network|node))", "SPCX": r"\bspace\s?x\b|\bstarship\b|\bstarlink\b",
    "SKHX": r"sk\s*hynix", "SKHY": r"sk\s*hynix",
    "GOLD": r"\bgold\s+(?:price|prices|futures|spot)\b|\bspot\s+gold\b|\bbullion\b|\bgold\s+(?:hits|surges|plunges|tumbles|falls|rises|jumps|soars|record)",
    "SILVER": r"\bsilver\s+(?:price|prices|futures|spot)\b|\bspot\s+silver\b|\bsilver\s+(?:hits|surges|plunges|tumbles|falls|rises|jumps|soars|record)",
    "CL": r"\b[Cc]rude\b|\bWTI\b|\b[Oo]il\s+prices?\b|\bOPEC\b", "BRENTOIL": r"\bbrent\b", "COPPER": r"\bcopper\s+(?:price|prices|futures)\b",
    "NATGAS": r"natural\s+gas\s+(?:price|futures)|\bnat\s*gas\b", "SP500": r"S&P\s*500|\bSPX\b|\bWall Street\b|\bstock market\b|\b[Ss]tocks (?:fall|rise|slide|jump|drop|gain|rally|tumble)",
    "XYZ100": r"nasdaq[\s-]*100|\bNDX\b|nasdaq\s+(?:composite|futures|index)", "BTC": r"\bbitcoin\b", "ETH": r"\bethereum\b", "SOL": r"\bsolana\b",
    "HYPE": r"\bhyperliquid\b", "XRP": r"\bXRP\b|\bripple\b", "DOGE": r"\bdogecoin\b", "BNB": r"\bbnb\s+chain\b|\bbinance\s+coin\b",
    "AVAX": r"\bavalanche\s+(?:network|blockchain|foundation)\b", "LINK": r"\bchainlink\b", "SUI": r"\bsui\s+(?:network|blockchain|foundation)\b"}.items()}
CASH = re.compile(r"(?<![A-Za-z0-9$])\$([A-Za-z]{1,6})(?:\.X)?\b")
PUB = re.compile(r"\b(?:join (?:us|my|our)|discord|telegram|whats\s?app|free trial|link in (?:my )?bio|dm me|sign up|subscribe|my (?:service|newsletter|group|room|course)|"
                 r"promo code|giveaway|airdrop|copy my trades|win rate|https?://t\.me)\b", re.I)
# ---- 23 déc. : le message parle-t-il vraiment de ce marché, ou le cite-t-il seulement en étiquette ? (fonction sujet, même règle dans le relais perps-reseaux)
SUJET = True  # config.json → "reseaux": {"sujet": false} pour revenir à l'ancien tri
CASHTAG = re.compile(r"(?<![A-Za-z0-9$])\$([A-Za-z][A-Za-z0-9_]{0,7})(?:\.[XPCF])?\b")
# marchés jamais suivis ici : s'ils sont nommés et pas celui de la page, le message est hors sujet
AILLEURS = re.compile(r"\b(?:DAX|CAC\s?40|FTSE|Nikkei|Hang\s?Seng|KOSPI|Euro\s?Stoxx|Russell(?:\s?2000)?|Dow\s?Jones|EUR/?USD|USD/?JPY|GBP/?USD|DXY|forex)\b", re.I)
GROSSIER = re.compile(r"\b(?:dicks?|cocks?|puss(?:y|ies)|cunts?|whores?|sluts?|retard(?:s|ed)?|rap(?:e|ed|ist))\b", re.I)  # messages injurieux
VOISIN = {"BABA": re.compile(r"hang\s?seng", re.I), "SKHX": re.compile(r"kospi", re.I), "SKHY": re.compile(r"kospi", re.I)}
# nom ou sigle écrit dans la phrase (sans dollar ni dièse)
SIMPLE = {k: re.compile(v, 0 if k in ("SOL", "HYPE", "SUI") else re.I) for k, v in {
    "BTC": r"\bBTC\b|\bbitcoin\b", "ETH": r"\bETH\b|\bether(?:eum)?\b", "SOL": r"\bSOL\b|\b[Ss]olana\b", "XRP": r"\bXRP\b|\bripple\b", "DOGE": r"\bdoge(?:coin)?\b", "BNB": r"\bBNB\b|\bbinance\b",
    "HYPE": r"\bHYPE\b|\b[Hh]yperliquid\b", "SUI": r"\bSUI\b|\bSui\b", "LINK": r"\bchainlink\b", "AVAX": r"\bAVAX\b|\bavalanche\b", "GOLD": r"\bgold\b|\bGLD\b|\bXAU", "SILVER": r"\bsilver\b|\bSLV\b",
    "CL": r"\bcrude\b|\boil\b|\bWTI\b|\bOPEC\b|\bUSO\b", "BRENTOIL": r"\bbrent\b|\bcrude\b|\boil\b|\bOPEC\b", "COPPER": r"\bcopper\b", "NATGAS": r"\bnat(?:ural)?\s?gas\b|\bUNG\b|\bLNG\b",
    "SP500": r"\bS&P\b|\bSPX\b|\bSPY\b|\bWall Street\b|\bstock market\b|\b(?:US|U\.S\.)\s(?:stocks|equities)\b", "XYZ100": r"\bnasdaq\b|\bNDX\b|\bNQ\b|\bQQQ\b|\btech stocks\b"}.items()}
# un message de secteur compte s'il cite le marché parmi ses 4 premiers symboles (6 au plus) et emploie un mot de ce secteur
SECTEURS = [(set(a.split()), re.compile(b, re.I)) for a, b in (
    ("NVDA AMD MU SNDK AVGO INTC SKHX SKHY", r"\bchips?\b|\bchipmakers?\b|\bsemis?\b|semiconductor|\bexport (?:curbs?|controls?|restrictions?)|\bDRAM\b|\bNAND\b|\bHBM\b|\bfoundry\b|\bGPUs?\b|\bmemory (?:prices?|stocks?|names?|chips?)\b"),
    ("GOOGL META MSFT AMZN ORCL AAPL", r"\bhyperscalers?\b|\bcapex\b|\bbig tech\b|\bmag(?:nificent)?\s?(?:7|seven)\b"),
    ("ANT CRWV NBIS PLTR ORCL", r"\bAI (?:export\w*|regulat\w+|bubble|spending|infrastructure|compute|trade|stocks?|names?|companies|labs?)\b|\bdata ?cent(?:er|re)s?\b|\bneoclouds?\b"),
    ("BTC ETH SOL HYPE XRP DOGE BNB SUI LINK AVAX COIN MSTR", r"\bcryptos?\b|\bcryptocurrenc\w+|\bblockchains?\b|\bstablecoins?\b|\bdigital assets?\b|\baltcoins?\b"),
    ("GOLD SILVER COPPER", r"\bprecious metals?\b|\bbullion\b|\bmetals\b|\bsafe haven"),
    ("CL BRENTOIL NATGAS", r"\benergy\b|\bOPEC\b|\bIran\b|\bMiddle East\b|\bHormuz\b|\brefiner\w+|\bbarrels?\b"),
    ("SP500 XYZ100", r"\bFed\b|\binflation\b|\bCPI\b|\bPCE\b|\bjob(?:s|less)?\b|\binterest rates?\b|\brate cuts?\b|\beconom\w+|\brecession\b|\bvolatility\b|\brally\b|\bbounce\b|\bsqueeze\b|\bbears?\b|\bbulls?\b|\bstocks\b|\bmarkets?\b"
                     r"|\brebalanc\w+|\bhedge funds?\b|\byear[- ]end\b"))]
# fonds et contrats du même marché : un message qui ne cite qu'eux parle bien de lui
PROCHES = {"GOLD": "GDX GDXJ JNUG NUGT DUST SGOL", "SILVER": "SIL SILJ AGQ ZSL PSLV", "CL": "UCO SCO XLE XOP OIH", "BRENTOIL": "UCO SCO XLE XOP OIH", "NATGAS": "BOIL KOLD", "COPPER": "COPX FCX", "BTC": "IBIT GBTC FBTC BITO",
           "ETH": "ETHA ETHE ETHB", "SP500": "SPXL SPXS SPXU IVV DIA IWM VIX UVXY VXX RSP QQQ", "XYZ100": "TQQQ SQQQ QQQM SPY SPX DIA IWM VIX"}
GARDE_H, CALME_H = 48, 96
# Bluesky : professionnels des marchés (tous leurs messages sur un marché suivi) et grandes rédactions
BSKY = ("carlquintanilla.bsky.social mikezaccardi.bsky.social unusualwhales.bsky.social livesquawknews.bsky.social datatrekresearch.bsky.social peark.es "
        "fullcarry.net followtheh.bsky.social librariancapital.bsky.social downtownjoshbrown.bsky.social tker.co traceyryniec.bsky.social trendspider.com "
        "okane.fyi claudia-sahm.bsky.social reuters.com cnbc.com bloomberg.com wsj.com financialtimes.com yahoofinance.com decrypt.co degen.news").split()
# Tree News : comptes X gardés (les annonces des petits projets crypto n'ont pas leur place dans le module)
GRANDS = {x.lower() for x in """elonmusk realDonaldTrump WhiteHouse SECGov ChairmanSelig SenLummis VP EricTrump DonaldJTrumpJr TeamTrump USTreasury SecScottBessent federalreserve CFTC
    HyperliquidX coinbase CoinbaseMarkets CoinbaseAssets brian_armstrong cz_binance binance _RichardTeng heyibinance krakenfx VitalikButerin ethereum solana SolanaFndn Ripple dogecoin
    BNBCHAIN SuiNetwork chainlink avax AVAFoundation circle Tether_to Grayscale saylor Strategy lookonchain whale_alert arkham TheBlockCo WuBlockchain CoinDesk Cointelegraph zachxbt
    nvidia AMD intel MicronTech Tesla SpaceX Apple Microsoft Google amazon Meta AnthropicAI OpenAI sama satyanadella tim_cook LisaSu PalantirTech RobinhoodApp vladtenev CoreWeave stripe""".split()}
# comptes officiels d'un marché : tous leurs messages concernent ce marché
OFFICIEL = {"hyperliquidx": "HYPE", "coinbase": "COIN", "coinbasemarkets": "COIN", "brian_armstrong": "COIN", "vitalikbuterin": "ETH", "ethereum": "ETH", "solana": "SOL", "solanafndn": "SOL",
            "ripple": "XRP", "dogecoin": "DOGE", "bnbchain": "BNB", "suinetwork": "SUI", "chainlink": "LINK", "avax": "AVAX", "avafoundation": "AVAX", "saylor": "MSTR", "strategy": "MSTR",
            "nvidia": "NVDA", "amd": "AMD", "lisasu": "AMD", "intel": "INTC", "microntech": "MU", "tesla": "TSLA", "spacex": "SPCX", "apple": "AAPL", "tim_cook": "AAPL", "microsoft": "MSFT",
            "satyanadella": "MSFT", "google": "GOOGL", "amazon": "AMZN", "meta": "META", "anthropicai": "ANT", "palantirtech": "PLTR", "robinhoodapp": "HOOD", "vladtenev": "HOOD", "coreweave": "CRWV"}


def lire(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.loads(r.read(12_000_000).decode("utf-8", "replace"))


def quand(t):
    try:
        return dt.datetime.fromisoformat(str(t).replace("Z", "+00:00")).astimezone(UTC)
    except Exception:
        return None


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def etat():
    try:
        e = json.load(open(F_ETAT, encoding="utf-8"))
        return e if isinstance(e, dict) else {}
    except Exception:
        return {}


def garder(e):
    tmp = F_ETAT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(e, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, F_ETAT)


def marches(avant):
    """Les marchés du tableau de bord : la liste de base, plus ceux que le tableau de bord suit déjà (projections)."""
    L = list(BASE)
    try:
        for c in ((avant.get("proj") or {}).get("by") or {}):
            s = str(c).split(":")[-1]
            if re.fullmatch(r"[A-Z0-9]{1,8}", s) and s not in L:
                L.append(s)
    except Exception:
        pass
    return L[:80]


def fil(s):
    return FONDS.get(s) or (s + ".X" if s in CRYPTO else s)


# ------------------------------------------------------------------ StockTwits
def propre(t):
    return re.sub(r"[\u2060\u200b-\u200f\u202a-\u202e\ufeff]", "", html.unescape(str(t or ""))).strip()


def ligne_st(m):
    u = m.get("user") or {}
    return {"h": u.get("username") or "?", "fol": u.get("followers") or 0, "t": m.get("created_at"), "eng": (m.get("likes") or {}).get("total") or 0,
            "url": f"https://stocktwits.com/{u.get('username')}/message/{m.get('id')}", "fr": propre(m.get("body"))[:400],
            "tag": {"Bullish": "bull", "Bearish": "bear"}.get((((m.get("entities") or {}).get("sentiment")) or {}).get("basic"), "mix")}


def connue(r):
    """Une ligne du feed.json précédent, débarrassée de ce que danger.py y ajoute (marque d'alerte, sens forcé)."""
    if not isinstance(r, dict) or r.get("alert") or not quand(r.get("t")) or not str(r.get("url") or "").startswith("https://"):
        return None
    r = dict(r)
    if r.pop("dz", None):
        for mk in ("⚠︎", "▲", "▼"):
            if str(r.get("fr", "")).startswith(mk + " "):
                r["fr"] = r["fr"][len(mk) + 1:]
                break
    if "tag0" in r:
        r["tag"] = r.pop("tag0")
    return r


def utile(texte):
    """Un vrai message : du texte, pas une liste de symboles, pas une publicité."""
    t = re.sub(r"https?://\S+", "", CASH.sub("", texte))
    return len(re.sub(r"\s+", " ", t).strip()) >= 25 and len(CASH.findall(texte)) <= 8 and not PUB.search(texte)


def siens(s):
    """Les symboles StockTwits d'un marché : ETH, GLD et GC_F pour l'or…"""
    L = {s, fil(s).replace(".X", "")} | {y for y, z in AUTRES.items() if z == s}
    if s in ("CL", "BRENTOIL"):
        L |= {"USO", "BNO", "CL_F", "WTI", "USOIL", "BZ_F"}
    if s in ("SKHX", "SKHY"):
        L |= {"SKHX", "SKHY"}
    return {x.upper() for x in L}


def sujet(s, texte):
    """Le message parle-t-il vraiment du marché s ? Un simple symbole ajouté à la fin (« DAX's gorgeous uptrend $DAX $ETH.X ») ne suffit pas."""
    if not SUJET:
        return True
    t = re.sub(r"https?://\S+", " ", str(texte or ""))
    if GROSSIER.search(t):
        return False
    L = [(m.group(1).upper(), m.start(), m.end()) for m in CASHTAG.finditer(t)]
    tags = list(dict.fromkeys(x[0] for x in L))
    mots = re.sub(r"[#@][A-Za-z0-9_]+", " ", CASHTAG.sub(" ", t))
    nom = SIMPLE.get(s) or NOMS.get(s)
    if (nom and nom.search(mots)) or (s not in SIMPLE and re.search(r"(?<![$#A-Za-z])(?:" + s + "|" + fil(s) + r")\b", mots)):
        return True  # nommé dans la phrase
    own = siens(s)
    if not own & set(tags) or AILLEURS.search(VOISIN[s].sub(" ", mots) if s in VOISIN else mots):
        return False
    if all(x in own or x in PROCHES.get(s, "").split() for x in tags):
        return True  # seul marché cité
    for x, _, b in L:
        if x in own and re.match(r"\s*[:–-]\s*(?:\S+\s+){2}", t[b:b + 60].split("\n")[0]):
            return True  # une ligne pour lui dans une liste (« 2. $META: … »)
    rang = next(i for i, x in enumerate(tags) if x in own)
    if rang < 4 and len(tags) <= 6 and any(s in a and b.search(mots) for a, b in SECTEURS):
        return True  # message de son secteur
    if L[0][0] in own:  # cité en premier : vrai sujet, sauf dans une liste de symboles
        fin, k = L[0][2], 1
        while k < len(L) and not re.search(r"[A-Za-z0-9]", t[fin:L[k][1]]):
            fin, k = L[k][2], k + 1
        return k == 1 or (k == 2 and len(tags) <= 3)
    # cité au milieu d'une phrase, trois symboles au plus
    return len(tags) <= 3 and any(x in own and all(len(re.findall(r"[A-Za-z]{2,}", CASHTAG.sub(" ", z))) >= 2 for z in (t[:a].split("\n")[-1], t[b:].split("\n")[0])) for x, a, b in L)


def note(r, now):
    a = max((now - quand(r["t"])).total_seconds() / 3600, 0)
    return math.log10((r.get("fol") or 0) + 10) + .55 * math.log2((r.get("eng") or 0) + 1) - a / 10


def stocktwits(avant, erreurs, lecteur=lire, maintenant=None, pause=.35, e=None):
    now = maintenant or dt.datetime.now(UTC)
    neuf = e is None
    e = etat() if neuf else e
    M = marches(avant)
    inv = collections.defaultdict(list)
    for s in M:
        inv[fil(s)].append(s)
    for y, s in AUTRES.items():
        if s in M:
            inv[y].append(s)
    st = e.setdefault("st", {})
    vus = collections.defaultdict(dict)  # marché → {lien: ligne}
    # 1. les meilleurs messages déjà connus
    for s, L in (avant.get("stocktwits") or {}).items():
        for r in L or []:
            r = connue(r)
            if r and (r.get("fol") or 0) >= 300 and utile(str(r.get("o_fr") or r.get("fr") or "")) and sujet(s, r.get("o_fr") or r.get("fr")):
                vus[s][r["url"]] = r

    def ajoute(s, r):
        """Un message relu garde sa traduction ; seuls ses « j'aime » et les abonnés de l'auteur sont mis à jour."""
        a = vus[s].get(r["url"])
        if a:
            a["eng"], a["fol"] = r["eng"], r["fol"]
        else:
            vus[s][r["url"]] = dict(r)
    # 2. les contributeurs reconnus : on remonte jusqu'au dernier message déjà lu (au premier passage : environ une journée)
    dernier, plus, n = int(st.get("_sug") or 0), None, 0
    haut, pages = dernier, (6 if dernier else 40)
    try:
        for _ in range(pages):
            j = lecteur("https://api.stocktwits.com/api/2/streams/suggested.json" + (f"?max={plus}" if plus else ""))
            L = j.get("messages") or []
            for m in L:
                haut = max(haut, int(m.get("id") or 0))
                r = ligne_st(m)
                S = [x.get("symbol") for x in m.get("symbols") or []]
                if len(S) > 8 or not quand(r["t"]) or not utile(r["fr"]):
                    continue
                n += 1
                for s in {s for y in S[:4] for s in inv.get(y, [])} | ({"COPPER"} & set(M) if re.search(r"\bcopper\b", r["fr"], re.I) else set()):
                    if sujet(s, propre(m.get("body"))):
                        ajoute(s, r)
            plus = min([int(m.get("id") or 0) for m in L] or [0])
            if not L or plus <= dernier:
                break
            time.sleep(pause)
        st["_sug"], st["_sug_n"], st["_sug_ok"] = haut, n, iso(now)
    except Exception as ex:
        erreurs["stocktwits:contributeurs"] = f"{type(ex).__name__} {getattr(ex, 'code', '')}".strip()[:90]
    # 3. le fil de chaque marché ; un marché calme est relu moins souvent, un symbole inconnu une fois par jour
    lus = refus = 0
    for s in M:
        q = st.get(s) or {}
        if (q.get("suite") or "") > iso(now) or refus >= 4:
            continue
        try:
            L = (lecteur(f"https://api.stocktwits.com/api/2/streams/symbol/{fil(s)}.json").get("messages")) or []
            lus += 1
            T = [t for t in (quand(m.get("created_at")) for m in L) if t]
            h = (max(T) - min(T)).total_seconds() / 3600 if len(T) > 1 else 24
            st[s] = {"suite": iso(now + dt.timedelta(hours=min(h / 3, 6)) - dt.timedelta(minutes=5)), "h": round(h, 1)}
            for m in L:
                r = ligne_st(m)
                S = [x.get("symbol") for x in m.get("symbols") or []]
                if (r["fol"] or 0) < 300 or len(S) > 8 or fil(s) not in S[:4] or not quand(r["t"]) or not utile(r["fr"]) or not sujet(s, propre(m.get("body"))):
                    continue
                ajoute(s, r)
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                st[s] = {"suite": iso(now + dt.timedelta(hours=24)), "err": 404}
            else:
                refus += 1
                erreurs[f"stocktwits:{s}"] = f"refus {ex.code}"
        except Exception as ex:
            refus += 1
            erreurs[f"stocktwits:{s}"] = type(ex).__name__
        time.sleep(pause)
    # 4. le choix : comptes de 1 000 abonnés et plus d'abord (le filtre par défaut du module), 2 messages par auteur et par jour
    out = {}
    for s in M:
        L = [r for r in vus.get(s, {}).values() if (now - quand(r["t"])).total_seconds() < CALME_H * 3600]
        frais = [r for r in L if (now - quand(r["t"])).total_seconds() < GARDE_H * 3600]
        L = frais if sum((r.get("fol") or 0) >= 1000 for r in frais) >= 6 else L
        L.sort(key=lambda r: (-((r.get("fol") or 0) >= 1000), -note(r, now)))
        nb, G, textes, maxi = collections.Counter(), [], set(), 16 if s in BASE[:12] or s in ("SP500", "XYZ100", "BTC", "ETH") else 12
        for r in L:
            k, tx = (r["h"], r["t"][:10]), re.sub(r"\W+", "", str(r.get("o_fr") or r["fr"]).lower())[:60]
            if nb[k] >= 2 or tx in textes:
                continue
            nb[k] += 1
            textes.add(tx)
            G.append(r)
            if len(G) >= maxi:
                break
        if G:
            out[s] = sorted(G, key=lambda r: r["t"], reverse=True)
    st["_lus"], st["_at"] = lus, iso(now)
    if neuf:
        garder(e)
    return out


# ------------------------------------------------------------------ Tree News et Bluesky
ALIAS = {"SPY": ["SP500"], "SPX": ["SP500"], "QQQ": ["XYZ100"], "NDX": ["XYZ100"], "USO": ["CL", "BRENTOIL"], "BNO": ["BRENTOIL"], "GLD": ["GOLD"], "SLV": ["SILVER"], "UNG": ["NATGAS"],
         "CPER": ["COPPER"], "GOOG": ["GOOGL"]}


def citent(texte, M):
    """Marchés cités dans un texte : symbole écrit avec le dollar, ou nom complet."""
    S = set()
    for x in CASH.findall(texte):
        x = x.upper()
        S |= set(ALIAS.get(x, [x])) & M
    return S | {k for k, rx in NOMS.items() if k in M and rx.search(texte)}


def tree(M, lecteur=lire, recent=False):
    out = []
    for x in lecteur("https://news.treeofalpha.com/api/news?limit=" + ("150" if recent else "1000"), 40) or []:
        if not isinstance(x, dict) or x.get("source") != "Twitter":
            continue
        ti = propre(x.get("title"))
        m = re.match(r"^(.{0,80}?)\(@([A-Za-z0-9_]{1,20})\)\s*:\s*(.*)$", ti, re.S)
        if not m or m.group(2).lower() not in GRANDS:
            continue
        h, tx = m.group(2), re.sub(r"\s+", " ", re.sub(r"https?://\s*\S+", "", m.group(3))).strip()
        if len(tx) < 25 or re.search(r"\bretweeted @", tx[:80]) or not isinstance(x.get("time"), (int, float)):
            continue
        S = set()
        for y in [x.get("mainStock")] + [z.get("ticker") for z in x.get("stockSuggestions") or [] if isinstance(z, dict)]:
            y = str(y or "").upper()
            S |= set(ALIAS.get(y, [y])) & M
        S |= {str(z.get("coin")).upper() for z in x.get("suggestions") or [] if isinstance(z, dict) and not z.get("isAccountMapped")} & M & CRYPTO
        S |= citent(tx, M)
        if h.lower() in OFFICIEL and OFFICIEL[h.lower()] in M:
            S.add(OFFICIEL[h.lower()])
        ln = str(x.get("url") or "").rstrip("#")
        if S and ln.startswith("https://"):
            r = {"h": h, "fol": 0, "t": iso(dt.datetime.fromtimestamp(x["time"] / 1000, UTC)), "eng": 0, "url": ln, "fr": tx[:400], "tk": sorted(S)}
            if "truthsocial.com/" in ln:
                r["via"] = "site"  # le module écrit « X » pour les messages sans « via » : ceux de Truth Social n'en viennent pas
            out.append(r)
    return out


def bluesky(M, lecteur=lire, recent=False, pause=.1):
    out, ko = [], 0
    for h in BSKY:
        try:
            j = lecteur("https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?" + urllib.parse.urlencode({"actor": h, "limit": 40, "filter": "posts_no_replies"}))
        except Exception:
            ko += 1
            if ko >= 5:
                raise
            continue
        for f in j.get("feed") or []:
            p, r = f.get("post") or {}, (f.get("post") or {}).get("record") or {}
            t, tx = quand(r.get("createdAt")), re.sub(r"\s+", " ", propre(r.get("text")))
            if f.get("reason") or not t or len(re.sub(r"\S+\.\S+/\S*", "", tx)) < 25:
                continue
            S = citent(tx, M)
            if not S or len(S) > 6:
                continue
            nom = re.sub(r"[^\w .&'’-]", "", str((p.get("author") or {}).get("displayName") or h)).strip()[:28] or h
            out.append({"h": nom, "fol": 0, "t": iso(t), "eng": (p.get("likeCount") or 0) + 2 * (p.get("repostCount") or 0),
                        "url": f"https://bsky.app/profile/{h}/post/{str(p.get('uri') or '').split('/')[-1]}", "fr": tx[:400], "tk": sorted(S), "via": "site"})
        time.sleep(pause)
    return out


def pour_la_page(avant):
    """Ce qu'il faut à la page pour lire elle-même les messages X relayés, avec exactement les mêmes règles que ce fichier :
    comptes gardés (g), marché des comptes officiels (o), noms reconnus (n), autres symboles (a), marchés suivis (m)."""
    M = marches(avant)
    return {"g": sorted(GRANDS), "o": {k: v for k, v in OFFICIEL.items() if v in M}, "n": {k: [rx.pattern, "i" if rx.flags & re.I else ""] for k, rx in NOMS.items() if k in M},
            "a": ALIAS, "c": sorted(CRYPTO), "m": M}


def messages(avant, reglages, erreurs, lecteur=lire, maintenant=None, e=None):
    """Messages X (par Tree News, une lecture par heure) et Bluesky (toutes les 30 min), gardés 48 h dans data/reseaux.json."""
    now = maintenant or dt.datetime.now(UTC)
    neuf = e is None
    e = etat() if neuf else e
    M = set(marches(avant))
    for nom, fn, minutes in (("tree", tree, 55), ("bluesky", bluesky, 28)):
        q = e.setdefault(nom, {})
        if reglages.get(nom) is False:
            e[nom] = {"coupe": True}
            continue
        q.pop("coupe", None)
        if (q.get("essai") or "") <= iso(now - dt.timedelta(minutes=minutes)):
            q["essai"] = iso(now)
            try:
                L = fn(M, lecteur, (q.get("ok") or "") > iso(now - dt.timedelta(hours=4)))
                R = {r["url"]: r for r in q.get("rows") or [] if isinstance(r, dict)}
                R.update({r["url"]: r for r in L})
                q["rows"], q["ok"], q["n"] = list(R.values()), iso(now), len(L)
                q.pop("err", None)
            except Exception as ex:
                q["err"] = f"{type(ex).__name__} {getattr(ex, 'code', '')}".strip()[:90]
                erreurs["reseaux:" + nom] = q["err"]
        q["rows"] = sorted([r for r in q.get("rows") or [] if (r.get("t") or "") > iso(now - dt.timedelta(hours=GARDE_H))], key=lambda r: r["t"], reverse=True)[:260]
    if neuf:
        garder(e)
    return [dict(r) for nom in ("tree", "bluesky") for r in (e.get(nom) or {}).get("rows") or []]
