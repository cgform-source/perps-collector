"""Radar (phase 2 du dashboard V2).

Classe tout l'univers par qualité de signal avec les mêmes règles que le verdict du dashboard
(Entrer / Attendre / Éviter), prépare le briefing du matin et repère les passages vers « Entrer ».

Sources, toutes gratuites et sans clé :
  - data/feed.json : projections du moteur (proj.py) et alertes graves (danger.py) ;
  - data/lab.json : mesures du laboratoire (frais compris, intervalles de confiance) ;
  - Nasdaq : calendrier des résultats trimestriels (Yahoo refuse souvent les serveurs GitHub) ;
  - Nasdaq : dernière clôture des actions, pour l'écart perp / clôture (risque de gap) ;
  - OKX : funding des cryptos, comparé à celui d'Hyperliquid (Bybit et Binance refusent les serveurs GitHub).

Écrit feed["radar"] (rangées, briefing, notifications) et data/radar_state.json.
Le texte des notifications ne contient jamais de prix (anti-spoil). Aucun ordre n'est passé.
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, datetime as dt, urllib.request, urllib.parse
from zoneinfo import ZoneInfo

FEED = os.environ.get("RADAR_FEED", "data/feed.json")
LABF = os.environ.get("RADAR_LAB", "data/lab.json")
STATE = os.environ.get("RADAR_STATE", "data/radar_state.json")
OFFLINE = os.environ.get("RADAR_OFFLINE") == "1"
PARIS, NY = ZoneInfo("Europe/Paris"), ZoneInfo("America/New_York")
NOW = int(os.environ.get("RADAR_NOW") or time.time() * 1000)
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
      "Accept": "application/json, text/plain, */*"}
ERR = {}
NOT_STOCK = {"SP500", "XYZ100", "GOLD", "SILVER", "CL", "BRENTOIL", "COPPER", "NATGAS", "PLATINUM", "PALLADIUM", "URANIUM", "EUR", "JPY", "GBP", "DXY", "VIX"}
INDEX = {"SP500", "XYZ100", "NDX", "US500", "DJI", "US30"}


def jload(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def jsave(p, v):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, p)


def get(url, timeout=12, raw=False):
    if OFFLINE:
        raise RuntimeError("hors ligne")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        b = r.read()
    return b.decode("utf-8", "replace") if raw else json.loads(b)


def sym(c):
    return c.split(":")[-1]


def cls(c):
    s = sym(c)
    if ":" not in c:
        return "crypto"
    return "indice/matière" if (s in NOT_STOCK or s in INDEX) else "action"


def paris(ms=None):
    return dt.datetime.fromtimestamp((ms or NOW) / 1000, PARIS)


def R(v):
    """Résultat moyen en dollars pour 25 $ risqués par trade (réglage par défaut de la page), au lieu de « R »."""
    if v is None:
        return "—"
    d = v * 25
    if abs(d) < 0.005:
        return "0,00 $"
    return ("+" if d > 0 else "−") + f"{abs(d):.2f}".replace(".", ",") + " $"


def pc(v):
    return f"{abs(v):.1f}".replace(".", ",") + " %"


def px(v):
    if v is None:
        return "—"
    return f"{v:,.2f}".replace(",", " ") if v >= 100 else f"{v:.3f}" if v < 10 else f"{v:.2f}"


def hh(h):
    if h is None:
        return "—"
    return f"≈ {max(5, round(h * 60 / 5) * 5)} min" if h < 1 else f"≈ {round(h)} h"


# ---------------------------------------------------------------- données externes (avec cache)
RESF = os.environ.get("RADAR_RES", "data/resultats.json")


def cotees():
    """Toutes les actions cotées chez Hyperliquid (marché « xyz »), pour le fichier des jours de résultats. Vide si le service ne répond pas."""
    if OFFLINE:
        return set()
    try:
        q = urllib.request.Request("https://api.hyperliquid.xyz/info", data=b'{"type":"meta","dex":"xyz"}', headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(q, timeout=15) as r:
            j = json.loads(r.read())
        return {sym(u["name"]).upper() for u in j.get("universe") or [] if not u.get("isDelisted")} - NOT_STOCK
    except Exception as e:
        ERR["cotées"] = type(e).__name__
        return set()


def resultats(jours, ok):
    """data/resultats.json : {SYMBOLE: [jours de résultats]}, date de New York. Un jour passé reste trois jours ; une date à venir suit le calendrier, même si elle change."""
    if ok < 8:  # calendrier incomplet : l'ancien fichier reste
        return
    auj = dt.datetime.now(NY).date().isoformat()
    vieux = dt.date.fromisoformat(auj) - dt.timedelta(days=3)
    R = {k: set(v) for k, v in jours.items()}
    for k, v in ((jload(RESF, {}) or {}).get("R") or {}).items():
        for x in v:
            if vieux.isoformat() <= x < auj:
                R.setdefault(k, set()).add(x)
    jsave(RESF, {"v": 1, "at": NOW, "R": {k: sorted(v) for k, v in sorted(R.items()) if v}})


def earnings(stocks, cache):
    """Calendrier Nasdaq des 45 prochains jours (≈ 32 jours ouvrés), rafraîchi toutes les 12 h (onglet Agenda)."""
    old = cache.get("earn") or {}
    if old.get("at") and NOW - old["at"] < 12 * 3600e3 and (OFFLINE or os.path.exists(RESF)):
        return old.get("by") or {}
    by, ok = {}, 0
    cot, jours = cotees(), {}
    d = paris().date()
    for k in range(45):
        day = d + dt.timedelta(days=k)
        if day.weekday() >= 5:
            continue
        try:
            j = get("https://api.nasdaq.com/api/calendar/earnings?date=" + day.isoformat(), timeout=15)
            rows = (((j or {}).get("data") or {}).get("rows")) or []
            ok += 1
            for r in rows:
                s = str(r.get("symbol") or "").upper()
                if s in cot:
                    jours.setdefault(s, set()).add(day.isoformat())
                if s not in stocks or s in by:
                    continue
                w = str(r.get("time") or "")
                hm = (8, 0) if "pre" in w else (16, 15) if "after" in w else (12, 0)
                t = dt.datetime(day.year, day.month, day.day, hm[0], hm[1], tzinfo=NY)
                by[s] = {"t": int(t.timestamp() * 1000), "when": "avant l’ouverture" if "pre" in w else "après la clôture" if "after" in w else "heure non précisée"}
        except Exception as e:
            ERR["résultats"] = f"{day}: {type(e).__name__} {getattr(e, 'code', '')}"[:90]
        time.sleep(0.8)
    if ok < 3:  # Nasdaq indisponible : on garde l'ancienne version et on réessaie dans 2 h
        cache["earn"] = {"at": NOW - 10 * 3600e3, "by": old.get("by") or {}}
        return old.get("by") or {}
    cache["earn"] = {"at": NOW, "by": by}
    if cot:
        resultats(jours, ok)
    return by


def closes(stocks, cache):
    """Dernière clôture officielle (Nasdaq, historique quotidien), rafraîchie toutes les 30 min."""
    old = cache.get("close") or {}
    if old.get("at") and NOW - old["at"] < 30 * 60e3:
        return old.get("by") or {}
    by = dict(old.get("by") or {})
    n = 0
    d1 = paris().date()
    d0 = d1 - dt.timedelta(days=10)
    for s in sorted(stocks):
        try:
            j = get(f"https://api.nasdaq.com/api/quote/{s}/historical?assetclass=stocks&fromdate={d0}&todate={d1}&limit=3", timeout=12)
            rows = ((((j or {}).get("data") or {}).get("tradesTable") or {}).get("rows")) or []
            if rows:
                c = float(str(rows[0].get("close") or "").replace("$", "").replace(",", ""))
                by[s] = {"c": c, "d": rows[0].get("date")}
                n += 1
        except Exception as e:
            ERR["clôtures"] = f"{s}: {type(e).__name__} {getattr(e, 'code', '')}"[:90]
        time.sleep(0.35)
    cache["close"] = {"at": NOW if n else NOW - 20 * 60e3, "by": by}
    return by


def funding(cryptos, cache):
    """Funding OKX (8 h) converti en %/an, rafraîchi toutes les 30 min."""
    old = cache.get("fund") or {}
    if old.get("at") and NOW - old["at"] < 30 * 60e3:
        return old.get("by") or {}
    by = {}
    for c in cryptos:
        r = {}
        try:
            j = get(f"https://www.okx.com/api/v5/public/funding-rate?instId={c}-USDT-SWAP", timeout=10)
            d = (j.get("data") or [{}])[0]
            if d.get("fundingRate") not in (None, ""):
                r["okx"] = round(float(d["fundingRate"]) * 3 * 365 * 100, 1)
        except Exception as e:
            ERR["funding okx"] = f"{c}: {type(e).__name__} {getattr(e, 'code', '')}"[:90]
        if r:
            by[c] = r
        time.sleep(0.25)
    cache["fund"] = {"at": NOW if by else NOW - 20 * 60e3, "by": by or old.get("by") or {}}
    return cache["fund"]["by"]


# ---------------------------------------------------------------- le verdict (mêmes règles que le dashboard)
def lab_slim(j):
    me = ((j or {}).get("engines") or {}).get("moteur actuel")
    if not me:
        return None
    sw = (me.get("par_profil") or {}).get("moteur (sorties actuelles, swing)") or {}
    return {"at": j.get("at"), "min": j.get("min_n") or 30, "prof": me.get("profils") or {}, "setup": sw.get("setup") or {},
            "cs": sw.get("classe_sens") or {}, "emp": sw.get("emplacement_v1") or {}, "actif": sw.get("actif") or {}}


def mid(b):
    return (b[0] + b[1]) / 2 if isinstance(b, (list, tuple)) else b


def judge(c, P, L, ev):
    bias = P.get("bias") or "neutre"
    o = {"c": c, "cls": cls(c), "state": "eviter", "bias": bias, "setup": "", "why": "", "q": -9.0, "lab": None, "trig": None,
         "px": P.get("px"), "at": P.get("at"), "conf": P.get("conf")}
    tr = P.get("open") if (P.get("open") or {}).get("bias") == bias else None
    o["setup"] = str((tr or {}).get("setup") or P.get("setup") or "")
    pl = None
    if tr and tr.get("e") and tr.get("sl") is not None:
        pl = {"e": tr["e"], "sl": tr["sl"], "tp": tr.get("tp")}
    elif P.get("plan"):
        pl = P["plan"]
    if bias == "neutre":
        lean = (P.get("lean") or {}).get("txt")
        o["why"] = "Pas de direction nette : " + (lean[0].lower() + lean[1:] + "." if lean else "les signaux se contredisent.")
        return o
    if not L:
        o["why"] = "Mesures du laboratoire indisponibles : rien de prouvé."
        return o
    g, gc = L["setup"].get(o["setup"]), L["cs"].get(cls(c) + " · " + bias)
    ga = L.get("actif", {}).get(c)
    if g:
        o["lab"] = {"n": g.get("n"), "net": g.get("net"), "ci": g.get("net_ci"), "v": g.get("verdict")}
    if ga:
        o["lab_a"] = {"n": ga.get("n"), "net": ga.get("net"), "ci": ga.get("net_ci"), "v": ga.get("verdict")}
    lows = [x.get("net_ci")[0] for x in (g, gc, ga) if x and x.get("net_ci")]
    if lows:  # qualité du signal : moyenne des bornes basses (setup, classe et sens, actif) ; plus c'est haut, plus c'est proche d'un avantage prouvé
        o["q"] = round(sum(lows) / len(lows), 3)
    if ev.get("grave"):
        o["why"] = "Alerte grave sur l’actif : mouvement violent possible dans les deux sens."
        o["q"] -= 1
        return o
    if ev.get("earn_h") is not None and ev["earn_h"] <= 24:
        o["why"] = "Résultats dans moins de 24 h : risque de gap, pas de nouvelle position."
        o["q"] -= 1
        return o
    fav = g and g.get("verdict") == "favorable" and not (gc and str(gc.get("verdict", "")).startswith("défavorable"))
    if not fav:
        if g:
            word = "défavorable" if str(g.get("verdict", "")).startswith("défavorable") else "rien de prouvé"
            o["why"] = f"{o['setup']} : {R(g.get('net'))} par trade (pour 25 $ risqués) sur {g.get('n')} cas, frais compris ({word})."
        else:
            o["why"] = f"{o['setup'] or 'Ce setup'} : moins de {L.get('min', 30)} cas mesurés, rien de prouvé."
        return o
    if not pl or not pl.get("e"):
        o["why"] = "Setup favorable, mais pas de plan chiffré."
        return o
    lo, hi = min(pl["e"]), max(pl["e"])
    p = P.get("px") or 0
    tol = (P.get("atr4h") or 0) * 0.1
    tm = (tr or {}).get("tm") or P.get("tm") or {}
    o["trig"] = {"lo": lo, "hi": hi, "sl": pl.get("sl"), "dist": round(abs(p - (lo if p < lo else hi)) / p * 100, 2) if p else None,
                 "delay": tm.get("fill"), "n": tm.get("n")}
    pr = paris()
    closed = pr.weekday() >= 5 or pr.hour >= 20
    base = f"{o['setup']} : {R(g.get('net'))} par trade (pour 25 $ risqués) sur {g.get('n')} cas, frais compris"
    if closed:
        o["state"], o["why"] = "attendre", base + ". Pas d’entrée après 20 h ni le week-end."
    elif lo - tol <= p <= hi + tol:
        o["state"], o["why"] = "entrer", base + ", et le prix est dans la zone."
    else:
        o["state"], o["why"] = "attendre", f"{o['setup']} : on attend que le prix revienne dans la zone {px(lo)} – {px(hi)}."
    return o


# ---------------------------------------------------------------- briefing du matin
def brief(rows, cal, earn_by):
    pr = paris()
    opp = [r for r in rows if r["state"] in ("entrer", "attendre")][:5]
    near = [r for r in rows if r["state"] == "eviter" and r.get("lab") and r["lab"].get("ci") and not r["ev"].get("grave") and r["ev"].get("earn_h") is None]
    near.sort(key=lambda r: -r["q"])
    traps = []
    for r in rows:
        why = None
        if r.get("ev", {}).get("grave"):
            why = "alerte grave en cours"
        elif r.get("ev", {}).get("earn_h") is not None and r["ev"]["earn_h"] <= 30:
            why = "résultats " + r["ev"]["earn_txt"]
        elif r.get("gap") is not None and abs(r["gap"]) >= 2:
            why = f"écart de {pc(r['gap'])} avec la dernière clôture : risque de gap à l’ouverture"
        elif r["cls"] == "action" and r["bias"] == "long" and r.get("lab") and str(r["lab"].get("v", "")).startswith("défavorable"):
            why = "le moteur penche à l’achat, mais les achats sur actions perdent au laboratoire"
        elif r.get("fund_gap") is not None and abs(r["fund_gap"]) >= 15:
            why = "funding très différent d’une plateforme à l’autre : positions chargées d’un côté"
        if why:
            traps.append({"c": r["c"], "why": why})
    evs = []
    for t, k in cal:
        if NOW <= t <= NOW + 24 * 3600e3 and k != "SPEECH":
            evs.append({"t": t, "txt": {"FOMC": "Décision de la Fed", "CPI": "Inflation américaine (CPI)"}.get(k, str(k))})
    for s, e in earn_by.items():
        if NOW <= e["t"] <= NOW + 24 * 3600e3:
            evs.append({"t": e["t"], "txt": f"Résultats {s} ({e['when']})"})
    evs.sort(key=lambda e: e["t"])
    head = (f"{len(opp)} opportunité(s) mesurée(s) favorable(s) au laboratoire." if opp else
            "Aucune opportunité prouvée aujourd’hui : le laboratoire ne trouve pas de setup gagnant après frais. Le bon trade du jour peut être de ne rien faire.")
    return {"at": NOW, "day": pr.strftime("%Y-%m-%d"), "head": head,
            "opp": [{"c": r["c"], "state": r["state"], "why": r["why"]} for r in opp],
            "near": [{"c": r["c"], "why": f"{r['setup']} : intervalle {R(r['lab']['ci'][0])} à {R(r['lab']['ci'][1])} sur {r['lab']['n']} cas" + (f" ; sur cet actif {R(r['lab_a']['net'])} ({r['lab_a']['n']} cas)" if r.get("lab_a") else "")} for r in near[:5]] if not opp else [],
            "traps": traps[:5], "events": [{"t": e["t"], "txt": e["txt"]} for e in evs[:8]]}


# ---------------------------------------------------------------- principal
def main():
    F = jload(FEED, {})
    P_all = ((F.get("proj") or {}).get("by")) or {}
    if not P_all:
        print("radar : pas de projections, rien à faire")
        return
    L = lab_slim(jload(LABF, {}))
    S = jload(STATE, {})
    cache = S.setdefault("cache", {})
    coins = list(P_all)
    stocks = {sym(c) for c in coins if cls(c) == "action"}
    cryptos = [c for c in coins if ":" not in c]
    earn_by = earnings(stocks, cache)
    close_by = closes(stocks, cache)
    fund_by = funding(cryptos, cache)
    grave = {d.get("coin") for d in (F.get("danger") or []) if isinstance(d, dict) and d.get("active") and d.get("lvl") == "grave" and not d.get("denied") and d.get("kind", "grave") == "grave"}
    cal = [e for e in ((F.get("proj") or {}).get("cal") or []) if isinstance(e, list) and len(e) == 2]
    rows = []
    for c in coins:
        P = P_all[c] or {}
        ev = {"grave": c in grave or any(str(r).startswith("ALERTE GRAVE") for r in (P.get("risk") or []))}
        e = earn_by.get(sym(c)) if cls(c) == "action" else None
        if e and e["t"] >= NOW - 6 * 3600e3:
            h = (e["t"] - NOW) / 3600e3
            ev["earn_h"] = round(h, 1)
            ev["earn_t"] = e["t"]
            day = paris(e["t"])
            ev["earn_txt"] = ("aujourd’hui" if day.date() == paris().date() else "demain" if (day.date() - paris().date()).days == 1 else day.strftime("le %d/%m")) + " " + e["when"]
        macro = [k for t, k in cal if NOW <= t <= NOW + 24 * 3600e3 and k != "SPEECH"]
        if macro:
            ev["macro"] = macro
        r = judge(c, P, L, ev)
        r["ev"] = ev
        cl = close_by.get(sym(c)) if cls(c) == "action" else None
        if cl and P.get("px"):
            r["gap"] = round((P["px"] / cl["c"] - 1) * 100, 2)
            r["close"] = cl["c"]
            r["close_d"] = cl["d"]
        if c in fund_by:
            hl_f = ((P.get("x") or {}).get("fund"))
            r["fund"] = {"hl": hl_f, **fund_by[c]}
            others = [v for k, v in fund_by[c].items() if v is not None]
            if hl_f is not None and others:
                r["fund_gap"] = round(hl_f - sum(others) / len(others), 1)
        rows.append(r)
    rank = {"entrer": 0, "attendre": 1, "eviter": 2}
    rows.sort(key=lambda r: (rank[r["state"]], -r["q"], -(r.get("conf") or 0)))
    # passages vers « Entrer » (notification sans prix)
    prev = S.get("st") or {}
    push = [p for p in (S.get("push") or []) if NOW - p.get("t", 0) < 6 * 3600e3]
    for r in rows:
        if r["state"] == "entrer" and prev.get(r["c"]) in ("attendre", "eviter"):
            push.append({"k": f"radar:{r['c']}:{NOW // 900000}", "t": NOW, "title": f"{sym(r['c'])} : le déclencheur est atteint",
                         "body": "Verdict Entrer. Ouvre le dashboard pour la checklist avant toute position."})
    S["st"] = {r["c"]: r["state"] for r in rows}
    S["push"] = push[-20:]
    # briefing du matin : figé au premier passage après 8 h (Paris), du lundi au vendredi
    br = S.get("brief")
    pr = paris()
    if pr.weekday() < 5 and pr.hour >= 8 and (not br or br.get("day") != pr.strftime("%Y-%m-%d")):
        br = brief(rows, cal, earn_by)
        S["brief"] = br
    live = brief(rows, cal, earn_by)  # version du moment, pour la journée
    F["radar"] = {"at": NOW, "lab_at": (L or {}).get("at"), "rows": rows, "brief": br, "now": live, "push": S["push"], "errors": ERR}
    jsave(FEED, F)
    jsave(STATE, S)
    n = {k: sum(1 for r in rows if r["state"] == k) for k in rank}
    print("radar :", len(rows), "actifs", n, "| résultats", len(earn_by), "| clôtures", len(close_by), "| funding", len(fund_by), "| erreurs", ERR)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("radar : erreur générale", type(e).__name__, e)
