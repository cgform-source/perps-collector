"""Signaux « Le point sur » : pour chaque actif, deux seuils (hausse / baisse) calculés à partir des supports, résistances et
de la volatilité 4 h de la projection, avec les mêmes règles que la page. Si une bougie 1 h clôture au-delà d'un seuil, un
évènement de notification est préparé (texte sans aucun prix : anti-spoil). Seuls les actifs suivis sont vérifiés :
ceux de la Grille (grid_prefs) et ceux que l'appareil déclare détenir (prefs.held).
Sortie : feed["signals"] = {"at", "by": {coin: {...}}, "push": [...]}. Gratuit, aucune clé."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, urllib.request

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FEED = os.path.join(D, "feed.json")
STATE = os.path.join(D, "signals_state.json")  # seuils du passage précédent (feed.json est réécrit à chaque passage)
NOW = int(time.time() * 1000)
H = 3600 * 1000
SBU = "https://lqefewiwrecdjommktgm.supabase.co/rest/v1/"
SBK = "sb_publishable_IMMxd7lqThb0elf0Z2JwNQ_3Da4tdWq"
UA = {"User-Agent": "perps-collector", "Content-Type": "application/json"}


def sb(path):
    req = urllib.request.Request(SBU + path, headers={"apikey": SBK, "Authorization": "Bearer " + SBK, "User-Agent": "perps-collector"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b"[]")


def candles(coin, n=4):
    body = json.dumps({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1h", "startTime": int(NOW - n * H), "endTime": int(NOW)}}).encode()
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=body, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def levels(P, px, a4):
    """Même règle que levelsOf() dans la page : bandes de la projection, complétées par les niveaux touchés plusieurs fois."""
    lv = (P.get("x") or {}).get("lv") or {}
    band = lambda b: {"lo": min(b), "hi": max(b), "p": (b[0] + b[1]) / 2}
    S = [band(b) for b in (P.get("sup") or []) if (b[0] + b[1]) / 2 < px]
    R = [band(b) for b in (P.get("res") or []) if (b[0] + b[1]) / 2 > px]
    for x in lv.get("sup") or []:
        if x[0] < px and not any(abs(b["p"] / x[0] - 1) < .006 for b in S):
            S.append({"lo": x[0] - a4 * .1, "hi": x[0] + a4 * .1, "p": x[0]})
    for x in lv.get("res") or []:
        if x[0] > px and not any(abs(b["p"] / x[0] - 1) < .006 for b in R):
            R.append({"lo": x[0] - a4 * .1, "hi": x[0] + a4 * .1, "p": x[0]})
    S.sort(key=lambda b: -b["p"])
    R.sort(key=lambda b: b["p"])
    return S, R


def signals(P, px):
    """Deux signaux : hausse (long) et baisse (short), autour du niveau le plus proche. Même calcul que sigOf() dans la page."""
    a4 = float(P.get("atr4h") or px * .01)
    S, R = levels(P, px, a4)
    S1, S2 = (S + [None, None])[:2]
    R1, R2 = (R + [None, None])[:2]
    b = .25 * a4
    dS = (px - S1["hi"]) / a4 if S1 else 99
    dR = (R1["lo"] - px) / a4 if R1 else 99
    if dS <= dR:  # plus près du support : rebond ou cassure
        ut = max(S1["hi"] + b, px + .1 * a4) if S1 else px + .6 * a4
        dt = (S1["lo"] - b) if S1 else px - .6 * a4
        up = {"k": "rebond", "trig": ut, "stop": dt, "t1": R1["lo"] if R1 else ut + 1.5 * a4, "t2": (R2["lo"] if R2 else (R1["hi"] + a4 if R1 else None))}
        dn = {"k": "cassure", "trig": dt, "stop": ut, "t1": S2["hi"] if S2 else dt - 2 * a4, "t2": None}
        near = "sup"
    else:  # plus près de la résistance : cassure à la hausse ou rejet
        ut = R1["hi"] + b
        dt = min(R1["lo"] - b, px - .1 * a4)
        up = {"k": "cassure_haut", "trig": ut, "stop": dt, "t1": R2["lo"] if R2 else ut + 2 * a4, "t2": None}
        dn = {"k": "rejet", "trig": dt, "stop": ut, "t1": S1["hi"] if S1 else dt - 1.5 * a4, "t2": (S2["hi"] if S2 else None)}
        near = "res"
    for s in (up, dn):
        if s["t1"] is not None and ((s is up and s["t1"] <= s["trig"]) or (s is dn and s["t1"] >= s["trig"])):
            s["t1"] = s["trig"] + (1.5 if s is up else -1.5) * a4
        if s["t2"] is not None and ((s is up and s["t2"] <= s["t1"]) or (s is dn and s["t2"] >= s["t1"])):
            s["t2"] = None
        for k in ("trig", "stop", "t1", "t2"):
            if s[k] is not None:
                s[k] = round(s[k], 6)
    return {"near": near, "up": up, "dn": dn, "px": px, "a4": a4, "at": P.get("at") or NOW,
            "S1": S1 and round(S1["p"], 6), "R1": R1 and round(R1["p"], 6)}


NAME = {"rebond": "rebond", "cassure": "cassure du support", "cassure_haut": "cassure de la résistance", "rejet": "rejet sous la résistance"}


def main():
    F = json.load(open(FEED))
    by = ((F.get("proj") or {}).get("by")) or {}
    try:
        old = json.load(open(STATE))
    except Exception:
        old = {}
    watch = set()
    try:
        g = sb("grid_prefs?id=eq.analyserxxx&select=coins")
        watch |= {c for c in ((g[0].get("coins") if g else None) or []) if isinstance(c, str)}
    except Exception as e:
        print("signals : grille illisible", type(e).__name__)
    try:
        for s in sb("push_subs?select=prefs") or []:
            for h in ((s.get("prefs") or {}).get("held") or []):
                h = str(h).upper()
                watch |= {c for c in by if c.split(":")[-1].upper() == h}
    except Exception:
        pass
    out, push = {}, []
    for c, P in by.items():
        try:
            px = float(P.get("px") or 0)
            if px > 0 and (P.get("sup") or P.get("res")):
                out[c] = signals(P, px)
        except Exception:
            continue
    checked = 0
    for c in sorted(watch):
        s = out.get(c)
        if not s or checked >= 25:
            continue
        checked += 1
        try:
            K = [k for k in candles(c) if int(k["T"]) < NOW]  # bougies 1 h fermées seulement
            time.sleep(.2)
        except Exception:
            continue
        if len(K) < 2:
            continue
        last, prev = float(K[-1]["c"]), float(K[-2]["c"])
        o = ((old.get("by") or {}).get(c)) or s  # seuils du passage précédent : ceux que la page affichait
        sym = c.split(":")[-1]
        for side, cond in (("up", last > o["up"]["trig"] >= prev), ("dn", last < o["dn"]["trig"] <= prev)):
            if not cond:
                continue
            k = o[side]["k"]
            push.append({"k": f"sig:{c}:{k}:{K[-1]['t']}", "t": NOW, "asset": sym.upper(),
                         "title": f"{sym} : signal {NAME.get(k, k)}",
                         "body": ("Une bougie 1 h vient de clôturer au-delà du seuil. " +
                                  ("Le scénario haussier se confirme" if side == "up" else "Le scénario baissier se confirme") +
                                  " : ouvre le dashboard pour l’objectif et le stop.")})
    json.dump({"at": NOW, "by": {c: out[c] for c in watch if c in out}}, open(STATE, "w"), separators=(",", ":"))
    F = json.load(open(FEED))
    F["signals"] = {"at": NOW, "by": out, "push": push, "watch": sorted(watch)}
    json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
    print("signals :", len(out), "actifs,", checked, "vérifiés,", len(push), "signaux déclenchés")


if __name__ == "__main__":
    main()
