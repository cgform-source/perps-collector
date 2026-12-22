"""Compléments du tableau de bord, calculés à chaque passage :
- écart perp / vraie action (cours Yahoo différé de la vraie action, écart habituel mesuré sur 30 jours) ;
- résultats trimestriels passés et à venir (Nasdaq) pour les repères du graphique ;
- changements de notes des analystes (Finviz, quelques actions par passage, à tour de rôle ; tableau refait par Finviz en déc. 2026) ;
- listes de signaux (plus hauts, plus bas, survendu, trop étiré, volume, figures, supports...) ;
- état des sources (dernière mise à jour et erreur de chaque source).
Écrit feed.gap, feed.earn, feed.ratings, feed.lists, feed.status ; états dans data/tableau_state.json."""
try:
    import jsonsain  # noqa: F401
except Exception:
    pass
import html, json, os, re, time, urllib.parse, urllib.request, datetime as dt

NOW = int(time.time() * 1000)
H = 3600000
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
      "Accept-Language": "en-US,en;q=0.9"}
STOCKS = ["AAPL", "AMD", "AMZN", "AVGO", "BABA", "COIN", "COST", "CRWV", "GOOGL", "HOOD", "INTC", "META", "MSFT", "MSTR", "MU", "NBIS",
          "NFLX", "NVDA", "ORCL", "PLTR", "SNDK", "TSLA"]
YQ = {s: s for s in STOCKS}
YQ.update({"GOLD": "GC=F", "SILVER": "SI=F", "SP500": "^GSPC", "XYZ100": "^NDX"})
ERR = {}


def jload(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def jsave(p, o):
    json.dump(o, open(p + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(p + ".tmp", p)


def get(url, timeout=15, accept="application/json"):
    req = urllib.request.Request(url, headers={**UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def nasdaq_quote(s):
    """cours de la vraie action chez Nasdaq (même source que les clôtures du radar)"""
    j = json.loads(get("https://api.nasdaq.com/api/quote/" + s + "/info?assetclass=stocks"))
    d = (j or {}).get("data") or {}
    st = str(d.get("marketStatus") or "")
    pd, sd = d.get("primaryData") or {}, d.get("secondaryData") or {}
    num = lambda v: float(str(v).replace("$", "").replace(",", "")) if v not in (None, "", "N/A") else None
    open_ = "open" in st.lower() and "pre" not in st.lower() and "after" not in st.lower()
    px = num(pd.get("lastSalePrice")) if open_ else (num(sd.get("lastSalePrice")) or num(pd.get("lastSalePrice")))
    return px, open_, (pd.get("lastTradeTimestamp") if open_ else (sd.get("lastTradeTimestamp") or pd.get("lastTradeTimestamp"))), st


def cnbc_quotes(syms):
    """indices, or et argent en une seule demande (CNBC, public, sans clé) : Yahoo refuse les serveurs GitHub (429) depuis déc. 2026.
    Rend {symbole: (cours, marché ouvert, heure du cours en ms)}"""
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    q = urllib.parse.quote("|".join(syms))
    j = json.loads(get("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols=" + q
                       + "&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json"))
    rows = ((j or {}).get("FormattedQuoteResult") or {}).get("FormattedQuote") or []
    out = {}
    for r in rows if isinstance(rows, list) else [rows]:
        try:
            px = float(str(r.get("last")).replace(",", ""))
            lt = str(r.get("last_time") or "")
            if len(lt) == 10:   # date seule : cours de clôture (16 h à New York)
                t = dt.datetime.fromisoformat(lt).replace(hour=16, tzinfo=ny)
            else:
                t = dt.datetime.strptime(lt, "%Y-%m-%dT%H:%M:%S.%f%z")
            ms = int(t.timestamp() * 1000)
            if px > 0 and ms <= NOW + H:
                out[r["symbol"]] = (px, len(lt) > 10 and NOW - ms < 30 * 60000, ms)
        except Exception:
            continue
    return out


def yahoo_quote(ys):
    last = None
    for host in ("query2", "query1"):
        try:
            j = json.loads(get("https://" + host + ".finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(ys) + "?range=1d&interval=5m"))
            m = j["chart"]["result"][0]["meta"]
            per = (m.get("currentTradingPeriod") or {}).get("regular") or {}
            tq, now_s = m.get("regularMarketTime"), NOW / 1000
            open_ = bool(per.get("start") and per.get("end") and per["start"] <= now_s <= per["end"] and tq and now_s - tq < 1800)
            return m.get("regularMarketPrice"), open_, tq * 1000 if tq else None, ""
        except Exception as e:
            last = e
            time.sleep(1.5)
    raise last


def gaps(F, ST):
    """cours de la vraie action (Nasdaq pour les actions, Yahoo pour l'or, l'argent et les indices) comparé au prix du perp ;
    écart habituel sur 30 jours, marché ouvert ou fermé"""
    proj = ((F.get("proj") or {}).get("by")) or {}
    hist = ST.setdefault("gap_hist", {})
    last = ST.setdefault("gap_last", {})
    out = {}
    ko = []
    CN = {"SP500": ".SPX", "XYZ100": ".NDX", "GOLD": "@GC.1", "SILVER": "@SI.1"}
    cn, why = {}, None
    try:
        cn = cnbc_quotes(list(CN.values()))
    except Exception as e:
        why = f"{type(e).__name__} {getattr(e, 'code', '')}".strip()
    for a, ys in YQ.items():
        coin = "xyz:" + a
        p = proj.get(coin) or {}
        px = p.get("px")
        if not px:
            continue
        try:
            if a in STOCKS:
                spx, open_, tq, sess = nasdaq_quote(a)
                src = "Nasdaq, cours de la vraie action"
            elif cn.get(CN[a]):
                (spx, open_, tq), sess = cn[CN[a]], ""
                src = "CNBC, cours différé" + (" du contrat à terme" if "=F" in ys else " de l’indice")
            else:   # CNBC muet : on tente Yahoo
                spx, open_, tq, sess = yahoo_quote(ys)
                src = "Yahoo, cours différé" + (" du contrat à terme" if "=F" in ys else " de l’indice")
            time.sleep(0.3 if a in STOCKS else 0)
        except Exception as e:
            why = f"{type(e).__name__} {getattr(e, 'code', '')}".strip()
            spx = None
        if not spx:
            ko.append(a)
            v = last.get(coin)   # dernier cours relevé, gardé 45 min au plus (son heure est affichée)
            if v and NOW - v.get("at", 0) < 45 * 60000:
                out[coin] = {**v["v"], "gap": round((px / v["v"]["spx"] - 1) * 100, 3)}
            continue
        t_ms = tq if isinstance(tq, (int, float)) else None
        g = round((px / spx - 1) * 100, 3)
        L = hist.setdefault(coin, [])
        L.append([NOW, g, 1 if open_ else 0])
        hist[coin] = [x for x in L if NOW - x[0] < 30 * 24 * H][-3000:]
        op = sorted(abs(x[1]) for x in hist[coin] if x[2])
        cl = sorted(abs(x[1]) for x in hist[coin] if not x[2])
        med = lambda v: round(v[len(v) // 2], 3) if v else None
        out[coin] = {"spx": spx, "t": t_ms, "tq": tq if not t_ms else None, "open": open_, "sess": sess, "gap": g, "src": src,
                     "typ_open": med(op), "typ_closed": med(cl), "n_open": len(op), "n_closed": len(cl)}
        last[coin] = {"at": NOW, "v": out[coin]}
    if ko:
        ERR["cours des actions"] = (f"pas de réponse pour {', '.join(ko[:6])}" + (f" et {len(ko) - 6} autres" if len(ko) > 6 else "") + (f" ({why})" if why else ""))[:110]
        ERR["cours_n"] = [len(out), len(ko)]
    return out


def earn(F, ST):
    """résultats trimestriels : historique (Nasdaq, recherche du 5 déc.) + dates à venir relevées par le radar, cumulées"""
    E = ST.setdefault("earn", {})
    base = (jload("data/earn_hist.json", {}) or {}).get("by") or {}
    for s, rows in base.items():
        for r in rows:
            E.setdefault(s, {})[r[0]] = {"d": r[0], "when": r[1], "eps": r[2], "est": r[3], "surp": r[4]}
    rc = ((jload("data/radar_state.json", {}) or {}).get("cache") or {}).get("earn") or {}
    for s, v in (rc.get("by") or {}).items():
        try:
            d = dt.datetime.fromtimestamp(v["t"] / 1000, dt.timezone.utc).date().isoformat()
            x = E.setdefault(s, {}).setdefault(d, {"d": d})
            x["when"], x["t"] = v.get("when") or x.get("when"), v["t"]
        except Exception:
            continue
    out = {}
    for s, days in E.items():
        rows = sorted(days.values(), key=lambda r: r["d"])
        out["xyz:" + s] = [r for r in rows if r["d"] >= (dt.date.today() - dt.timedelta(days=420)).isoformat()][-8:]
    return out


def ratings(ST):
    """changements de notes (Finviz) : 5 actions par passage, chaque action relue toutes les 6 h au plus (45 min si la lecture a échoué)"""
    R = ST.setdefault("ratings", {})
    due = lambda s: (R.get(s) or {}).get("at", 0) + (6 * H if (R.get(s) or {}).get("ok") else 0.75 * H)
    todo = sorted(STOCKS, key=due)
    n = 0
    for s in todo:
        if n >= 5 or NOW < due(s):
            break
        n += 1
        try:
            t = get("https://finviz.com/quote.ashx?t=" + s + "&p=d", accept="text/html,application/xhtml+xml")
            rows = []
            ico = r'<span class="company-ticker">(?:<span[^>]*>[^<]*</span>|<img[^>]*>|[^<])*</span>'   # pastille avec l'initiale du courtier
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", re.sub(ico, "", t), flags=re.S | re.I):
                cells = [html.unescape(re.sub(r"<[^>]+>", " ", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S | re.I)]
                cells = [re.sub(r"\s+", " ", c) for c in cells]
                if len(cells) >= 4 and re.fullmatch(r"[A-Z][a-z]{2}(-\d{2}-\d{2}| \d{2}, \d{4})", cells[0]) and re.fullmatch(r"(?i)upgrade|downgrade|reiterated|initiated|resumed|main\w*|target|reit\w*|coverage\w*|added\w*|removed\w*", cells[1].split()[0] if cells[1] else ""):
                    d = dt.datetime.strptime(cells[0], "%b %d, %Y" if "," in cells[0] else "%b-%d-%y").date().isoformat()
                    rows.append([d, cells[1], cells[2][:40], cells[3][:60], (cells[4] if len(cells) > 4 else "")[:40]])
            if not rows:   # tableau refait une nouvelle fois : les relèves et les abaissements sont aussi dans les données du graphique
                for ts, a in re.findall(r'"dateTimestamp":(\d+),"eventType":"chartEvent/ratings","ratings":(\[.*?\])', t):
                    for r in json.loads(a):
                        tx = lambda v: html.unescape(html.unescape(str(v or "")))
                        rows.append([dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).date().isoformat(), tx(r.get("action")), tx(r.get("analyst"))[:40], tx(r.get("rating"))[:60], tx(r.get("targetPrice"))[:40]])
                rows = [list(x) for x in sorted({tuple(r) for r in rows}, reverse=True)]   # la page les contient deux fois
            R[s] = {"at": NOW, "rows": rows[:25] or (R.get(s) or {}).get("rows") or [], "ok": bool(rows)}
            if not rows:
                ERR["notes des analystes"] = s + ": tableau introuvable"
                k = t.find("Upgrade") if "Upgrade" in t else t.find("Downgrade")
                ST["ratings_dbg"] = {"s": s, "len": len(t), "title": (re.search(r"<title>(.*?)</title>", t, re.S | re.I) or [None, ""])[1][:80] if re.search(r"<title>", t, re.I) else "",
                                     "snip": re.sub(r"\s+", " ", t[max(0, k - 600):k + 400]) if k >= 0 else ""}
            time.sleep(1.2)
        except Exception as e:
            R[s] = {"at": NOW, "rows": (R.get(s) or {}).get("rows") or [], "ok": False}
            ERR["notes des analystes"] = f"{s}: {type(e).__name__} {getattr(e, 'code', '')}"[:90]
    cut = (dt.date.today() - dt.timedelta(days=180)).isoformat()
    return {"xyz:" + s: [r for r in (v.get("rows") or []) if r[0] >= cut][:15] for s, v in R.items() if v.get("rows")}


def lists(F, gp):
    proj = ((F.get("proj") or {}).get("by")) or {}
    setups = ((F.get("setups") or {}).get("by")) or {}
    d1 = (jload("data/setups_cache.json", {}) or {}).get("d1") or {}
    L = {k: [] for k in ("hh20", "ll20", "os", "ob", "ext_up", "ext_dn", "vol", "fig", "sup", "res", "gap", "lev")}
    for c, p in proj.items():
        x = p.get("x") or {}
        px = p.get("px")
        if not px:
            continue
        rsi = (x.get("rsi") or {}).get("1j")
        if rsi is not None and rsi < 30:
            L["os"].append({"c": c, "v": rsi, "txt": "RSI jour " + str(rsi)})
        if rsi is not None and rsi > 70:
            L["ob"].append({"c": c, "v": rsi, "txt": "RSI jour " + str(rsi)})
        ema, a4, ad = x.get("ema") or {}, p.get("atr4h"), p.get("atr1d")
        z4 = (px - ema["h20"]) / a4 if ema.get("h20") and a4 else None
        zd = (px - ema["j20"]) / ad if ema.get("j20") and ad else None
        z = max([v for v in (z4, zd) if v is not None], key=abs, default=None)
        if z is not None and z >= 2.5:
            L["ext_up"].append({"c": c, "v": round(z, 1), "txt": "à " + str(round(z, 1)).replace(".", ",") + " fois la variation habituelle au-dessus de sa moyenne 20"})
        if z is not None and z <= -2.5:
            L["ext_dn"].append({"c": c, "v": round(z, 1), "txt": "à " + str(round(-z, 1)).replace(".", ",") + " fois la variation habituelle sous sa moyenne 20"})
        lv = x.get("lv") or {}
        if a4:
            ns = min([px - s[0] for s in lv.get("sup") or [] if s[0] < px] or [None], key=lambda v: v if v is not None else 9e9)
            nr = min([r[0] - px for r in lv.get("res") or [] if r[0] > px] or [None], key=lambda v: v if v is not None else 9e9)
            if ns is not None and ns <= 0.3 * a4:
                L["sup"].append({"c": c, "v": round(ns / a4, 2), "txt": "support à " + str(round(ns / px * 100, 2)).replace(".", ",") + " %"})
            if nr is not None and nr <= 0.3 * a4:
                L["res"].append({"c": c, "v": round(nr / a4, 2), "txt": "résistance à " + str(round(nr / px * 100, 2)).replace(".", ",") + " %"})
        fd = x.get("fund")
        try:
            fd = float(fd)
            if abs(fd) > 15:
                L["lev"].append({"c": c, "v": round(fd, 1), "txt": "beaucoup de paris à la baisse avec levier" if fd < 0 else "beaucoup de paris à la hausse avec levier"})
        except (TypeError, ValueError):
            pass
        cs = d1.get(c)
        if cs and len(cs) > 25:
            done = [k for k in cs if int(k["t"]) + 86400000 <= NOW]
            if len(done) > 22:
                last, prev = done[-1], done[-21:-1]
                if last["c"] > max(k["h"] for k in prev):
                    L["hh20"].append({"c": c, "v": 0, "txt": "clôture au-dessus des 20 dernières séances"})
                if last["c"] < min(k["l"] for k in prev):
                    L["ll20"].append({"c": c, "v": 0, "txt": "clôture sous les 20 dernières séances"})
                va = sum(k.get("v") or 0 for k in prev) / 20
                if va > 0 and (last.get("v") or 0) / va >= 2:
                    L["vol"].append({"c": c, "v": round(last["v"] / va, 1), "txt": "volume du perp ×" + str(round(last["v"] / va, 1)).replace(".", ",") + " hier"})
    for c, rows in setups.items():
        for r in rows:
            if r["state"] in ("formation", "cassure", "confirmee"):
                L["fig"].append({"c": c, "v": 1 if r.get("valid") else 0, "txt": r["name"] + " · " + {"formation": "en formation", "cassure": "cassure en cours", "confirmee": "cassure confirmée"}[r["state"]]})
                break
    for c, g in gp.items():
        lim = 0.5 if g.get("open") else 1.0
        if abs(g["gap"]) >= lim:
            L["gap"].append({"c": c, "v": g["gap"], "txt": ("perp au-dessus" if g["gap"] > 0 else "perp en dessous") + " de la vraie action (" + ("marché ouvert" if g.get("open") else "marché fermé") + ")"})
    NAMES = {"hh20": "Plus haut de 20 séances", "ll20": "Plus bas de 20 séances", "os": "Survendu", "ob": "Suracheté", "ext_up": "Trop étiré vers le haut",
             "ext_dn": "Trop étiré vers le bas", "vol": "Volume inhabituel", "fig": "Figure en cours", "sup": "Collé à un support", "res": "Collé à une résistance",
             "gap": "Écart perp / action", "lev": "Paris à levier déséquilibrés"}
    out = []
    for k, rows in L.items():
        rows.sort(key=lambda r: -abs(r["v"]) if isinstance(r["v"], (int, float)) else 0)
        out.append({"k": k, "name": NAMES[k], "rows": rows[:12]})
    return out


def status(F, ST):
    def iso(s):
        try:
            return int(dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() * 1000)
        except Exception:
            return None

    def at(v):
        if isinstance(v, (int, float)):
            return int(v if v > 1e11 else v * 1000)
        return iso(v)
    e = F.get("errors") or {}
    st_err = [k for k in e if k.startswith("stocktwits:")]
    # vraie lecture de X : heure de la dernière lecture réussie (et non l'heure des alertes ajoutées par danger.py dans le flux)
    xg = jload("data/x_guest.json", {}) or {}
    xt = iso(xg.get("x_ok_at"))
    motif = (xg.get("x_refus") or {}).get("motif")
    xerr = None if (xt and NOW - xt < 3 * H) else ("X refuse les lectures" + (" : " + str(motif) if motif else ""))[:160]
    if (jload("config.json", {}) or {}).get("x_lecture") is False:
        xerr = "Lecture arrêtée : compte suspendu par X. Les dépêches officielles prennent le relais"
    dep = (jload("data/depeches.json", {}) or {}).get("src") or {}
    dpt = max([iso(v.get("ok")) or 0 for v in dep.values() if isinstance(v, dict)] + [0]) or None
    dko = [k for k, v in dep.items() if isinstance(v, dict) and v.get("err")]
    rows = [
        ["collecteur", "Collecteur", at(F.get("generated")), None, 20],
        ["proj", "Projections et verdicts", at((F.get("proj") or {}).get("at")), None, 30],
        ["danger", "Alertes", at(F.get("danger_at")), None, 30],
        ["x", "X (comptes suivis)", xt, xerr, 120],
        ["depeches", "Dépêches (FinancialJuice, Watcher Guru, ZeroHedge)", dpt, (", ".join(dko) + " en panne") if dko else None, 45],
        ["stocktwits", "StockTwits", at(F.get("generated")), (str(len(st_err)) + " fil(s) en erreur") if st_err else None, 30],
        ["presse", "Presse (Google News)", at((F.get("gnews") or {}).get("at")), None, 90],
        ["sec", "Documents officiels SEC", at((F.get("sec") or {}).get("at")), ((F.get("sec") or {}).get("why") or None), 180],
        ["setups", "Setups graphiques", at((F.get("setups") or {}).get("at")), None, 30],
        ["react", "Réaction aux news", at((F.get("react") or {}).get("at")), None, 30],
        ["risques", "Risques mondiaux (GDELT)", at(F.get("risks_at")), F.get("risks_why"), 180],
        ["cours", "Cours des vraies actions", NOW if (ERR.get("cours_n") or [1])[0] else None, ERR.get("cours des actions"), 30],
        ["notes", "Notes des analystes", max([v.get("at", 0) for v in (ST.get("ratings") or {}).values() if v.get("ok")] or [0]) or None, ERR.get("notes des analystes"), 12 * 60],
        ["analystes", "Objectifs des analystes", at((F.get("analyst") or {}).get("at")), (F.get("analyst") or {}).get("fail"), 26 * 60],
        ["signaux", "Signaux du point", at((F.get("signals") or {}).get("at")), None, 30],
    ]
    out = []
    for k, name, t, err, lim in rows:
        age = (NOW - t) / 60000 if t else None
        lvl = "ok" if (t and age <= lim and not err) else ("vieux" if t and not err else "erreur")
        if k == "x" and err and err.startswith("Lecture arrêtée"):
            lvl = "vieux"  # arrêt voulu : orange, pas rouge
        if k == "cours" and err and t and (ERR.get("cours_n") or [0, 9])[1] <= 4:
            lvl = "vieux"  # un à quatre cours manquent sur 26 (les quatre de CNBC par exemple) : orange
        if k == "risques" and err and t and age <= lim:
            lvl = "vieux"  # GDELT refuse, mais la dernière liste a moins de 3 h
        out.append({"k": k, "name": name, "at": t, "err": err, "lvl": lvl, "lim": lim})
    return out


def main():
    F = jload("data/feed.json", None)
    if not F:
        return
    ST = jload("data/tableau_state.json", {})
    out = {}
    for name, fn in (("gap", lambda: gaps(F, ST)), ("earn", lambda: earn(F, ST)), ("ratings", lambda: ratings(ST))):
        try:
            out[name] = fn()
        except Exception as ex:
            ERR[name] = f"{type(ex).__name__}: {str(ex)[:80]}"
            out[name] = {}
    try:
        lst = lists(F, out["gap"])
    except Exception as ex:
        ERR["listes"] = f"{type(ex).__name__}: {str(ex)[:80]}"
        lst = []
    F2 = jload("data/feed.json", None) or F
    F2["gap"] = {"at": NOW, "by": out["gap"], "note": "Cours de la vraie action : Nasdaq ; indices, or et argent : CNBC, différé jusqu'à 15 min. Écart habituel : médiane sur 30 jours de relevés, marché ouvert ou fermé."}
    F2["earn"] = {"at": NOW, "by": out["earn"], "src": "Nasdaq, calendrier des résultats"}
    F2["ratings"] = {"at": NOW, "by": out["ratings"], "src": "Finviz, changements de notes des analystes"}
    F2["lists"] = {"at": NOW, "rows": lst}
    _st = status(F2, ST)
    ERR.pop("cours_n", None)   # compteur interne
    F2["status"] = {"at": NOW, "rows": _st, "err": ERR}
    jsave("data/feed.json", F2)
    jsave("data/tableau_state.json", ST)
    print("tableau:", len(out["gap"]), "écarts ;", len(out["earn"]), "calendriers ;", len(out["ratings"]), "actions notées ;", sum(len(x["rows"]) for x in lst), "lignes de listes ; erreurs", ERR)


if __name__ == "__main__":
    main()
