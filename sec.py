"""Documents officiels de la SEC (gratuit) : annonces importantes (8-K) et transactions des dirigeants (formulaire 4)
des 7 derniers jours pour les actions suivies. API officielle data.sec.gov (celle qu'utilise edgartools), avec une
identité déclarée comme l'exige la SEC. Rafraîchi toutes les 2 h. Sortie : feed["sec"]."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, re, time, urllib.error, urllib.request

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FEED = os.path.join(D, "feed.json")
NOW = int(time.time() * 1000)
UA = {"User-Agent": "perps-collector collecteur@users.noreply.github.com", "Accept-Encoding": "identity"}
# perps Hyperliquid (dex xyz) qui sont des actions américaines cotées à la SEC
TICK = ["NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "TSLA", "AMD", "PLTR", "COIN", "MSTR", "NFLX", "HOOD", "ORCL", "AVGO",
        "MU", "INTC", "COST", "CRWV", "NBIS", "SNDK", "BABA", "ARM", "AMAT", "LRCX", "QCOM", "MRVL", "DELL", "IBM", "CRWD",
        "PANW", "NET", "NOW", "LLY", "MRNA", "HIMS", "RKLB", "RIVN", "GME", "EBAY", "TTWO", "DKNG", "RDDT", "CRCL", "BMNR", "IREN", "WDC", "GEV", "BE", "CVX", "SPCX", "ANT", "SKHY", "TSM"]
ITEMS = {"1.01": "accord important signé", "1.02": "fin d'un accord important", "1.03": "faillite ou mise sous protection",
         "2.01": "acquisition ou cession d'actifs", "2.02": "résultats financiers", "2.03": "nouvelle dette importante",
         "2.05": "restructuration ou coûts de sortie", "2.06": "dépréciation importante", "3.01": "risque de radiation de la cote",
         "3.02": "vente d'actions non enregistrée", "3.03": "modification des droits des actionnaires", "4.01": "changement d'auditeur",
         "4.02": "comptes passés à ne plus utiliser", "5.01": "changement de contrôle", "5.02": "départ ou arrivée d'un dirigeant",
         "5.03": "modification des statuts", "5.07": "vote des actionnaires", "7.01": "communication au marché", "8.01": "autre événement important",
         "9.01": "documents joints"}
GRAVE = {"1.03", "2.06", "3.01", "4.02", "5.01", "2.05"}


# La SEC refuse parfois les serveurs de GitHub (erreur 403). On essaie deux façons de se présenter, on retient celle
# qui passe, et si tout est refusé on note la raison donnée par la SEC (sans insister : une seule requête d'essai).
PROFILS = [
    {"User-Agent": "Perps Dashboard Collector collecteur@users.noreply.github.com", "Accept-Encoding": "gzip, deflate", "Accept": "application/json, text/html;q=0.9, */*;q=0.8"},
    {"User-Agent": "perps-collector collecteur@users.noreply.github.com", "Accept-Encoding": "identity"},
]
# Identité déclarée en secret GitHub (facultatif) : SEC_UA = « Nom contact@domaine », le format demandé par la SEC.
# Elle n'est jamais écrite dans le dépôt ni dans les journaux ; si elle existe, elle est essayée en premier.
if os.environ.get("SEC_UA", "").strip():
    PROFILS.insert(0, {"User-Agent": os.environ["SEC_UA"].strip(), "Accept-Encoding": "gzip, deflate"})
ETAT = {"ok": None, "why": ""}
# 22 déc. 2026 : la SEC refuse les serveurs de GitHub (identité non déclarée). Sans secret SEC_UA, on passe par le relais
# Cloudflare du tableau de bord, qui lit déjà les annonces officielles avec l'identité déclarée : plus aucune demande refusée.
RELAIS = "" if os.environ.get("SEC_UA", "").strip() else "https://perps-flash.cryptoradar-pilot.workers.dev/sec?p="


def _par_relais(u, limit=None):
    import urllib.parse
    p = re.sub(r"^https://(?:data|www)\.sec\.gov/", "", u)
    if not re.match(r"(?:submissions/CIK\d{10}\.json|Archives/edgar/data/\d+/\d{18}/[^/]+)$", p):
        raise ValueError("adresse non prévue par le relais")
    for essai in range(3):  # la SEC demande parfois de ralentir (429) : deux nouveaux essais, espacés
        try:
            with urllib.request.urlopen(urllib.request.Request(RELAIS + urllib.parse.quote(p, safe=""), headers={"User-Agent": "perps-collector"}), timeout=30) as r:
                return r.read() if limit is None else r.read(limit)
        except urllib.error.HTTPError as e:
            if essai == 2 or e.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(2 + 3 * essai)


def _lire(u, limit=None):
    import gzip, zlib, urllib.error
    if RELAIS:
        return _par_relais(u, limit)
    ordre = ([ETAT["ok"]] if ETAT["ok"] is not None else []) + [i for i in range(len(PROFILS)) if i != ETAT["ok"]]
    last = None
    for i in ordre:
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=PROFILS[i]), timeout=25) as r:
                b = r.read() if limit is None else r.read(limit)
                enc = (r.headers.get("Content-Encoding") or "").lower()
                if "gzip" in enc:
                    b = gzip.GzipFile(fileobj=__import__("io").BytesIO(b)).read() if limit is None else zlib.decompressobj(31).decompress(b)
                elif "deflate" in enc:
                    b = zlib.decompressobj().decompress(b)
                ETAT["ok"] = i
                return b
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 403:
                try:
                    t = e.read(3000).decode("utf-8", "ignore")
                    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
                    ETAT["why"] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip()[:220]
                except Exception:
                    pass
                continue
            raise
    raise last


def get(u):
    return json.loads(_lire(u))


OFFER = {"S-3", "S-3ASR", "424B2", "424B3", "424B5", "424B7", "S-1", "F-3", "F-3ASR"}


def raw(u, limit=400000):
    return _lire(u, limit).decode("utf-8", "ignore")


def num(x):
    try:
        return float(x)
    except Exception:
        return None


def agenda_event(t, c, acc, f, prim, its, when, d, url, seen, budget):
    """Événement « Agenda » des 30 derniers jours : dirigeants (4, 144), actions émises, rachats autorisés.
    Les documents déjà lus sont gardés dans data/sec_seen.json (aucune donnée personnelle : documents publics)."""
    kind = "dir" if f == "4" else "144" if f == "144" else "emis" if (f in OFFER or "3.02" in its) else "rachat?" if f == "8-K" and ({"8.01", "7.01"} & set(its)) else None
    if not kind:
        return None
    key = acc
    if key in seen:
        e = seen[key].get("e")
        return dict(e, c="xyz:" + t) if e else None
    if budget[0] <= 0:
        return None
    e = {"k": "emis", "t": when, "d": d, "url": url, "tk": t}
    try:
        if kind == "dir":
            budget[0] -= 1
            x = raw(f"https://www.sec.gov/Archives/edgar/data/{c}/{acc}/{prim.split('/')[-1]}")
            name = (re.search(r"<rptOwnerName>\s*([^<]+)", x) or [None, ""])[1].strip()
            role = (re.search(r"<officerTitle>\s*([^<]+)", x) or [None, ""])[1].strip() or ("administrateur" if "<isDirector>1" in x or "<isDirector>true" in x else "")
            sell = buy = 0.0
            plan = "10b5-1" in x or "<aff10b5One>1" in x or "<aff10b5One>true" in x
            for m in re.finditer(r"<nonDerivativeTransaction>(.*?)</nonDerivativeTransaction>", x, re.S):
                b = m.group(1)
                code = (re.search(r"<transactionCode>\s*(\w)", b) or [None, ""])[1]
                sh = num((re.search(r"<transactionShares>\s*<value>\s*([\d.]+)", b) or [None, None])[1])
                px = num((re.search(r"<transactionPricePerShare>\s*<value>\s*([\d.]+)", b) or [None, None])[1])
                if sh and px:
                    if code == "S":
                        sell += sh * px
                    elif code == "P":
                        buy += sh * px
            if not sell and not buy:
                seen[key] = {"t": when, "e": None}
                return None
            e.update({"k": "dir", "side": "vente" if sell >= buy else "achat", "v": round(sell or buy), "who": name[:60], "role": role[:60], "plan": plan})
        elif kind == "144":
            budget[0] -= 1
            x = raw(f"https://www.sec.gov/Archives/edgar/data/{c}/{acc}/{prim.split('/')[-1]}")
            v = num((re.search(r"<(?:\w+:)?aggregateMarketValue>\s*([\d.]+)", x) or [None, None])[1])
            sd = (re.search(r"<(?:\w+:)?approxSaleDate>\s*([^<]+)", x) or [None, ""])[1].strip()
            e.update({"k": "144", "v": round(v) if v else None, "sale": sd[:20]})
        elif kind == "emis":
            e.update({"k": "emis", "form": f, "items": its})
        else:
            budget[0] -= 1
            x = raw(url, 300000).lower()
            if not re.search(r"repurchase[^.]{0,200}authori|authori[^.]{0,200}repurchase|buyback[^.]{0,200}authori", x):
                seen[key] = {"t": when, "e": None}
                return None
            e.update({"k": "rachat"})
        time.sleep(0.12)
    except Exception:
        return None
    seen[key] = {"t": when, "e": e}
    return dict(e, c="xyz:" + t)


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
    bloque = bool(old.get("blocked")) or (not old.get("by") and not old.get("ev") and len(old.get("errors") or {}) > 10)
    if old.get("at") and NOW - old["at"] < (30 * 60e3 if bloque else 2 * 3600e3):   # bloquée : nouvel essai toutes les 30 min
        print("sec : à jour")
        if not F.get("sec"):
            F["sec"] = old
            json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
        return
    cik, last = None, None
    for ua in () if RELAIS else ("PerpsCollector collecteur@users.noreply.github.com", "perps-collector/1.0 (contact: collecteur@users.noreply.github.com)"):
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
        try:
            cik = {k: int(v) for k, v in json.load(open(os.path.join(D, "sec_cik.json"))).items()}
            print("sec : liste enregistrée utilisée (", len(cik), "sociétés )", "· par le relais" if RELAIS else "")
        except Exception:
            cik = None
    if not cik:
        print("sec : liste indisponible", last)
        F = json.load(open(FEED))
        F["sec"] = {"at": NOW, "by": (old.get("by") or {}), "errors": {"liste": str(last)[:80]}, "blocked": True}
        json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
        keep(F["sec"])
        return
    # essai unique avant de tout parcourir : si la SEC refuse, on s'arrête là et on note sa raison
    try:
        c0 = next(cik[t] for t in TICK if cik.get(t))
        get(f"https://data.sec.gov/submissions/CIK{c0:010d}.json")
    except Exception as e:
        if "403" in str(e) or RELAIS:
            ETAT["why"] = ETAT["why"] or (f"Le relais ne répond pas ({type(e).__name__} {getattr(e, 'code', '')})".replace(" )", ")") if RELAIS else "Accès refusé (403)")
            F = json.load(open(FEED))
            F["sec"] = {"at": NOW, "by": (old.get("by") or {}), "ev": (old.get("ev") or []), "errors": {"SEC": "relais sans réponse" if RELAIS else "accès refusé aux serveurs de GitHub (403)"}, "blocked": True, "why": ETAT["why"]}
            json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
            keep(F["sec"])
            print("sec : pas de réponse :", ETAT["why"][:160])
            return
    by, errs, ev = {}, {}, []
    SEEN = os.path.join(D, "sec_seen.json")
    seen = json.load(open(SEEN)) if os.path.exists(SEEN) else {}
    budget = [70]                         # documents lus au plus par passage (le reste au passage suivant)
    for t in TICK:
        c = cik.get(t)
        if not c:
            continue
        try:
            j = get(f"https://data.sec.gov/submissions/CIK{c:010d}.json")
            if t not in [str(x).upper() for x in (j.get("tickers") or [t])]:
                errs[t] = "identifiant SEC ne correspond pas"
                continue
            r = j["filings"]["recent"]
            out = []
            for k in range(min(120, len(r["form"]))):
                f, d = r["form"][k], r["filingDate"][k]
                tt = int(time.mktime(time.strptime(d, "%Y-%m-%d")) * 1000)
                if NOW - tt > 30 * 86400e3:
                    break
                acc = r["accessionNumber"][k].replace("-", "")
                prim = r["primaryDocument"][k]
                url = f"https://www.sec.gov/Archives/edgar/data/{c}/{acc}/{prim}"
                its = [x.strip() for x in str(r.get("items", [""] * 999)[k] or "").split(",") if x.strip()]
                t_acc = r.get("acceptanceDateTime", [None] * 999)[k]
                when = tt
                try:
                    if t_acc:
                        when = int(time.mktime(time.strptime(t_acc[:19], "%Y-%m-%dT%H:%M:%S")) * 1000)
                except Exception:
                    pass
                e = agenda_event(t, c, acc, f, prim, its, when, d, url, seen, budget)
                if e:
                    ev.append(e)
                if NOW - tt > 7 * 86400e3 or f not in ("8-K", "4"):
                    continue
                txt = "Transaction d'un dirigeant (formulaire 4)" if f == "4" else "Annonce officielle (8-K) : " + (", ".join(ITEMS.get(i, i) for i in its if i != "9.01") or "événement")
                out.append({"form": f, "t": when, "d": d, "items": its, "txt": txt, "grave": bool(set(its) & GRAVE), "url": url})
            n4 = sum(1 for x in out if x["form"] == "4")
            out = [x for x in out if x["form"] == "8-K"][:5] + ([dict(next(x for x in out if x["form"] == "4"), txt=f"{n4} transaction{'s' if n4 > 1 else ''} de dirigeants (formulaire 4) sur 7 jours")] if n4 else [])
            if out:
                by[t] = out
            time.sleep(0.15)
        except Exception as e:
            errs[t] = str(e)[:80]
    for k in list(seen):
        if NOW - (seen[k].get("t") or 0) > 40 * 86400e3:
            del seen[k]
    json.dump(seen, open(SEEN, "w"), ensure_ascii=False, separators=(",", ":"))
    F = json.load(open(FEED))
    F["sec"] = {"at": NOW, "by": by, "errors": errs, "ev": sorted(ev, key=lambda x: -x["t"])[:200]}
    json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
    keep(F["sec"])
    print("sec :", len(by), "actions avec des documents récents,", len(errs), "erreurs")


if __name__ == "__main__":
    main()
