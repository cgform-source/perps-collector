"""Relevé public toutes les 15 min (labo historique) : positions ouvertes, funding du moment, prime et volume 24 h de chaque actif Hyperliquid
(cryptos + actions « xyz »). Hyperliquid ne garde pas l'historique des positions ouvertes : ce relevé le construit à partir d'aujourd'hui.
Données de marché publiques uniquement : aucun compte, aucune clé, rien de personnel.
Ajoute des lignes à oi/AAAA-MM-JJ.csv (UTC) : t (ms), actif, positions ouvertes, funding, prime, volume 24 h (notionnel)."""
import json, os, sys, time, urllib.request, datetime as dt

API = "https://api.hyperliquid.xyz/info"


def hl(body):
    for k in range(4):
        try:
            req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            if k == 3:
                raise
            time.sleep(5 * (k + 1))


def main(repo):
    t = int(time.time() * 1000)
    rows = []
    for dex in ("", "xyz"):
        m = hl({"type": "metaAndAssetCtxs", "dex": dex} if dex else {"type": "metaAndAssetCtxs"})
        uni, ctx = (m[0] or {}).get("universe") or [], m[1] or []
        for a, c in zip(uni, ctx):
            n = a.get("name")
            if not n or a.get("isDelisted") or not c:
                continue
            n = n if (":" in n or not dex) else dex + ":" + n
            rows.append(f"{t},{n},{c.get('openInterest') or ''},{c.get('funding') or ''},{c.get('premium') or ''},{c.get('dayNtlVlm') or ''}")
    d = dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc).strftime("%Y-%m-%d")
    os.makedirs(os.path.join(repo, "oi"), exist_ok=True)
    p = os.path.join(repo, "oi", d + ".csv")
    new = not os.path.exists(p)
    with open(p, "a") as f:
        if new:
            f.write("t,actif,positions_ouvertes,funding,prime,volume_24h\n")
        f.write("\n".join(rows) + "\n")
    print(len(rows), "actifs relevés dans", p)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
