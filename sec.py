"""Documents officiels de la SEC (gratuit) : annonces importantes (8-K) et transactions des dirigeants (formulaire 4)
des 7 derniers jours pour les actions suivies. API officielle data.sec.gov (celle qu'utilise edgartools), avec une
identité déclarée comme l'exige la SEC. Rafraîchi toutes les 2 h. Sortie : feed["sec"]."""
import json, os, time, urllib.request

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FEED = os.path.join(D, "feed.json")
NOW = int(time.time() * 1000)
UA = {"User-Agent": "perps-collector collecteur@users.noreply.github.com", "Accept-Encoding": "identity"}
# perps Hyperliquid (dex xyz) qui sont des actions américaines cotées à la SEC
TICK = ["NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "TSLA", "AMD", "PLTR", "COIN", "MSTR", "NFLX", "HOOD", "ORCL", "AVGO",
        "MU", "INTC", "COST", "CRWV", "NBIS", "SNDK", "BABA", "ARM", "AMAT", "LRCX", "QCOM", "MRVL", "DELL", "IBM", "CRWD",
        "PANW", "NET", "NOW", "LLY", "MRNA", "HIMS", "RKLB", "RIVN", "GME", "EBAY", "TTWO", "DKNG", "RDDT", "CRCL", "BMNR", "IREN", "WDC", "GEV", "BE", "CVX"]
ITEMS = {"1.01": "accord important signé", "1.02": "fin d'un accord important", "1.03": "faillite ou mise sous protection",
         "2.01": "acquisition ou cession d'actifs", "2.02": "résultats financiers", "2.03": "nouvelle dette importante",
         "2.05": "restructuration ou coûts de sortie", "2.06": "dépréciation importante", "3.01": "risque de radiation de la cote",
         "3.02": "vente d'actions non enregistrée", "3.03": "modification des droits des actionnaires", "4.01": "changement d'auditeur",
         "4.02": "comptes passés à ne plus utiliser", "5.01": "changement de contrôle", "5.02": "départ ou arrivée d'un dirigeant",
         "5.03": "modification des statuts", "5.07": "vote des actionnaires", "7.01": "communication au marché", "8.01": "autre événement important",
         "9.01": "documents joints"}
GRAVE = {"1.03", "2.06", "3.01", "4.02", "5.01", "2.05"}


def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=25) as r:
        return json.loads(r.read())


def keep(v):
    p = os.path.join(D, "extras_keep.json")
    K = json.load(open(p)) if os.path.exists(p) else {}
    K["sec"] = v
    json.dump(K, open(p, "w"), ensure_ascii=False, separators=(",", ":"))


def main():
    F = json.load(open(FEED))
    KEEPF = os.path.join(D, "extras_keep.json")
    KEEP = json.load(open(KEEPF)) if os.path.exists(KEEPF) else {}
    old = F.get("sec") or KEEP.get("sec") or {}
    if old.get("at") and NOW - old["at"] < 2 * 3600e3:
        print("sec : à jour")
        if not F.get("sec"):
            F["sec"] = old
            json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
        return
    cik, last = None, None
    for ua in ("PerpsCollector collecteur@users.noreply.github.com", "perps-collector/1.0 (contact: collecteur@users.noreply.github.com)"):
        UA["User-Agent"] = ua
        for u in ("https://www.sec.gov/files/company_tickers.json", "https://www.sec.gov/files/company_tickers_exchange.json"):
            try:
                T = get(u)
                if "data" in T:
                    cik = {r[2].upper(): int(r[0]) for r in T["data"]}
                else:
                    cik = {v["ticker"].upper(): int(v["cik_str"]) for v in T.values()}
                break
            except Exception as e:
                last = e
                time.sleep(1)
        if cik:
            break
    if not cik:
        print("sec : liste indisponible", last)
        F = json.load(open(FEED))
        F["sec"] = {"at": NOW, "by": (old.get("by") or {}), "errors": {"liste": str(last)[:80]}, "blocked": True}
        json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
        keep(F["sec"])
        return
    by, errs = {}, {}
    for t in TICK:
        c = cik.get(t)
        if not c:
            continue
        try:
            j = get(f"https://data.sec.gov/submissions/CIK{c:010d}.json")
            r = j["filings"]["recent"]
            out = []
            for k in range(min(60, len(r["form"]))):
                f, d = r["form"][k], r["filingDate"][k]
                tt = int(time.mktime(time.strptime(d, "%Y-%m-%d")) * 1000)
                if NOW - tt > 7 * 86400e3:
                    break
                if f not in ("8-K", "4"):
                    continue
                acc = r["accessionNumber"][k].replace("-", "")
                url = f"https://www.sec.gov/Archives/edgar/data/{c}/{acc}/{r['primaryDocument'][k]}"
                its = [x.strip() for x in str(r.get("items", [""] * 999)[k] or "").split(",") if x.strip()]
                t_acc = r.get("acceptanceDateTime", [None] * 999)[k]
                when = tt
                try:
                    if t_acc:
                        when = int(time.mktime(time.strptime(t_acc[:19], "%Y-%m-%dT%H:%M:%S")) * 1000)
                except Exception:
                    pass
                txt = "Transaction d'un dirigeant (formulaire 4)" if f == "4" else "Annonce officielle (8-K) : " + (", ".join(ITEMS.get(i, i) for i in its if i != "9.01") or "événement")
                out.append({"form": f, "t": when, "d": d, "items": its, "txt": txt, "grave": bool(set(its) & GRAVE), "url": url})
            n4 = sum(1 for x in out if x["form"] == "4")
            out = [x for x in out if x["form"] == "8-K"][:5] + ([dict(next(x for x in out if x["form"] == "4"), txt=f"{n4} transaction{'s' if n4 > 1 else ''} de dirigeants (formulaire 4) sur 7 jours")] if n4 else [])
            if out:
                by[t] = out
            time.sleep(0.15)
        except Exception as e:
            errs[t] = str(e)[:80]
    F = json.load(open(FEED))
    F["sec"] = {"at": NOW, "by": by, "errors": errs}
    json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
    keep(F["sec"])
    print("sec :", len(by), "actions avec des documents récents,", len(errs), "erreurs")


if __name__ == "__main__":
    main()
