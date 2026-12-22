"""Ton des posts (challenger, aucune règle changée) : lecture VADER des tweets suivis et des messages StockTwits des
dernières 24 h, par actif. Gratuit, sans IA payante. Sortie : feed["vader"] = {SYM: {s, pos, neg, n}}."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, subprocess, sys, time
from datetime import datetime

FEED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "feed.json")
NOW = int(time.time() * 1000)


def analyzer():
    try:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    except Exception:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "vaderSentiment"], timeout=180)
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    return SentimentIntensityAnalyzer()


def ts(s):
    try:
        return int(datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:
        return 0


def main():
    F = json.load(open(FEED))
    A = analyzer()
    agg = {}

    def add(sym, txt):
        if not txt:
            return
        c = A.polarity_scores(txt)["compound"]
        a = agg.setdefault(sym, {"pos": 0, "neg": 0, "n": 0})
        a["n"] += 1
        if c >= .05:
            a["pos"] += 1
        elif c <= -.05:
            a["neg"] += 1

    for t in F.get("influ") or []:
        if NOW - ts(t.get("t")) > 24 * 3600e3:
            continue
        for k in t.get("tickers") or []:
            add(str(k).upper(), t.get("o_fr") or t.get("fr"))
    for k, L in (F.get("stocktwits") or {}).items():
        for t in L or []:
            if NOW - ts(t.get("t")) <= 24 * 3600e3:
                add(str(k).upper(), t.get("o_fr") or t.get("fr"))   # l'original anglais, comme pour les tweets suivis
    out = {}
    for k, a in agg.items():
        tot = a["pos"] + a["neg"]
        if a["n"] >= 3 and tot:
            out[k] = {"s": round(a["pos"] / tot * 100), "pos": a["pos"], "neg": a["neg"], "n": a["n"]}
    F = json.load(open(FEED))
    F["vader"] = {"at": NOW, "by": out, "note": "Lecture automatique du ton des posts en anglais (VADER), mesurée en challenger : n'entre pas encore dans les probabilités."}
    json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
    print("vader :", len(out), "actifs")


if __name__ == "__main__":
    main()
