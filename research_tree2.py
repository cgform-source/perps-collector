"""Essai hors production (suite) : dans Tree News, combien de nouvelles par jour concernent les marchés du tableau de bord ? Une seule lecture de l'historique."""
import collections
import json
import re
import urllib.request

M = """NVDA AMD MU SNDK GOOGL GOOG META TSLA MSFT AAPL AMZN PLTR ANT AVGO BABA COIN COST CRWV HOOD INTC MSTR NBIS NFLX ORCL SKHX SPCX GOLD SILVER CL BRENTOIL COPPER NATGAS SP500 XYZ100
BTC ETH SOL HYPE XRP DOGE BNB AVAX LINK SUI SPY QQQ GLD SLV USO TSM ASML ARM QCOM MRVL WDC STX LRCX AMAT DELL SMCI LLY IBM CRCL GME RIVN""".split()
rq = urllib.request.Request("https://news.treeofalpha.com/api/news?limit=3000", headers={"User-Agent": "Mozilla/5.0 (compatible; perps-dashboard-collector/1.0)", "Accept": "application/json"})
L = json.loads(urllib.request.urlopen(rq, timeout=60).read())
T = [x["time"] for x in L]
J = max((max(T) - min(T)) / 86.4e6, .1)
print("éléments", len(L), "sur", round(J, 1), "jours")
tk = lambda x: {str(s).upper() for s in [x.get("mainStock")] + [y.get("ticker") for y in x.get("stockSuggestions") or []] + [y.get("coin") for y in x.get("suggestions") or [] if not y.get("isAccountMapped")] if s}
act = lambda x: {str(s).upper() for s in [x.get("mainStock")] + [y.get("ticker") for y in x.get("stockSuggestions") or []] if s}
S = set(M)
A = [x for x in L if act(x) & S]
C = [x for x in L if (tk(x) - act(x)) & S and x not in A]
Ma = [x for x in L if x.get("macro") and x not in A and x not in C]
print("par jour : actions suivies", round(len(A) / J, 1), "· cryptos suivies", round(len(C) / J, 1), "· macro (sans actif)", round(len(Ma) / J, 1))
print("sources des nouvelles d'actions :", collections.Counter((x.get("source"), x.get("sourceName")) for x in A).most_common(25))
print("sources macro :", collections.Counter((x.get("source"), x.get("sourceName")) for x in Ma).most_common(20))
print("sourceName (tout) :", collections.Counter(x.get("sourceName") for x in L if x.get("source") != "Twitter").most_common(60))
print("importance :", collections.Counter(x.get("importance") for x in L).most_common(20), "| traders", collections.Counter(x.get("traders") for x in L).most_common(8), "| kind", collections.Counter(x.get("kind") for x in L).most_common(12))
print("actions les plus citées :", collections.Counter(s for x in A for s in act(x) & S).most_common(40))
print("clés impact/réaction :", [json.dumps({k: x.get(k) for k in ("impact", "reaction", "venue", "kind", "importance", "importanceScale", "big", "bigAt", "firstPrice", "repeatOf", "old", "reworded")}, ensure_ascii=False)[:500] for x in A[:3]])
for nom, Q in (("ACTIONS", A), ("MACRO", Ma), ("CRYPTO", C)):
    print("---", nom)
    for x in sorted(Q, key=lambda x: -(x.get("importance") or 0))[:14]:
        print("  imp", x.get("importance"), x.get("source"), x.get("sourceName"), "|", str(x.get("en") or x.get("title"))[:140].replace("\n", " "), "|", sorted(act(x))[:4], x.get("url", "")[:60])
off = [x for x in L if x.get("source") == "Twitter" and re.search(r"\(@(elonmusk|realDonaldTrump|WhiteHouse|SECGov|ChairmanSelig|SenLummis|VP|EricTrump|HyperliquidX|coinbase|CoinbaseMarkets|cz_binance|lookonchain|TheBlockCo|WuBlockchain|CoinDesk|Grayscale|circle|solana|VitalikButerin)\)", x.get("title") or "")]
print("messages X de grands comptes, par jour :", round(len(off) / J, 1))
print("messages importants (importance ≥ 5) par jour :", round(sum(1 for x in L if (x.get("importance") or 0) >= 5) / J, 1))
