"""Suivi EN DIRECT des « dos ronds » confirmés (demande de Luc, 3 déc.) — aucune projection, aucun ordre.
À chaque passage du collecteur : bougies 5 min publiques Hyperliquid des marchés suivis ; détection identique au tableau de bord
(grandDos dans v2.js) ; chaque dos rond qui passe à « confirmé » est noté une fois (marché, heure, prix, creux du rebond).
Ensuite on regarde ce que le prix a réellement fait : a-t-il touché le creux (creux + 0,3 ATR 5 min) dans l'heure, dans les 4 h,
avant la clôture US (22 h Paris) pour les actions, dans les 24 h ; plus bas atteint ; a-t-il au contraire refait un plus haut au-dessus de l'arc ?
Écrit data/dosrond.json (public : uniquement des prix de marché)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import json, os, time, urllib.request, datetime as dtm
from zoneinfo import ZoneInfo

URL = "https://api.hyperliquid.xyz/info"
IV = 300000
H = 3600000
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "dosrond.json")
PARIS = ZoneInfo("Europe/Paris")


def post(b):
    r = urllib.request.Request(URL, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=20))


def coins():
    out = []
    m = post({"type": "metaAndAssetCtxs"})
    out += sorted([(u["name"], float(c.get("dayNtlVlm") or 0)) for u, c in zip(m[0]["universe"], m[1]) if not u.get("isDelisted")], key=lambda x: -x[1])[:30]
    try:
        x = post({"type": "metaAndAssetCtxs", "dex": "xyz"})
        out += sorted([(u["name"], float(c.get("dayNtlVlm") or 0)) for u, c in zip(x[0]["universe"], x[1]) if not u.get("isDelisted")], key=lambda x: -x[1])[:60]
    except Exception as e:
        print("xyz", e)
    return [c for c, _ in out]


def grand_dos(b):
    """b : bougies CLOSES [t,o,h,l,c] ; même calcul que grandDos (v2.js) appliqué à la dernière bougie."""
    m = len(b)
    if m < 129:
        return None
    a = None
    for i in range(m):
        tr = b[i][2] - b[i][3] if i == 0 else max(b[i][2] - b[i][3], abs(b[i][2] - b[i - 1][4]), abs(b[i][3] - b[i - 1][4]))
        a = tr if a is None else (a * 13 + tr) / 14
    j = m - 1
    p = j - 120
    for i in range(j - 120, j + 1):
        if b[i][3] < b[p][3]:
            p = i
    if j - p < 20:
        return None
    S = b[p][3]
    im = p
    for i in range(p, j + 1):
        if b[i][2] > b[im][2]:
            im = i
    reb = b[im][2] - S
    if reb < 3 * a or b[j][4] <= S + 1.5 * a:
        return None
    pre = max([b[i][2] for i in range(max(0, p - 40), p)] or [float("-inf")])
    if pre < S + 4 * a:
        return None
    big = big3 = 0
    for i in range(p + 1, j + 1):
        big = max(big, abs(b[i][4] - b[i][1]))
        if i >= p + 3:
            big3 = max(big3, abs(b[i][4] - b[i - 3][4]))
    if big > .2 * reb or big3 > .35 * reb:
        return None
    ys = [x[4] for x in b[p:j + 1]]
    L = len(ys)
    S_ = [0.0] * 5; T = [0.0] * 3
    for x, y in enumerate(ys):
        S_[0] += 1; S_[1] += x; S_[2] += x * x; S_[3] += x ** 3; S_[4] += x ** 4; T[0] += y; T[1] += x * y; T[2] += x * x * y
    M = [[S_[4], S_[3], S_[2], T[2]], [S_[3], S_[2], S_[1], T[1]], [S_[2], S_[1], S_[0], T[0]]]
    for c in range(3):
        q = c
        for r in range(c + 1, 3):
            if abs(M[r][c]) > abs(M[q][c]):
                q = r
        M[c], M[q] = M[q], M[c]
        for r in range(3):
            if r != c:
                f = M[r][c] / M[c][c]
                for k in range(c, 4):
                    M[r][k] -= f * M[c][k]
    k2, k1, k0 = M[0][3] / M[0][0], M[1][3] / M[1][1], M[2][3] / M[2][2]
    if not k2 < 0:
        return None
    my = sum(ys) / L
    ss = sum((v - my) ** 2 for v in ys); se = sum((v - (k2 * x * x + k1 * x + k0)) ** 2 for x, v in enumerate(ys))
    r2 = 1 - se / ss if ss else 0
    if r2 < .75 or not k1 > 0 or (2 * k2 * (L - 1) + k1) / k1 > .5:
        return None
    xv = -k1 / (2 * k2)
    if xv < .4 * (L - 1) or xv > 1.4 * (L - 1):
        return None
    top = k2 * xv * xv + k1 * xv + k0
    if b[j][4] > max(b[i][2] for i in range(p, j)):
        return None
    stage = "confirme" if xv <= L - 1 and b[j][4] <= top - .5 * a else "formation"
    return {"S": S, "top": top, "a": a, "stage": stage, "t_creux": b[p][0], "px": b[j][4], "t": b[j][0] + IV}


def close_us(t):
    d = dtm.datetime.fromtimestamp(t / 1000, PARIS)
    e = d.replace(hour=22, minute=0, second=0, microsecond=0)
    if d >= e:
        e += dtm.timedelta(days=1)
    while e.weekday() >= 5:
        e += dtm.timedelta(days=1)
    return int(e.timestamp() * 1000)


def main():
    try:
        D = json.load(open(PATH))
    except Exception:
        D = {"events": [], "seen": {}}
    now = int(time.time() * 1000)
    ev = D["events"]
    for c in coins():
        try:
            d = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "5m", "startTime": now - 300 * IV, "endTime": now}})
        except Exception as e:
            print(c, e); continue
        b = [[int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])] for k in d][:-1]
        if len(b) < 140:
            continue
        last = D["seen"].get(c, 0)
        start = 129 if not last else max(129, len(b) - 12)
        for e_ in range(start, len(b) + 1):
            if b[e_ - 1][0] <= last:
                continue
            r = grand_dos(b[:e_])
            if not r or r["stage"] != "confirme":
                continue
            if any(x["c"] == c and (x["t_creux"] == r["t_creux"] or r["t"] - x["t"] < 2 * H) for x in ev):
                continue
            ev.append({"c": c, "t": r["t"], "px": r["px"], "S": round(r["S"], 8), "top": round(r["top"], 8), "a": round(r["a"], 8),
                       "t_creux": r["t_creux"], "action": c.startswith("xyz:"), "res": {}})
            print("nouveau dos rond confirmé", c, r["px"])
        D["seen"][c] = b[-1][0]
        # suivi des dos ronds ouverts sur ce marché
        for x in ev:
            if x["c"] != c or x.get("fini"):
                continue
            fut = [k for k in b if k[0] >= x["t"]]
            if not fut:
                continue
            lim = x["S"] + .3 * x["a"]
            touch = next((k[0] for k in fut if k[3] <= lim), None)
            x["bas_min"] = min(min(k[3] for k in fut), x.get("bas_min", 1e18))
            x["haut_max"] = max(max(k[2] for k in fut), x.get("haut_max", -1e18))
            if touch and not x.get("t_touche"):
                x["t_touche"] = touch
            fins = {"1h": x["t"] + H, "4h": x["t"] + 4 * H, "24h": x["t"] + 24 * H}
            if x["action"]:
                fins["cloture"] = close_us(x["t"])
            x["fins"] = fins
            for k_, tend in fins.items():
                if k_ in x["res"]:
                    continue
                if x.get("t_touche") and x["t_touche"] < tend:
                    x["res"][k_] = "oui"
                elif b[-1][0] + IV >= tend:
                    x["res"][k_] = "non"
            if fut[-1][2] > x["top"] + x["a"] and not x.get("t_nouveau_haut"):
                x["t_nouveau_haut"] = next(k[0] for k in fut if k[2] > x["top"] + x["a"])
            if len(x["res"]) == len(fins):
                x["fini"] = True
        time.sleep(.08)
    D["events"] = sorted(ev, key=lambda x: -x["t"])[:400]
    D["at"] = now
    tot = {}
    for k_ in ("1h", "4h", "cloture", "24h"):
        r = [x["res"][k_] for x in D["events"] if k_ in x["res"] and (x.get("fins") or {}).get(k_, 1e18) <= now]  # horizon terminé seulement
        tot[k_] = {"n": len(r), "oui": sum(1 for v in r if v == "oui")}
    D["bilan"] = tot
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    json.dump(D, open(PATH, "w"), separators=(",", ":"))
    print("dos ronds suivis :", len(D["events"]), tot)


if __name__ == "__main__":
    main()
