"""Archive publique et gratuite des bougies 1 min et du funding Hyperliquid (tous les actifs : cryptos + actions « xyz »).
Hyperliquid ne rend que les 5 000 dernières bougies (3,5 jours en 1 min) : cette archive les garde au-delà, pour le labo historique.
Données de marché publiques uniquement : aucun compte, aucune clé, rien de personnel.

Modes (argument) :
  jour   (par défaut) les derniers jours UTC complets (ARCH_DAYS, 2 par défaut) : bougies 1 min + funding
  fund   rattrapage du funding horaire sur ARCH_DAYS jours (230 par défaut)
Parts en parallèle : RSHARD / RNSHARDS (les actifs sont répartis entre les parts). Écrit arch/part_<n>.json.gz ;
l'étape « publier » du workflow les fusionne en fichiers par jour sur la branche « archive » (merge_parts)."""
import gzip, json, os, sys, time, urllib.request, datetime as dt
from decimal import Decimal

API = "https://api.hyperliquid.xyz/info"
MODE = (sys.argv[1] if len(sys.argv) > 1 else "jour").strip() or "jour"
SH, NSH = int(os.environ.get("RSHARD") or 0), max(1, int(os.environ.get("RNSHARDS") or 1))
DAYS = int(os.environ.get("ARCH_DAYS") or (230 if MODE == "fund" else 2))
BUDGET = 1000          # poids par minute (Hyperliquid : 1 200 par adresse IP)
W = []                 # (heure, poids) des demandes de la dernière minute
T0 = time.time()


def hl(body, w=20):
    """Demande à l'API publique, dans le budget de poids, avec pause croissante si Hyperliquid demande de ralentir."""
    back = 15
    for k in range(7):
        while True:
            now = time.time()
            while W and now - W[0][0] > 60:
                W.pop(0)
            if sum(x[1] for x in W) + w <= BUDGET:
                break
            time.sleep(0.5)
        W.append((time.time(), w))
        try:
            req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print("ralentir :", back, "s", flush=True)
                time.sleep(back)
                back = min(back * 2, 120)
                continue
            if k >= 3:
                raise
            time.sleep(5)
        except Exception:
            if k >= 3:
                raise
            time.sleep(5)
    raise RuntimeError("trop d'échecs")


def universe():
    out = []
    for dex in ("", "xyz"):
        m = hl({"type": "meta", "dex": dex} if dex else {"type": "meta"})
        for a in (m or {}).get("universe") or []:
            n = a.get("name")
            if not n or a.get("isDelisted"):
                continue
            out.append(n if (":" in n or not dex) else dex + ":" + n)
    return sorted(set(out))


def dec_places(s):
    s = str(s)
    return len(s.split(".")[1].rstrip("0")) if "." in s else 0


def enc(rows):
    """Bougies 1 min en nombres entiers (exacts) et en écarts : ~4 fois plus léger que le JSON brut.
    p, q : nombre de décimales des prix et des volumes ; t : minutes (première, puis écarts) ;
    c : clôture (première, puis écarts) ; o = ouverture − clôture ; h = haut − max(ouverture, clôture) ; l = min(ouverture, clôture) − bas ; v : volume."""
    rows = sorted({int(r["t"]): r for r in rows}.values(), key=lambda r: int(r["t"]))
    if not rows:
        return None
    dp = max(dec_places(r[k]) for r in rows for k in "ohlc")
    dq = max(dec_places(r["v"]) for r in rows)
    P = lambda s: int(Decimal(str(s)).scaleb(dp).to_integral_value())
    Q = lambda s: int(Decimal(str(s)).scaleb(dq).to_integral_value())
    t, c, o, h, l, v = [], [], [], [], [], []
    pt = pc = None
    for r in rows:
        tm = int(r["t"]) // 60000
        O, H, L, C = P(r["o"]), P(r["h"]), P(r["l"]), P(r["c"])
        t.append(tm if pt is None else tm - pt)
        c.append(C if pc is None else C - pc)
        o.append(O - C)
        h.append(H - max(O, C))
        l.append(min(O, C) - L)
        v.append(Q(r["v"]))
        pt, pc = tm, C
    return {"p": dp, "q": dq, "t": t, "c": c, "o": o, "h": h, "l": l, "v": v}


def dec(e):
    """Inverse de enc (sert aux tests et à la fusion)."""
    out, tm, C = [], None, None
    for i in range(len(e["t"])):
        tm = e["t"][i] if tm is None else tm + e["t"][i]
        C = e["c"][i] if C is None else C + e["c"][i]
        O = C + e["o"][i]
        out.append({"t": tm * 60000, "o": O, "h": max(O, C) + e["h"][i], "l": min(O, C) - e["l"][i], "c": C, "v": e["v"][i]})
    return out


def day_of(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d")


def run():
    coins = universe()[SH::NSH]
    today = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    end = int(today.timestamp() * 1000)                        # minuit UTC : seulement des jours complets
    start = int((today - dt.timedelta(days=DAYS)).timestamp() * 1000)
    out = {"mode": MODE, "start": start, "end": end, "m": {}, "f": {}, "err": {}}
    print(MODE, len(coins), "actifs,", DAYS, "jours", flush=True)
    for i, c in enumerate(coins):
        try:
            if MODE == "jour":
                rows = hl({"type": "candleSnapshot", "req": {"coin": c, "interval": "1m", "startTime": start, "endTime": end - 1}},
                          20 + (DAYS * 1440) // 60)
                byd = {}
                for r in rows or []:
                    if start <= int(r["t"]) < end:
                        byd.setdefault(day_of(int(r["t"])), []).append(r)
                for d, R in byd.items():
                    e = enc(R)
                    if e:
                        out["m"].setdefault(d, {})[c] = e
            t, F = start, []
            for _ in range(60):
                r = hl({"type": "fundingHistory", "coin": c, "startTime": t, "endTime": end - 1}, 20 + 25)
                if not r:
                    break
                F += [[int(x["time"]), float(x["fundingRate"])] for x in r]
                if len(r) < 500:
                    break
                t = int(r[-1]["time"]) + 1
            for tm, fr in F:
                if start <= tm < end:
                    out["f"].setdefault(day_of(tm), {}).setdefault(c, []).append([tm, fr])
        except Exception as e:
            out["err"][c] = f"{type(e).__name__}: {e}"[:200]
            print("échec", c, out["err"][c], flush=True)
        if i % 20 == 0:
            print(i, "/", len(coins), c, round(time.time() - T0), "s", flush=True)
    os.makedirs("arch", exist_ok=True)
    p = f"arch/part_{SH}.json.gz"
    with gzip.open(p, "wt") as f:
        json.dump(out, f, separators=(",", ":"))
    print("écrit", p, os.path.getsize(p), "octets en", round(time.time() - T0), "s ;", len(out["err"]), "échec(s)", flush=True)


def merge_parts(parts_dir, repo_dir):
    """Fusionne les parts dans les fichiers par jour : m1/AAAA-MM-JJ.json.gz (bougies 1 min) et f/AAAA-MM-JJ.json.gz (funding).
    Une série déjà archivée n'est remplacée que par une plus complète. Met à jour index.json (jours présents)."""
    M, Fd = {}, {}
    for root, _, files in os.walk(parts_dir):
        for fn in files:
            if not fn.endswith(".json.gz"):
                continue
            P = json.load(gzip.open(os.path.join(root, fn), "rt"))
            for d, cs in (P.get("m") or {}).items():
                M.setdefault(d, {}).update(cs)
            for d, cs in (P.get("f") or {}).items():
                Fd.setdefault(d, {}).update(cs)
    changed = []
    for sub, data, size in (("m1", M, lambda x: len(x["t"])), ("f", Fd, len)):
        os.makedirs(os.path.join(repo_dir, sub), exist_ok=True)
        for d, cs in data.items():
            path = os.path.join(repo_dir, sub, d + ".json.gz")
            old = json.load(gzip.open(path, "rt")) if os.path.exists(path) else {}
            new = dict(old)
            for c, x in cs.items():
                if c not in old or size(x) > size(old[c]):
                    new[c] = x
            if new != old:
                with gzip.GzipFile(path, "wb", mtime=0) as f:
                    f.write(json.dumps(new, separators=(",", ":"), sort_keys=True).encode())
                changed.append(path)
    idx = {sub: sorted(fn[:10] for fn in os.listdir(os.path.join(repo_dir, sub)) if fn.endswith(".json.gz"))
           for sub in ("m1", "f") if os.path.isdir(os.path.join(repo_dir, sub))}
    idx["at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    idx["format"] = ("m1 : par actif, p/q = décimales des prix/volumes ; t minutes (1re puis écarts) ; c clôture (1re puis écarts) ; "
                     "o = ouverture − clôture ; h = haut − max(o, c) ; l = min(o, c) − bas ; v volume entier. f : par actif, [heure ms, taux horaire].")
    with open(os.path.join(repo_dir, "index.json"), "w") as f:
        json.dump(idx, f, separators=(",", ":"), ensure_ascii=False)
    print(len(changed), "fichier(s) modifié(s) ;", len(idx.get("m1", [])), "jours de bougies,", len(idx.get("f", [])), "jours de funding")


if __name__ == "__main__":
    if MODE == "publier":
        merge_parts(sys.argv[2], sys.argv[3])
    else:
        run()
