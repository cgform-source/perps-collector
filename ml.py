"""Modèles gratuits, une fois par heure (mode mesure : aucune règle n'est changée sans validation).

1. Ton des posts lu par FinTwitBERT (modèle entraîné sur des tweets financiers) : feed["tone"].
   Sert à la « méthode 2 » de la page (l'avis des réseaux lu par FinTwitBERT au lieu des seules étiquettes StockTwits).
2. Changements de rythme (bibliothèque ruptures) sur les bougies 1 h : feed["regime"].
3. Second avis Chronos (modèle de prévision d'Amazon, version tiny) : pour chaque actif et chaque horizon, il simule
   des trajectoires et on applique exactement la même règle que les verdicts (breakout, rejet, rebond, breakdown, stagne).
   - feed["chronos"] : son avis actuel, par actif et par horizon ;
   - il donne aussi son avis sur les projections figées récentes (journal du collecteur et projections figées à la main),
     calculé uniquement avec les bougies d'AVANT le moment figé (aucun regard vers le futur).

Entre deux heures, le script ne fait que remettre ses derniers résultats dans feed.json (collect.py le réécrit).
Gratuit : tout tourne sur GitHub Actions, modèles publics téléchargés depuis Hugging Face et gardés en cache.
"""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, math, os, sys, time, urllib.request
from datetime import datetime, timezone

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FEED, KEEP, LOG, DST = (os.path.join(D, f) for f in ("feed.json", "ml_keep.json", "scen_log.json", "danger_state.json"))
NOW = int(time.time() * 1000)
T0 = time.time()
H = 3600e3
SBU = "https://lqefewiwrecdjommktgm.supabase.co/rest/v1/"
SBK = "sb_publishable_IMMxd7lqThb0elf0Z2JwNQ_3Da4tdWq"
UA = {"User-Agent": "perps-collector", "Content-Type": "application/json"}
K5 = ("rej", "bo", "bnc", "bd", "rng")
HZ = {"1h": ("5m", 300e3), "eod": ("1h", 3600e3), "3j": ("1h", 3600e3)}
NS = 40  # trajectoires simulées par cas


def budget(s):
    return time.time() - T0 < s


def log(*a):
    print("[ml]", *a, flush=True)


def sb(method, path, body=None):
    req = urllib.request.Request(SBU + path, data=None if body is None else json.dumps(body).encode(), method=method,
                                 headers={"apikey": SBK, "Authorization": "Bearer " + SBK, "User-Agent": "perps-collector",
                                          "Content-Type": "application/json", "Prefer": "return=minimal"})
    with urllib.request.urlopen(req, timeout=15) as r:
        b = r.read()
        return json.loads(b) if b else None


CC = {}


def candles(coin, iv, a, b):
    k = (coin, iv, int(a // 6e5), int(b // 6e5))
    if k in CC:
        return CC[k]
    body = json.dumps({"type": "candleSnapshot", "req": {"coin": coin, "interval": iv, "startTime": int(a), "endTime": int(b)}}).encode()
    with urllib.request.urlopen(urllib.request.Request("https://api.hyperliquid.xyz/info", data=body, headers=UA), timeout=20) as r:
        cs = [(int(x["t"]), float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"])) for x in json.loads(r.read())]
    time.sleep(0.12)
    CC[k] = cs
    return cs


SER = {}


def series(coin, iv, ivms):
    """Une seule requête par actif et par intervalle ; chaque cas est ensuite coupé à son propre moment."""
    k = (coin, iv)
    if k not in SER:
        SER[k] = candles(coin, iv, NOW - 420 * ivms - 6 * H, NOW)
    return SER[k]


# ------------------------------------------------------------------ 1. FinTwitBERT
def ts(s):
    try:
        return int(datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:
        return 0


def tone(F, K):
    from transformers import pipeline
    pipe = pipeline("text-classification", model="StephanAkkerman/FinTwitBERT-sentiment", device=-1)
    items = []
    for t in F.get("influ") or []:
        if NOW - ts(t.get("t")) <= 24 * H:
            for k in t.get("tickers") or []:
                items.append((str(k).upper(), t.get("o_fr") or t.get("fr")))
    for k, L in (F.get("stocktwits") or {}).items():
        for t in L or []:
            if NOW - ts(t.get("t")) <= 24 * H:
                items.append((str(k).upper(), t.get("o_fr") or t.get("fr")))
    items = [(k, str(x)[:600]) for k, x in items if x and len(str(x)) > 8][:1500]
    agg = {}
    for i in range(0, len(items), 32):
        if not budget(300):
            break
        part = items[i:i + 32]
        res = pipe([x for _, x in part], truncation=True, max_length=128, batch_size=32)
        for (k, _), r in zip(part, res):
            a = agg.setdefault(k, {"pos": 0, "neg": 0, "neu": 0, "n": 0})
            lab = str(r.get("label", "")).upper()
            a["n"] += 1
            if "BULL" in lab or lab in ("POSITIVE", "LABEL_2"):
                a["pos"] += 1
            elif "BEAR" in lab or lab in ("NEGATIVE", "LABEL_0"):
                a["neg"] += 1
            else:
                a["neu"] += 1
    by = {}
    for k, a in agg.items():
        tot = a["pos"] + a["neg"]
        if a["n"] >= 3 and tot:
            by[k] = {"s": round(a["pos"] / tot * 100), **a}
    K["tone"] = {"at": NOW, "model": "FinTwitBERT", "by": by,
                 "note": "Ton des posts lu par FinTwitBERT (modèle spécialisé tweets financiers). Sert à la méthode 2, comparée à la méthode 1 dans l'onglet Probabilités."}
    log("ton :", len(by), "actifs,", len(items), "posts")


# ------------------------------------------------------------------ 2. changements de rythme
def regime(F, K, coins):
    import numpy as np
    import ruptures as rpt
    by, ev = {}, K.setdefault("reg_log", [])
    for c in coins:
        if not budget(330):
            break
        try:
            cs = candles(c, "1h", NOW - 12 * 24 * H, NOW)
            if len(cs) < 60:
                continue
            cl = np.array([x[4] for x in cs])
            r = np.abs(np.diff(np.log(cl)))
            if not np.isfinite(r).all() or r.std() == 0:
                continue
            sig = (r / r.mean()).reshape(-1, 1)
            bk = rpt.Pelt(model="l2", min_size=8).fit(sig).predict(pen=3 * math.log(len(sig)))
            bk = [b for b in bk if b < len(sig)]
            if not bk:
                continue
            b = bk[-1]
            prev = bk[-2] if len(bk) > 1 else 0
            if len(sig) - b > 48:  # plus de 48 h : ce n'est plus « récent »
                continue
            before, after = r[prev:b].mean(), r[b:].mean()
            if before <= 0:
                continue
            ratio = after / before
            if 0.6 < ratio < 1.6:
                continue
            t = cs[b + 1][0] if b + 1 < len(cs) else cs[-1][0]
            e = {"t": t, "kind": "agité" if ratio > 1 else "calme", "ratio": round(ratio, 2)}
            by[c] = e
            if not any(x["c"] == c and abs(x["t"] - t) < 3 * H for x in ev):
                ev.append({"c": c, **e})
        except Exception as ex:
            log("rythme", c, str(ex)[:80])
    K["reg_log"] = [x for x in ev if NOW - x["t"] < 30 * 24 * H][-600:]
    K["regime"] = {"at": NOW, "by": by, "note": "Changements de rythme détectés sur les bougies 1 h (bibliothèque ruptures)."}
    log("rythme :", len(by), "actifs")


# ------------------------------------------------------------------ 3. Chronos
PIPE = None


def chronos_pipe():
    global PIPE
    if PIPE is None:
        import torch
        from chronos import BaseChronosPipeline
        torch.set_num_threads(max(1, os.cpu_count() or 2))
        PIPE = BaseChronosPipeline.from_pretrained("amazon/chronos-t5-tiny", device_map="cpu", torch_dtype=torch.float32)
    return PIPE


def sample_paths(contexts, L):
    import torch
    pipe = chronos_pipe()
    ctx = [torch.tensor(c, dtype=torch.float32) for c in contexts]
    try:
        out = pipe.predict(ctx, prediction_length=L, num_samples=NS, limit_prediction_length=False)
    except TypeError:
        out = pipe.predict(ctx, prediction_length=L, num_samples=NS)
    return out.numpy()  # [lot, NS, L]


def verdict_path(e, path, half):
    """Même règle que les verdicts : premier niveau touché, puis où le prix finit."""
    for v in path:
        hu, hd = v * (1 + half) >= e["up"], v * (1 - half) <= e["dn"]
        if hu and hd:
            return None
        if hu or hd:
            last = path[-1]
            if hu:
                return "bo" if e.get("rh") is None or last > e["rh"] else "rej"
            return "bd" if e.get("sl") is None or last < e["sl"] else "bnc"
    return "rng"


def probs(e, paths, half):
    cnt = {k: 0 for k in K5}
    n = 0
    for p in paths:
        k = verdict_path(e, p, half)
        if k:
            cnt[k] += 1
            n += 1
    if n < NS // 2:
        return None
    return {k: round(cnt[k] / n, 3) for k in K5}


def run_cases(cases):
    """cases : liste de dict {coin, hz, t, end, up, dn, rh, sl, key}. Contexte coupé à t (bougies terminées avant t)."""
    res = {}
    groups = {}
    for cs in cases:
        iv, ivms = HZ[cs["hz"]]
        L = max(1, min(80, int(math.ceil((cs["end"] - cs["t"]) / ivms))))
        groups.setdefault((iv, L), []).append(cs)
    for (iv, L), G in groups.items():
        if not budget(560):
            break
        ivms = HZ[G[0]["hz"]][1]
        ctxs, ok = [], []
        for cs in G:
            try:
                raw = series(cs["coin"], iv, ivms)
                raw = [x for x in raw if x[0] + ivms <= cs["t"]]  # seulement les bougies terminées avant le moment figé
                if len(raw) < 48:
                    continue
                cl = [x[4] for x in raw][-400:]
                rng = sorted((x[2] - x[3]) / x[4] for x in raw[-100:] if x[4] > 0)
                cs["half"] = rng[len(rng) // 2] / 2 if rng else 0.0
                ctxs.append(cl)
                ok.append(cs)
            except Exception as ex:
                log("bougies", cs["coin"], str(ex)[:60])
        for i in range(0, len(ok), 24):
            if not budget(560):
                break
            part = ok[i:i + 24]
            try:
                S = sample_paths(ctxs[i:i + 24], L)
                for cs, paths in zip(part, S):
                    p = probs(cs, paths, cs["half"])
                    if p:
                        res[cs["key"]] = p
            except Exception as ex:
                log("chronos", iv, L, str(ex)[:120])
    return res


def chronos(F, K, coins):
    import scen  # mêmes niveaux que les verdicts
    by_proj = ((F.get("proj") or {}).get("by")) or {}
    danger = F.get("danger") or []
    cases = []
    # a) avis actuel, par actif et par horizon
    for c in coins:
        P = by_proj.get(c)
        if not P:
            continue
        for hz in ("1h", "eod", "3j"):
            end = NOW + H if hz == "1h" else scen.end_of("fin de journée" if hz == "eod" else "3 jours", NOW)
            try:
                e = scen.build(P, c, danger, NOW, end)
            except Exception:
                e = None
            if e:
                cases.append({"coin": c, "hz": hz, "t": NOW, "end": end, "up": e["up"], "dn": e["dn"], "rh": e["rh"], "sl": e["sl"], "key": "live|%s|%s" % (c, hz)})
    # b) journal du collecteur figé ces 6 dernières heures
    L = json.load(open(LOG)) if os.path.exists(LOG) else {"log": []}
    log_ = L.get("log") or []
    for i, r in enumerate(log_):
        if "pr_c" in r or "%s|%d|%s" % (r["c"], r["t"], r.get("hz")) in (K.get("chr_log") or {}) or NOW - r["t"] > 6 * H or r["end"] <= NOW:
            continue
        hz = {"fin de journée": "eod", "3 jours": "3j"}.get(r.get("hz"))
        if hz:
            cases.append({"coin": r["c"], "hz": hz, "t": r["t"], "end": r["end"], "up": r["up"], "dn": r["dn"], "rh": r.get("rh"), "sl": r.get("sl"), "key": "log|%d" % i})
    # c) projections figées à la main ces 6 dernières heures
    man = []
    try:
        man = sb("GET", "scen_freeze?owner=in.(analyserxxx,collecteur)&at=gt.%d&order=at.desc&limit=900" % (NOW - 6 * H)) or []
    except Exception as ex:
        log("supabase", str(ex)[:80])
    seen = set()
    for r in man:
        if (r.get("alt") or {}).get("chr") or r.get("up") is None:
            continue
        k2 = (r["coin"], r["hz"], r["at"] // 9e5)
        if k2 in seen:
            continue
        seen.add(k2)
        if r["hz"] in HZ and r["end_t"] > r["at"]:
            cases.append({"coin": r["coin"], "hz": r["hz"], "t": r["at"], "end": r["end_t"], "up": r["up"], "dn": r["dn"], "rh": r.get("rh"), "sl": r.get("sl"), "key": "man|%d" % r["id"], "alt": r.get("alt") or {}})
    log("chronos :", len(cases), "cas")
    res = run_cases(cases)
    live = {}
    for k, p in res.items():
        if k.startswith("live|"):
            _, c, hz = k.split("|")
            live.setdefault(c, {})[hz] = p
    K["chronos"] = {"at": NOW, "model": "chronos-t5-tiny", "ns": NS, "by": live,
                    "note": "Second avis du modèle Chronos (Amazon) : trajectoires simulées, même règle que les verdicts. Mesuré dans l'onglet Probabilités."}
    # avis sur le journal du collecteur : gardés dans ml_keep.json (scen_log.json appartient à la collecte)
    cl = K.get("chr_log") or {}
    n_log = 0
    for k, p in res.items():
        if k.startswith("log|"):
            r = log_[int(k.split("|")[1])]
            cl["%s|%d|%s" % (r["c"], r["t"], r.get("hz"))] = p
            n_log += 1
    K["chr_log"] = {k: v for k, v in cl.items() if NOW - int(k.split("|")[1]) < 21 * 86400000}
    n_man = 0
    for cs in cases:
        if cs["key"].startswith("man|") and cs["key"] in res:
            try:
                alt = dict(cs.get("alt") or {})
                alt["chr"] = res[cs["key"]]
                sb("PATCH", "scen_freeze?id=eq.%s" % cs["key"].split("|")[1], {"alt": alt})
                n_man += 1
            except Exception as ex:
                log("patch", str(ex)[:60])
    log("chronos : avis actuel sur", len(live), "actifs,", n_log, "du journal,", n_man, "figées à la main")


# ------------------------------------------------------------------
def restore(F, K):
    for k in ("tone", "chronos", "regime"):
        if K.get(k):
            F[k] = K[k]


def need():
    """Passage complet si le dernier a plus de 55 minutes (les passages GitHub sont parfois en retard)."""
    try:
        K = json.load(open(KEEP))
        return NOW - (K.get("at") or 0) > 55 * 60e3
    except Exception:
        return True


def main():
    if "--need" in sys.argv:
        sys.exit(0 if need() else 1)
    F = json.load(open(FEED))
    K = json.load(open(KEEP)) if os.path.exists(KEEP) else {}
    full = bool(os.environ.get("FORCE_ML")) or "--full" in sys.argv
    if full:
        coins = list((((F.get("proj") or {}).get("by")) or {}).keys())
        for name, fn in (("ton", lambda: tone(F, K)), ("rythme", lambda: regime(F, K, coins)), ("chronos", lambda: chronos(F, K, coins))):
            try:
                fn()
            except Exception as ex:
                log(name, "indisponible :", str(ex)[:160])
        K["at"] = NOW
        json.dump(K, open(KEEP, "w"), ensure_ascii=False, separators=(",", ":"))
    F = json.load(open(FEED))
    restore(F, K)
    json.dump(F, open(FEED, "w"), ensure_ascii=False, separators=(",", ":"))
    log("terminé" + (" (passage complet)" if full else " (résultats remis en place)"), round(time.time() - T0), "s")


if __name__ == "__main__":
    main()
