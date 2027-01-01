"""Notifications web push vers l'iPad (et tout appareil abonné dans le dashboard).

Lit data/feed.json (que collect.py vient d'écrire), repère :
  - un call publié par un compte favori (☆ dans le dashboard) ;
  - un token qui chauffe : N influenceurs différents en 2 h (hors grosses cryptos).
Les abonnements et préférences viennent de Supabase (table push_subs).
La clé privée VAPID est un secret GitHub : VAPID_PRIVATE. Sans elle, rien n'est envoyé.
Le texte d'une notification ne contient jamais de prix (anti-spoil).
Alertes graves (danger.py) : envoyées même pendant les heures calmes, car une info dangereuse n'attend pas le matin.
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, re, sys, time, datetime, urllib.request, urllib.parse
try:
    from danger import nonum  # retire prix et pourcentages d'un texte (anti-spoil)
except Exception:
    def nonum(s):
        return s

PRIV = os.environ.get("VAPID_PRIVATE", "").strip()
SBU = "https://lqefewiwrecdjommktgm.supabase.co/rest/v1/"
SBK = "sb_publishable_IMMxd7lqThb0elf0Z2JwNQ_3Da4tdWq"
STATE = "data/notify_state.json"
MAXN = 5  # au plus 5 notifications par passage, pour ne jamais inonder l'iPad


def sb(path, method="GET"):
    req = urllib.request.Request(SBU + path, method=method, headers={"apikey": SBK, "Authorization": "Bearer " + SBK})
    with urllib.request.urlopen(req, timeout=20) as r:
        b = r.read()
        return json.loads(b) if b else None


def paris_hour():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Europe/Paris")).hour
    except Exception:
        return (datetime.datetime.utcnow().hour + 1) % 24


def quiet(p, h):
    if not p.get("quiet", True):
        return False
    a, b = int(p.get("qFrom", 22)), int(p.get("qTo", 8))
    return (a <= h or h < b) if a > b else (a <= h < b)


JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def macro_events(F, nowp=None):
    """Fed et CPI du calendrier du collecteur (feed.proj.cal). Soir (19 h-21 h) : J-3 et veille ; matin (8 h-11 h) : jour même."""
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Europe/Paris")
    nowp = nowp or datetime.datetime.now(TZ)
    PR = F.get("proj") or {}
    par = PR.get("par") or {}
    hh = lambda d: f"{d.hour} h" + (f" {d.minute:02d}" if d.minute else "")
    evs = []
    for e in (PR.get("cal") or []):
        if not (isinstance(e, list) and len(e) == 2 and e[1] in ("FOMC", "CPI")):
            continue
        d = datetime.datetime.fromtimestamp(float(e[0]) / 1000, TZ)
        dd = (d.date() - nowp.date()).days
        if d > nowp and 0 <= dd <= 3:
            evs.append((d, e[1], dd))
    evs.sort()
    def win(sel):
        if not par.get("ev") or not sel:
            return ""
        a = min(d - datetime.timedelta(hours=par.get("ev_pre", 18)) for d, k, x in sel)
        b = max(d + datetime.timedelta(hours=par.get("ev_post", 2)) for d, k, x in sel)
        return f"de {JOURS[a.weekday()]} {hh(a)} à {(JOURS[b.weekday()] + ' ') if b.date() != a.date() else ''}{hh(b)}"
    TT = {"FOMC": "Fed", "CPI": "Inflation US (CPI)"}
    REL = {0: "aujourd’hui", 1: "demain", 2: "après-demain", 3: "dans 3 jours"}
    out = []
    ids = lambda sel: "|".join(k + d.strftime("%Y%m%d%H%M") for d, k, x in sel)
    if 19 <= nowp.hour < 22 and any(x in (1, 3) for d, k, x in evs):
        sel = [e for e in evs if e[2] >= 1]
        title = " · ".join(f"{TT[k]} {REL[x]}" for d, k, x in sel)
        parts = [(f"décision de taux de la Fed {JOURS[d.weekday()]} à {hh(d)}" if k == "FOMC" else f"inflation US {JOURS[d.weekday()]} à {hh(d)}") for d, k, x in sel]
        body = ", ".join(parts)
        body = body[0].upper() + body[1:] + "."
        w = win([e for e in sel if e[2] <= sel[0][2] + 1])
        if w:
            body += f" Le dashboard ne proposera pas de nouvelle entrée {w}."
        out.append({"k": "macro:soir:" + nowp.strftime("%Y%m%d") + ":" + ids(sel), "type": "macro", "title": title[:90], "body": body[:230], "tag": "macro", "url": "/"})
    today = [e for e in evs if e[2] == 0]
    if 8 <= nowp.hour < 11 and today:
        d, k, x = today[0]
        title = ("Fed ce soir à " + hh(d)) if (k == "FOMC" and d.hour >= 18) else f"{TT[k]} aujourd’hui à {hh(d)}"
        if len(today) > 1:
            title += " · " + " · ".join(f"{TT[k2]} à {hh(d2)}" for d2, k2, x2 in today[1:])
        w = win(today)
        body = (f"Le dashboard ne propose plus de nouvelle entrée {w}." if w else "Le marché peut bouger fort dans les deux sens.")
        out.append({"k": "macro:jour:" + nowp.strftime("%Y%m%d") + ":" + ids(today), "type": "macro", "title": title[:90], "body": body[:230], "tag": "macro", "url": "/"})
    return out


def main():
    TG_T, TG_C = os.environ.get("TELEGRAM_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT", "").strip()
    if not PRIV and not TG_T:
        print("notify: ni VAPID_PRIVATE ni TELEGRAM_TOKEN, rien à envoyer")
        return
    webpush = WebPushException = None
    if PRIV:
        try:
            from pywebpush import webpush, WebPushException
        except ImportError:
            print("notify: pywebpush absent")
    F = json.load(open("data/feed.json"))
    try:
        S = json.load(open(STATE))
    except Exception:
        S = {}
    first_run = not S.get("init")
    sent = S.get("sent", {})
    now = time.time()
    sent = {k: v for k, v in sent.items() if now - v < 3 * 86400}

    try:
        subs = sb("push_subs?select=endpoint,sub,prefs") or []
    except Exception as e:
        print("notify: lecture des abonnements impossible", e)
        return
    all_prefs = [(s.get("prefs") or {}) for s in subs]
    subs = [s for s in subs if (s.get("prefs") or {}).get("on")] if (PRIV and webpush) else []
    try:
        vip = {h.lower() for h in ((sb("influ_prefs?id=eq.analyserxxx&select=vip") or [{}])[0].get("vip") or [])}
    except Exception:
        vip = set()

    top = {r[0]: r[1] for r in (F.get("top") or [])}
    def big(T):
        return T in top and top[T] <= 100

    ts = lambda t: datetime.datetime.fromisoformat(t["t"].replace("Z", "+00:00")).timestamp()
    tw = [t for t in (F.get("influ") or []) if not t.get("rt") and t.get("t")]
    events = []
    # 1) call d'un favori (2 dernières heures)
    for t in tw:
        if t["h"].lower() in vip and t.get("tickers") and now - ts(t) < 2 * 3600:
            k = "vip:" + t["url"]
            tk = " ".join("$" + x for x in t["tickers"][:3])
            body = (t.get("fr") or "").replace("&amp;", "&").replace("\n", " ")
            events.append({"k": k, "type": "vip", "title": f"@{t['h']} a call {tk}", "body": body[:140], "tag": k, "url": "/"})
    # 2) token qui chauffe : comptes distincts sur 2 h
    acc = {}
    for t in tw:
        if now - ts(t) > 2 * 3600:
            continue
        tks = t.get("tickers") or []
        if len(tks) > 4:
            continue
        for T in tks:
            if big(T):
                continue
            acc.setdefault(T, {})
            acc[T].setdefault(t["h"], ts(t))
    for T, m in acc.items():
        n = len(m)
        if n >= 2:
            hs = sorted(m, key=lambda h: m[h])
            step = max(x for x in (2, 3, 4, 5, 7, 10, 15, 20) if x <= n)  # paliers : pas une notification à chaque compte de plus
            events.append({"k": f"heat:{T}:{step}", "type": "heat", "n": n, "T": T,
                           "title": f"${T} chauffe : {n} influenceurs en 2 h",
                           "body": "Dans l'ordre : " + ", ".join("@" + h for h in hs[:5]) + ("…" if n > 5 else ""),
                           "tag": "heat:" + T, "url": "/"})

    # 3) déclencheur : un des 5 comptes « À suivre » call un token dont personne n'avait parlé ces 7 derniers jours
    top5 = [r["h"].lower() for r in (F.get("follow") or [])[:5]]
    hidden = set()
    try:
        hidden = {str(x).upper() for x in (json.load(open("config.json")).get("tok_hidden") or [])}
    except Exception:
        pass
    try:  # tokens masqués depuis le dashboard
        import urllib.request as _u
        _rq = _u.Request("https://lqefewiwrecdjommktgm.supabase.co/rest/v1/influ_prefs?id=eq.analyserxxx&select=tok_hidden",
                         headers={"apikey": "sb_publishable_IMMxd7lqThb0elf0Z2JwNQ_3Da4tdWq", "User-Agent": "perps-collector"})
        with _u.urlopen(_rq, timeout=10) as _r:
            _j = json.loads(_r.read() or b"[]")
        hidden |= {str(x).upper().lstrip("$") for x in ((_j[0].get("tok_hidden") or []) if _j else [])}
    except Exception:
        pass
    for t in tw:
        if t["h"].lower() not in top5 or now - ts(t) > 2 * 3600:
            continue
        for T in (t.get("tickers") or [])[:3]:
            if big(T) or T in hidden:
                continue
            t0 = ts(t)
            before = [u for u in tw if T in (u.get("tickers") or []) and t0 - 7 * 86400 <= ts(u) < t0 - 60]
            if before:
                continue
            rk = [r["h"].lower() for r in (F.get("follow") or [])].index(t["h"].lower()) + 1
            events.append({"k": "trig:" + t["url"] + ":" + T, "type": "trig", "title": f"@{t['h']} (n°{rk} à suivre) call ${T}",
                           "body": "Nouveau token, personne n'en parlait avant lui. " + (t.get("fr") or "").replace("\n", " ")[:110], "tag": "trig:" + T, "url": "/"})
    # 4) alertes graves (danger.py) : notifications déjà rédigées, sans prix ; seulement les toutes fraîches (moins de 3 h)
    for a in (F.get("danger") or []):
        for e in (a.get("push") or []) if isinstance(a, dict) else []:
            try:
                if now * 1000 - float(e.get("t") or 0) > 3 * 3600 * 1000:
                    continue
                events.append({"k": str(e["k"]), "type": "danger", "title": str(e.get("title") or "ALERTE GRAVE")[:90],
                               "body": str(e.get("body") or "")[:230], "tag": str(e["k"]), "url": "/"})
            except Exception:
                continue
    # 5) radar : un actif passe à « Entrer » (textes déjà sans prix) ; respecte les heures calmes
    for e in (((F.get("radar") or {}).get("push")) or []):
        try:
            if now * 1000 - float(e.get("t") or 0) > 2 * 3600 * 1000:
                continue
            events.append({"k": str(e["k"]), "type": "radar", "title": str(e.get("title") or "")[:90], "body": str(e.get("body") or "")[:230], "tag": str(e["k"]), "url": "/"})
        except Exception:
            continue
    # 6) couverture à envisager (phase 6) : seulement pour les actifs que l'appareil déclare détenir (prefs.held, symboles sans montants)
    for a in (F.get("danger") or []):
        try:
            if not isinstance(a, dict) or not a.get("active") or now * 1000 - float(a.get("first") or 0) > 3 * 3600 * 1000:
                continue
            if a.get("denied") or a.get("kind") == "good":  # une bonne nouvelle ne demande pas de couverture
                continue
            asset = str(a.get("asset") or "").upper()
            events.append({"k": "hedge:" + str(a.get("id")), "type": "hedge", "asset": asset, "title": "Couverture à envisager sur un actif que tu détiens",
                           "body": "Raison : " + ("mauvaise nouvelle" if a.get("kind") == "bad" else "alerte grave") + ". Ouvre le dashboard pour le détail.", "tag": "hedge:" + asset, "url": "/"})
        except Exception:
            continue
    for r in (((F.get("radar") or {}).get("rows")) or []):
        try:
            ev = r.get("ev") or {}
            if ev.get("earn_h") is not None and 0 <= ev["earn_h"] <= 48:
                asset = str(r.get("c") or "").split(":")[-1].upper()
                events.append({"k": "hedge:earn:" + asset + ":" + str(ev.get("earn_t")), "type": "hedge", "asset": asset,
                               "title": "Couverture à envisager sur un actif que tu détiens", "body": "Raison : résultats de l’entreprise dans moins de 48 h.",
                               "tag": "hedge:" + asset, "url": "/"})
        except Exception:
            continue
    # 7) signaux « Le point sur » (signals.py) : une bougie 1 h a clôturé au-delà d'un seuil, sur un actif suivi ; textes sans prix
    for e in (((F.get("signals") or {}).get("push")) or []):
        try:
            if now * 1000 - float(e.get("t") or 0) > 2 * 3600 * 1000:
                continue
            events.append({"k": str(e["k"]), "type": "sig", "asset": str(e.get("asset") or ""), "title": str(e.get("title") or "")[:90],
                           "body": str(e.get("body") or "")[:230], "tag": "sig:" + str(e.get("asset") or ""), "url": "/"})
        except Exception:
            continue
    # 8) setups graphiques (setups.py) : cassure confirmée d'une figure journalière ; textes sans prix
    for e in (((F.get("setups") or {}).get("push")) or []):
        try:
            if now * 1000 - float(e.get("t") or 0) > 6 * 3600 * 1000:
                continue
            events.append({"k": str(e["k"]), "type": "sig", "asset": str(e.get("asset") or ""), "title": str(e.get("title") or "")[:90],
                           "body": str(e.get("body") or "")[:230], "tag": "setup:" + str(e.get("asset") or ""), "url": "/"})
        except Exception:
            continue
    # 9) rendez-vous macro (Fed, CPI) : le soir 3 jours avant et la veille, puis le matin du jour même ; sans aucun chiffre de marché
    try:
        events += macro_events(F)
    except Exception as ex:
        print("notify: rendez-vous macro ignorés", type(ex).__name__)
    # 10) dossiers et documents officiels (voie rapide perps-flash /off, 7 déc.) : seulement pour les actifs détenus (prefs.held) ;
    #     un document « Majeur » (8-K grave, fin d'un accord, communiqué de fusion rompue…) ou un dossier qui se ferme ; textes sans prix
    try:
        with urllib.request.urlopen(urllib.request.Request("https://perps-flash.cryptoradar-pilot.workers.dev/off", headers={"User-Agent": "perps-collector"}), timeout=20) as r:
            OFF = json.loads(r.read() or b"{}")
        for x in (OFF.get("items") or []):
            if int(x.get("lvl") or 0) < 3 or now * 1000 - float(x.get("t") or 0) > 2 * 3600 * 1000:
                continue
            src = ("SEC " + str(x.get("form") or "")) if x.get("src") == "SEC" else str(x.get("src") or "communiqué")
            for a_ in [x.get("s")] + list(x.get("also") or []):
                if a_:
                    events.append({"k": "off:" + str(x.get("id")) + ":" + str(a_), "type": "dossier", "asset": str(a_).upper(), "title": f"{a_} : document officiel majeur ({src})"[:90],
                                   "body": (str(x.get("fr") or x.get("head") or "") + ". Tu as une position dessus.")[:230], "tag": "off:" + str(a_), "url": "/"})
        for d in (OFF.get("dos") or []):
            if d.get("st") != "closed" or not d.get("conf") or now * 1000 - float(d.get("closed") or 0) > 2 * 3600 * 1000:
                continue
            for a_ in (d.get("ss") or []):
                events.append({"k": "dosc:" + str(d.get("id")) + ":" + str(a_), "type": "dossier", "asset": str(a_).upper(), "title": f"{a_} : dossier clos"[:90],
                               "body": (str(d.get("fr") or d.get("title") or "") + ". Tu as une position dessus.")[:230], "tag": "off:" + str(a_), "url": "/"})
    except Exception as ex:
        print("notify: documents officiels ignorés", type(ex).__name__)
    # 11) rappel macro dans l'heure (Fed, CPI) pour qui a des positions : vérifier ses stops ; sans chiffre de marché
    try:
        from zoneinfo import ZoneInfo
        for e in (((F.get("proj") or {}).get("cal")) or []):
            if isinstance(e, list) and len(e) == 2 and e[1] in ("FOMC", "CPI") and 0 < float(e[0]) - now * 1000 <= 75 * 60 * 1000:
                d = datetime.datetime.fromtimestamp(float(e[0]) / 1000, ZoneInfo("Europe/Paris"))
                hh = f"{d.hour} h" + (f" {d.minute:02d}" if d.minute else "")
                nm = "Décision de la Fed" if e[1] == "FOMC" else "Inflation US (CPI)"
                events.append({"k": "macroh:" + e[1] + ":" + str(int(e[0])), "type": "macroh", "title": f"{nm} à {hh}",
                               "body": "Dans moins d’une heure. Tu as des positions ouvertes : vérifie tes stops.", "tag": "macro", "url": "/"})
    except Exception as ex:
        print("notify: rappel macro ignoré", type(ex).__name__)
    # 12) une machine du système ne donne plus rien depuis plus de deux heures (machines.py) ; respecte les heures calmes
    try:
        import machines
        events += machines.alertes(json.load(open("data/machines.json", encoding="utf-8")))
    except Exception as ex:
        print("notify: état des machines ignoré", type(ex).__name__)
    for e in events:  # anti-spoil : aucun prix ni pourcentage dans le texte d'une notification
        e["title"], e["body"] = nonum(e["title"]), nonum(e["body"])
    new = [e for e in events if e["k"] not in sent]
    for e in new:
        sent[e["k"]] = now
    S.update({"init": True, "sent": sent, "at": datetime.datetime.utcnow().isoformat() + "Z"})
    if first_run:
        print(f"notify: premier passage, {len(new)} évènements mémorisés sans envoi")
        json.dump(S, open(STATE, "w"))
        return
    h = paris_hour()
    count = 0
    for s in subs:
        p = s.get("prefs") or {}
        mine = [e for e in new if e["type"] == "danger" and p.get("danger", True)]  # alerte grave : même la nuit
        held = {str(x).upper() for x in (p.get("held") or [])}
        mine += [e for e in new if e["type"] == "hedge" and p.get("hedge", True) and e.get("asset") in held and ("alerte grave" in e["body"] or "mauvaise nouvelle" in e["body"] or not quiet(p, h))]
        mine += [e for e in new if e["type"] == "dossier" and p.get("dossier", True) and e.get("asset") in held]  # majeur sur un actif détenu : même la nuit
        mine += [e for e in new if e["type"] == "macroh" and p.get("macro", True) and held and not quiet(p, h)]
        if not quiet(p, h):
            mine += [e for e in new if (e["type"] == "mach" and p.get("mach", True)) or (e["type"] == "radar" and p.get("radar", True)) or (e["type"] == "sig" and p.get("sig", True)) or (e["type"] == "macro" and p.get("macro", True)) or (e["type"] == "trig" and p.get("trig", True)) or (e["type"] == "vip" and p.get("vip", True)) or
                     (e["type"] == "heat" and p.get("heat", True) and e["n"] >= int(p.get("heatMin", 3)))]
        # pour un même token qui chauffe, une seule notification (le palier le plus haut)
        best = {}
        for e in mine:
            key = e.get("T") or e["k"]
            if key not in best or e.get("n", 0) > best[key].get("n", 0):
                best[key] = e
        masked = {str(x).upper() for x in (p.get("mask") or [])}
        for e in sorted(best.values(), key=lambda e: 0 if e["type"] == "danger" else 1)[:MAXN]:
            try:
                msg = {k: e[k] for k in ("title", "body", "tag", "url")}
                ek = str(e.get("k") or "")
                hay = (ek + " " + str(e.get("T") or "") + " " + str(e.get("title") or "")).upper()
                if masked and any(re.search(r"(?<![A-Z0-9])\$?" + re.escape(m) + r"(?![A-Z0-9])", hay) for m in masked):
                    msg["title"], msg["body"] = "Un actif masqué a bougé", "Ouvre le dashboard pour voir lequel (anti-spoil par actif)."
                webpush(subscription_info=s["sub"], data=json.dumps(msg),
                        vapid_private_key=PRIV, vapid_claims={"sub": "mailto:collecteur@users.noreply.github.com"},
                        ttl=4 * 3600 if e["type"] == "danger" else 3600)
                count += 1
            except WebPushException as ex:
                code = getattr(ex.response, "status_code", None)
                print("notify: échec", code)
                if code in (404, 410):
                    try:
                        sb("push_subs?endpoint=eq." + urllib.parse.quote(s["endpoint"], safe=""), "DELETE")
                    except Exception:
                        pass
                    break
            except Exception as ex:
                print("notify: erreur", type(ex).__name__)
    # Telegram (secours gratuit) : mêmes règles que l'appareil iPad (préférences enregistrées), sinon règles par défaut
    if TG_T and TG_C:
        p = next((q for q in all_prefs if q), {})
        mine = [e for e in new if e["type"] == "danger" and p.get("danger", True)]
        held = {str(x).upper() for x in (p.get("held") or [])}
        mine += [e for e in new if e["type"] == "hedge" and p.get("hedge", True) and e.get("asset") in held and ("alerte grave" in e["body"] or "mauvaise nouvelle" in e["body"] or not quiet(p, h))]
        mine += [e for e in new if e["type"] == "dossier" and p.get("dossier", True) and e.get("asset") in held]  # majeur sur un actif détenu : même la nuit
        mine += [e for e in new if e["type"] == "macroh" and p.get("macro", True) and held and not quiet(p, h)]
        if not quiet(p, h):
            mine += [e for e in new if e["type"] in ("radar", "sig", "trig", "vip", "macro", "mach") and p.get(e["type"], True)]
        masked = {str(x).upper() for x in (p.get("mask") or [])}
        for e in mine[:MAXN]:
            title, body = e["title"], e["body"]
            hay = (str(e.get("k") or "") + " " + str(e.get("T") or "") + " " + title).upper()
            if masked and any(re.search(r"(?<![A-Z0-9])\$?" + re.escape(m) + r"(?![A-Z0-9])", hay) for m in masked):
                title, body = "Un actif masqué a bougé", "Ouvre le dashboard pour voir lequel (anti-spoil par actif)."
            try:
                data = urllib.parse.urlencode({"chat_id": TG_C, "text": title + "\n" + body, "disable_web_page_preview": "true"}).encode()
                urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{TG_T}/sendMessage", data=data), timeout=15).read()
                count += 1
            except Exception as ex:
                print("notify: telegram en échec", type(ex).__name__)
    json.dump(S, open(STATE, "w"))
    print(f"notify: {len(new)} nouveaux évènements, {count} notifications envoyées ({len(subs)} appareil(s){', Telegram' if TG_T and TG_C else ''})")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("notify: erreur générale", type(e).__name__, e)
