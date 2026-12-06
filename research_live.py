"""Test en direct GRATUIT, hors production (branche research-data uniquement) : suivi fictif des règles finalistes de la mission de nuit.
Aucun ordre, aucun montant : seulement des pourcentages. Lancé chaque soir de semaine après la clôture américaine par research_live.yml.
Règles (calculées sur l'action, exécutées sur le perp HIP-3 juste après la clôture) :
  F3  chute sur 5 séances > 4 ATR(14) et clôture > MM200 -> long, sortie à la clôture 5 séances plus tard
  F4  RSI(2) < 5 et clôture > MM200 -> long, sortie à la 1re clôture > MM5 (au plus 10 séances)
  P4  résultats annoncés dans 11 séances -> long, sortie à la clôture de la veille de l'annonce (piste, pas finaliste HIP-3)
  Portage : funding encaissé par un short HYPE / BTC / ETH sur 24 h (suivi du portage couvert)"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, math, datetime as dt, urllib.request

os.makedirs("research", exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
ST = "research/live_suivi.json"
COST = 2 * (0.00045 + 0.0002)
MAP = {"SP500": "^GSPC", "XYZ100": "^NDX", "GOLD": "GC=F", "SILVER": "SI=F", "CL": "CL=F", "BRENTOIL": "BZ=F", "NATGAS": "NG=F", "COPPER": "HG=F",
       "SKHX": "000660.KS", "SKHY": "000660.KS", "SMSN": "005930.KS", "KIOXIA": "285A.T", "HYUNDAI": "005380.KS", "KR200": "^KS200", "JP225": "^N225",
       "PLATINUM": "PL=F", "PALLADIUM": "PA=F", "URANIUM": "URA"}


def get(url, data=None, headers=None, timeout=40, tries=4):
    h = dict(UA)
    h.update(headers or {})
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout) as r:
                return r.read()
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(3 * (k + 1))


def hl(body):
    return json.loads(get("https://api.hyperliquid.xyz/info", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}))


def sma(c, n):
    return sum(c[-n:]) / n if len(c) >= n else float("nan")


def rsi2(c):
    au = ad = 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        au = (au + max(d, 0)) / 2
        ad = (ad + max(-d, 0)) / 2
    return 100 - 100 / (1 + au / max(ad, 1e-12))


def atr14(h, l, c):
    tr = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(len(c) - 14, len(c))]
    return sum(tr) / 14


def funding_sum(coin, t0, t1):
    try:
        rows = hl({"type": "fundingHistory", "coin": coin, "startTime": int(t0), "endTime": int(t1)})
        return sum(float(r["fundingRate"]) for r in rows)
    except Exception:
        return None


st = {"ouvertes": [], "fermees": [], "portage": [], "journal": []}
if os.path.exists(ST):
    try:
        st = json.load(open(ST))
    except Exception:
        pass
now = time.time() * 1000
today = dt.datetime.now(dt.timezone.utc).date()
meta, ctx = hl({"type": "metaAndAssetCtxs", "dex": "xyz"})
mark = {a["name"]: float(c.get("markPx") or 0) for a, c in zip(meta["universe"], ctx)}
under = {}
for name in mark:
    u = MAP.get(name.split(":")[-1], name.split(":")[-1])
    under.setdefault(u, name)
import yfinance as yf
df = yf.download(sorted(under), period="400d", interval="1d", auto_adjust=True, group_by="ticker", threads=True, progress=False)
B = {}
for u in under:
    try:
        d = df[u].dropna(subset=["Close"])
        if len(d) >= 210:
            B[u] = {"t": [x.date() for x in d.index], "h": d["High"].tolist(), "l": d["Low"].tolist(), "c": d["Close"].tolist()}
    except Exception:
        pass
fresh = {u for u, b in B.items() if b["t"][-1] == today}
log = ["%s : %d sous-jacents lus, %d avec une séance aujourd'hui" % (today, len(B), len(fresh))]

# 1) avancer et fermer les positions ouvertes
keep = []
for p in st["ouvertes"]:
    u = p["sous_jacent"]
    if u in fresh:
        p["seances"] += 1
        c = B[u]["c"]
        out = (p["regle"] == "F3" and p["seances"] >= 5) or (p["regle"] == "P4" and p["seances"] >= 10) or \
              (p["regle"] == "F4" and (c[-1] > sma(c, 5) or p["seances"] >= 10))
        if out:
            px = mark.get(p["perp"], 0)
            f = funding_sum(p["perp"], p["t_ms"], now)
            p.update(sortie=str(today), action_pct=round((c[-1] / p["action_entree"] - 1) * 100, 3),
                     perp_pct=round((px / p["perp_entree"] - 1) * 100, 3) if px and p["perp_entree"] else None,
                     funding_pct=round(f * 100, 4) if f is not None else None)
            if p["perp_pct"] is not None:
                p["net_pct"] = round(p["perp_pct"] - COST * 100 - (p["funding_pct"] or 0), 3)
            st["fermees"].append(p)
            log.append("fermée %s %s : perp net %s %%" % (p["regle"], p["perp"], p.get("net_pct")))
            continue
    keep.append(p)
st["ouvertes"] = keep
held = {(p["regle"], p["sous_jacent"]) for p in keep}

# 2) nouveaux signaux
def open_pos(rule, u):
    if (rule, u) in held or not mark.get(under[u]):
        return
    st["ouvertes"].append({"regle": rule, "sous_jacent": u, "perp": under[u], "entree": str(today), "t_ms": now, "seances": 0,
                           "action_entree": B[u]["c"][-1], "perp_entree": mark[under[u]]})
    held.add((rule, u))
    log.append("ouverte %s %s" % (rule, under[u]))


for u in sorted(fresh):
    b = B[u]
    c = b["c"]
    m200 = sma(c, 200)
    if not c[-1] > m200:
        continue
    if c[-1] - c[-6] < -4 * atr14(b["h"], b["l"], c):
        open_pos("F3", u)
    if rsi2(c[-60:]) < 5:
        open_pos("F4", u)

# P4 : annonce dans 11 séances (jours ouvrés, jours fériés ignorés)
d, n = today, 0
while n < 11:
    d += dt.timedelta(days=1)
    if d.weekday() < 5:
        n += 1
try:
    j = json.loads(get("https://api.nasdaq.com/api/calendar/earnings?date=%s" % d, timeout=60))
    rows = ((j.get("data") or {}).get("rows")) or []
    for r in rows:
        u = r.get("symbol")
        if u in fresh:
            open_pos("P4", u)
    log.append("calendrier des résultats du %s : %d sociétés, %d tradables en HIP-3" % (d, len(rows), sum(1 for r in rows if r.get("symbol") in under)))
except Exception as e:
    log.append("calendrier des résultats indisponible : %s" % e)

# 3) portage : funding des dernières 24 h encaissé par un short
for coin in ("HYPE", "BTC", "ETH"):
    f = funding_sum(coin, now - 86400000, now)
    if f is not None:
        st["portage"] = [r for r in st["portage"] if not (r[0] == str(today) and r[1] == coin)] + [[str(today), coin, round(f * 100, 4)]]

# 4) bilan
cl = [p for p in st["fermees"] if p.get("net_pct") is not None]
for rule in ("F3", "F4", "P4"):
    v = [p["net_pct"] for p in cl if p["regle"] == rule]
    if v:
        log.append("bilan %s : %d trades fermés, net moyen %+.3f %%, gagnants %d %%" % (rule, len(v), sum(v) / len(v), round(100 * sum(1 for x in v if x > 0) / len(v))))
for coin in ("HYPE", "BTC", "ETH"):
    v = [r[2] for r in st["portage"] if r[1] == coin]
    if v:
        log.append("portage %s : %d jours, funding encaissé cumulé %+.3f %% (coûts d'entrée/sortie 0,29 %% non déduits)" % (coin, len(v), sum(v)))
st["journal"] = [l for l in (st.get("journal") or [])[-400:] if not l.startswith(str(today))] + log
# 5) résumé pour la carte F4 du dashboard (lecture seule, pourcentages seulement)
try:
    cand = []
    for u, b in B.items():
        c = b["c"]
        m200 = sma(c, 200)
        if not (c[-1] > m200) or not mark.get(under[u]):
            continue
        r = rsi2(c[-60:])
        cand.append({"u": u, "perp": under[u], "rsi2": round(r, 1), "sig": r < 5, "seance": str(b["t"][-1]),
                     "m200_pct": round((c[-1] / m200 - 1) * 100, 1), "m5": round(sma(c, 5), 4), "c": round(c[-1], 4)})
    cand.sort(key=lambda x: x["rsi2"])
    op = []
    for p in st["ouvertes"]:
        if p["regle"] != "F4":
            continue
        px = mark.get(p["perp"], 0)
        op.append({"perp": p["perp"], "u": p["sous_jacent"], "entree": p["entree"], "seances": p["seances"],
                   "perp_pct": round((px / p["perp_entree"] - 1) * 100, 2) if px and p["perp_entree"] else None,
                   "sortie_si_au_dessus": round(sma(B[p["sous_jacent"]]["c"], 5), 4) if p["sous_jacent"] in B else None})
    fe = [p for p in st["fermees"] if p["regle"] == "F4" and p.get("net_pct") is not None]
    json.dump({"at": int(now), "jour": str(today), "regle": "RSI(2) < 5 et clôture > MM200 -> achat ; vente à la 1re clôture > MM5 (au plus 10 séances)",
               "preuve": {"net_pct": 0.57, "periode": "test final mission de nuit (jamais vu avant)"},
               "ouvertes": op, "fermees": [{k: p.get(k) for k in ("perp", "entree", "sortie", "net_pct")} for p in fe[-20:]],
               "bilan": {"n": len(fe), "net": round(sum(p["net_pct"] for p in fe) / len(fe), 3) if fe else None,
                         "gagn": round(sum(1 for p in fe if p["net_pct"] > 0) / len(fe), 3) if fe else None},
               "proches": cand[:15], "n_au_dessus": len(cand)}, open("research/f4_dash.json", "w"), ensure_ascii=False)
except Exception as e:
    log.append("résumé F4 indisponible : %s" % e)
json.dump(st, open(ST, "w"), ensure_ascii=False, indent=0)
open("research/live_journal.txt", "w").write("\n".join(st["journal"][-200:]) + "\n")
print("\n".join(log))
