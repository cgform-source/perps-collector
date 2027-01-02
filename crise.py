"""Salle de crise du dashboard (onglet Danger) : les 24 dangers, contrôlés même quand aucune page n'est ouverte.
Tourne à part de la collecte (crise.yml), n'écrit que sur la branche crise-data : crise.json (lu par la page) et etat.json (mémoire du programme).
Règles : sources publiques seulement ; une source muette laisse son écran « en attente », jamais « calme » ; un portefeuille est « attribué », jamais certain ;
aucun détail sur les victimes d'enlèvement ; aucun prix dans une notification (anti-spoil)."""
import csv, datetime as dt, hashlib, io, json, os, re, signal, struct, sys, time, urllib.parse, urllib.request

UTC = dt.timezone.utc
OUT = os.environ.get("CRISE_OUT", "crise")
MIN, H, J = 60000, 3600000, 86400000
UA = "perps-collector salle de crise (github.com/cgform-source/perps-collector)"
SEC_UA = os.environ.get("SEC_UA", "").strip() or UA
now = lambda: int(time.time() * 1000)


def lire(u, d=None, h=None, to=25, brut=False):
    fin = time.monotonic() + to + 35; L = []   # « to » ne compte que le silence : une réponse au compte-gouttes est arrêtée ici, et la source de secours peut servir
    with urllib.request.urlopen(urllib.request.Request(u, headers=dict({"User-Agent": UA}, **(h or {})), data=d), timeout=to) as q:
        while True:
            b = q.read1(1 << 16)
            if not b: break
            L.append(b)
            if time.monotonic() > fin: raise TimeoutError("réponse trop lente")
        if getattr(q, "length", None): raise OSError("réponse coupée")
    r = b"".join(L)
    return r if brut else r.decode("utf-8", "replace")


lj = lambda u, **k: json.loads(lire(u, **k))
hl = lambda q, to=20: json.loads(lire("https://api.hyperliquid.xyz/info", d=json.dumps(q).encode(), h={"Content-Type": "application/json"}, to=to))


def nb(x):
    try:
        return float(str(x).replace(",", ""))
    except Exception:
        return 0.0


def fr(x, d=1):
    s = f"{x:.{d}f}"
    return (s.rstrip("0").rstrip(".") if "." in s else s).replace(".", ",")


def mt(v): return f"{fr(v / 1e9)} milliards $" if v >= 1e9 else f"{fr(v / 1e6, 1 if v < 1e7 else 0)} M$" if v >= 1e6 else f"{round(v / 1e3)} k$" if v >= 1e3 else f"{round(v)} $"
def ecr(n): return f"{int(n):,}".replace(",", " ")
def al(i, t0, t, q, f=(), u=None): return {"id": str(i)[:120], "t0": int(t0), "t": t[:120], "q": q[:320], "f": [list(map(str, x)) for x in f][:4], "u": u}


# ---------- 1 et 4 : les vieux bitcoins ----------
MP = ("https://mempool.space/api", "https://blockstream.info/api")
def btc(p, brut=False):
    der = None
    for b in MP:
        try:
            return lire(b + p, brut=brut, to=40)
        except Exception as e:
            der = e
    raise der


def vi(b, i):
    n = b[i]
    return (n, i + 1) if n < 253 else (struct.unpack_from("<H", b, i + 1)[0], i + 3) if n == 253 else (struct.unpack_from("<I", b, i + 1)[0], i + 5) if n == 254 else (struct.unpack_from("<Q", b, i + 1)[0], i + 9)


def entrees(b, voulu):
    """lit un bloc entier ; rend (nombre de transactions, nombre d'entrées, [(txid dépensé, n°, txid de la dépense)]) pour les 8 premiers octets voulus"""
    n, i = vi(b, 80); T = E = 0; R = []
    for _ in range(n):
        d = i; i += 4; sw = b[i] == 0 and b[i + 1] == 1; i += 2 if sw else 0; v0 = i
        k, i = vi(b, i); mine = []
        for _ in range(k):
            h = b[i:i + 8]
            if h in voulu: mine.append((b[i:i + 32][::-1].hex(), struct.unpack_from("<I", b, i + 32)[0]))
            l, j = vi(b, i + 36); i = j + l + 4; E += 1
        m, i = vi(b, i)
        for _ in range(m):
            l, j = vi(b, i + 8); i = j + l
        v1 = i
        if sw:
            for _ in range(k):
                w, i = vi(b, i)
                for _ in range(w):
                    l, i = vi(b, i); i += l
        i += 4; T += 1
        if mine:
            t = b[d:d + 4] + b[v0:v1] + b[i - 4:i]; tx = hashlib.sha256(hashlib.sha256(t).digest()).digest()[::-1].hex(); R += [(a, x, tx) for a, x in mine]
    if i != len(b): raise ValueError("bloc mal lu")
    return T, E, R


PAT = "https://raw.githubusercontent.com/GPoet/patoshi-check/main/dataset/patoshi-blocks.csv"
def patoshi():
    """les pièces attribuées à Satoshi : 8 octets par pièce, gardés sur la branche de données (la liste publique fait 9 Mo)"""
    p = os.path.join(OUT, "satoshi.bin")
    if os.path.exists(p) and os.path.getsize(p) > 100000:
        b = open(p, "rb").read()
    else:
        b = b"".join(bytes.fromhex(r["coinbase_txid"])[::-1][:8] for r in csv.DictReader(io.StringIO(lire(PAT, to=120))) if r.get("attributed") == "true")
        if len(b) < 100000: raise ValueError("liste trop courte")
        open(p, "wb").write(b)
    return {b[i:i + 8] for i in range(0, len(b), 8)}


USA = ("bc1qa5wkgaew2dkv56kfvj49j0av5nml45x9ek9hz6", "bc1qazcm763858nkj2dj986etajv6wquslv8uxwczt", "bc1qkmk4v2xn29yge68fq6zh7gvfdqrvpq3v3p3y0s")   # saisies Silk Road et Bitfinex, adresses publiques
def bitcoin(E, R):
    tip = int(btc("/blocks/tip/height")); a = E.get("bloc") or tip - 6; voulu = patoshi(); vus = E.setdefault("sat", []); fin = min(tip, a + 12)
    for h in range(a + 1, fin + 1):
        hs = btc(f"/block-height/{h}").strip(); T, n, L = entrees(btc(f"/block/{hs}/raw", brut=True), voulu); E["bloc"] = h
        for tx0, _, tx in L: vus.append({"h": h, "tx": tx, "de": tx0, "t": now() - (tip - h) * 10 * MIN})
        time.sleep(.4)
    E["sat"] = vus = vus[-50:]; v = f"bloc {ecr(E['bloc'])}"; r = [x for x in vus if now() - x["t"] < 7 * J]
    if tip - E["bloc"] > 40: raise ValueError("trop de blocs en retard")
    R["satoshi"] = {"n": 3, "vu": v, "a": al(r[-1]["tx"], r[-1]["t"], "Un portefeuille de Satoshi a bougé", "Des bitcoins de 2009 ou 2010, jamais dépensés jusqu’ici, viennent de partir.", [("Bloc", ecr(r[-1]["h"])), ("Portefeuilles touchés", len({x["de"] for x in r}))], "https://mempool.space/tx/" + r[-1]["tx"])} if r else {"n": 0, "vu": v}


def dernier(a):
    """le plus gros envoi récent de cette adresse : sa transaction sert de preuve et de numéro (le même que dans la page), donc deux départs ne se confondent jamais"""
    try:
        time.sleep(.4); L = []
        for x in json.loads(btc("/address/" + a + "/txs"))[:25]:
            t = nb((x.get("status") or {}).get("block_time")) * 1000 or now(); z = lambda q: nb(q.get("value")) if q.get("scriptpubkey_address") == a else 0
            v = sum(z(i.get("prevout") or {}) for i in x.get("vin") or []) - sum(z(o) for o in x.get("vout") or [])
            if v > 0 and now() - t < 6 * H and re.fullmatch(r"[0-9a-f]{64}", str(x.get("txid"))): L.append((v, t, x["txid"]))
        if not L: return {}
        v, t, i = max(L); return {"t": int(min(t, now())), "i": i, "u": "https://mempool.space/tx/" + i}
    except Exception as e: print("dernier envoi :", type(e).__name__); return {}


def etats(E, R):
    S = E.setdefault("usa", {}); bouge = E.setdefault("usam", [])
    for a in USA:
        j = json.loads(btc("/address/" + a)); s = nb((j.get("chain_stats") or {}).get("spent_txo_sum")) + nb((j.get("mempool_stats") or {}).get("spent_txo_sum"))
        if a in S and s > S[a]: bouge.append(dict({"t": now(), "v": (s - S[a]) / 1e8, "q": "Des bitcoins saisis par les États-Unis", "u": "https://mempool.space/address/" + a, "i": f"https://mempool.space/address/{a}#{now()}"}, **dernier(a)))
        S[a] = s; time.sleep(.4)
    tip = E.get("bloc") or 0; der = E.get("vieux") or tip - 6; vu = "États-Unis seulement"
    if tip > der:
        try:   # gros paquets immobiles depuis plus de dix ans, dépensés dans les derniers blocs
            q = f"spending_block_id({der + 1}..{tip}),block_id(..{tip - 526000}),value(50000000000..)"
            for x in (lj("https://api.blockchair.com/bitcoin/outputs?" + urllib.parse.urlencode({"q": q, "s": "value(desc)", "limit": 10}, safe="(),.")).get("data") or []):
                bouge.append({"t": now(), "v": nb(x.get("value")) / 1e8, "q": "Un vieux portefeuille, endormi depuis plus de 10 ans", "u": "https://mempool.space/tx/" + str(x.get("spending_transaction_hash"))})
            E["vieux"] = tip; vu = f"bloc {ecr(tip)}"
        except Exception as e:
            print("vieux portefeuilles :", type(e).__name__)
    else: vu = f"bloc {ecr(tip)}"
    E["usam"] = bouge = [x for x in bouge if now() - x["t"] < 3 * J][-40:]; r = [x for x in bouge if now() - x["t"] < 2 * J]; t = sum(x["v"] for x in r); g = max(r, key=lambda x: x["v"], default=None)
    R["etats"] = {"n": 3 if t >= 10000 else 2, "vu": vu, "a": al(g.get("i") or g["u"], g["t"], g["q"] + " bougent" if "saisis" in g["q"] else "Un très vieux portefeuille se réveille", f"{g['q']} : {ecr(g['v'])} bitcoins viennent de partir.", [("Envois en 2 jours", len(r)), ("En tout", ecr(t) + " bitcoins")], g["u"])} if g and t >= 500 else {"n": 0, "vu": vu}


# ---------- 2 et 3 : Trump, World Liberty, Fondation Ethereum ----------
WAL = {"trump": (("0x94845333028B1204Fbe14E1278Fd4Adde46B22ce", "attribué à Trump"), ("0x5be9a4959308A0D0c7bC0870E319314d8D957dBB", "de World Liberty"), ("0x44a681DD2AE212E6b8Ed676B793eA802c7655FaD", "de World Liberty")),
       "ethf": (("0xde0B295669a9FD93d5F28D9Ec85E40f4cb697BAe", "de la Fondation Ethereum"), ("0x9fC3dc011b461664c835F2527fffb1169b3C213e", "de la Fondation Ethereum"))}
PLAT = re.compile(r"\b(binance|coinbase|kraken|okx|bybit|bitfinex|kucoin|gate\.?io|htx|huobi|crypto\.com|gemini|bitstamp|robinhood|bitget|mexc|upbit)\b", re.I)
iso = lambda s: int(dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() * 1000)
def nom_to(o):
    o = o or {}; t = " ".join(str(x) for x in [o.get("name")] + [y.get("name") for y in ((o.get("metadata") or {}).get("tags") or []) if y] if x); m = PLAT.search(t); return m.group(0) if m else ""
def sorties(ad, eth):
    B = "https://eth.blockscout.com/api/v2/addresses/" + ad; O = []
    for x in lj(B + "/token-transfers?type=ERC-20&filter=from").get("items") or []:
        k, z = x.get("token") or {}, x.get("total") or {}; q = nb(z.get("value")) / 10 ** nb(z.get("decimals") or k.get("decimals") or 18); O.append({"t": iso(x["timestamp"]), "v": q * nb(k.get("exchange_rate")), "s": str(k.get("symbol") or "")[:12], "to": x.get("to"), "h": x.get("transaction_hash")})
    for r, k in (("/internal-transactions?filter=from", "transaction_hash"), ("/transactions?filter=from", "hash")):
        time.sleep(.6)
        for x in lj(B + r).get("items") or []:
            q = nb(x.get("value")) / 1e18
            if x.get("success") is not False and x.get("status") != "error" and q > 0: O.append({"t": iso(x["timestamp"]), "v": q * eth, "s": "ETH", "to": x.get("to"), "h": x.get(k)})
    time.sleep(.6); return [x for x in O if x["v"] >= 1000 and x["h"]]
# des dollars numériques vers une plateforme : de quoi acheter ; tout autre jeton : de quoi vendre ; ailleurs, on ne sait pas. Une ligne par envoi. La même règle que dans la page
DOLN = re.compile(r"^(?:USD1|USDC|USDT|USDT0|DAI|USDS|PYUSD|FDUSD|TUSD|BUSD|GUSD|RLUSD|USDP|USDG)$", re.I)
def raconte(i, g, Q):
    som = lambda L: sum(x["v"] for x in L); dol = lambda x: bool(DOLN.match(x["s"])); n = len(Q)
    def uni(L): U = list(dict.fromkeys(L)); return ", ".join(U[:-1]) + " et " + U[-1] if len(U) > 1 else U[0] if U else ""
    P = [x for x in Q if nom_to(x["to"])]; A = [x for x in P if dol(x)]; B = [x for x in P if not dol(x)]; se = "" if not P else "achat" if som(A) > som(B) else "vente"
    K = (A if se == "achat" else B) if se else Q; wl = any("World" in x["nm"] for x in Q); tr = any("Trump" in x["nm"] for x in Q)
    qui = "de la Fondation Ethereum" if i == "ethf" else "de Trump et World Liberty" if wl and tr else "de World Liberty" if wl else "d’un portefeuille attribué à Trump"; ti = (f"{se} possible : " if se else "") + (f"{n}\u00a0envois" if n > 1 else "gros envoi" if i == "ethf" else "envoi") + " " + qui
    quoi = mt(som(K)) + (f" en dollars numériques ({uni([x['s'] for x in K])})" if all(map(dol, K)) else f" en {uni([x['s'] for x in K][:6])}")
    a = al(g["h"], g["t"], ti[0].upper() + ti[1:], f"{quoi} vers " + (uni([nom_to(x["to"]) for x in K]) + ", une plateforme" if se else "une autre adresse" if len(K) == 1 else "d’autres adresses") + ".",
           [] if n > 1 else [("Destination", nom_to(g["to"]) or "pas une plateforme connue"), ("Taille", mt(g["v"]))], "https://etherscan.io/tx/" + g["h"])
    if se == "achat": a.update(h="Le sens probable", p="Des dollars sur une plateforme servent souvent à acheter : plutôt bon signe.", x="Ce qui sera fait de ces dollars. Un achat n’est pas certain.")
    elif not se: a.update(h="Le sens probable", p="Rien de sûr : l’argent n’est pas allé sur une plateforme connue.")
    if n > 1: a["l"] = [{"t": x["t"], "v": mt(x["v"]), "s": x["s"], "d": nom_to(x["to"]), "h": x["h"]} for x in sorted(Q, key=lambda x: -x["t"])[:40]]
    return {"n": 3 if g["v"] >= 5e7 and se != "achat" else 2, "a": a}
def portefeuilles(i, R, eth):
    G = WAL[i]; nous = {a.lower() for a, _ in G}; L = []
    for a, nm in G: L += [dict(x, nm=nm) for x in sorties(a, eth) if str((x["to"] or {}).get("hash") or "").lower() not in nous]
    L.sort(key=lambda x: -x["t"]); r = [x for x in L if now() - x["t"] < J]; V = sorted(x["v"] for x in L); med = V[len(V) // 2] if V else 0; g = max(r if i == "trump" else [x for x in r if x["v"] >= max(1e6, 5 * med)], key=lambda x: x["v"], default=None); vu = f"{len(G)} portefeuilles"
    if not g: R[i] = {"n": 0, "vu": vu}; return
    R[i] = dict(vu=vu, **raconte(i, g, r if i == "trump" else [x for x in r if x["v"] >= max(1e6, 5 * med)]))


# ---------- 5 : Strategy ----------
def saylor(E, R):
    h = {"User-Agent": SEC_UA}; F = lj("https://data.sec.gov/submissions/CIK0001050446.json", h=h)["filings"]["recent"]; L = []
    for i, f in enumerate(F["form"]):
        if f == "8-K" and len(L) < 4: L.append((F["accessionNumber"][i].replace("-", ""), F["primaryDocument"][i], F["acceptanceDateTime"][i], F["filingDate"][i]))
    S = E.setdefault("mstr", {}); D = []
    for acc, doc, t, d in L:
        if acc not in S:
            x = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"&#160;|&nbsp;|&#8217;", " ", lire(f"https://www.sec.gov/Archives/edgar/data/1050446/{acc}/{doc}", h=h, to=40)))); time.sleep(.3); S[acc] = lit_8k(x, iso(t), acc, doc)
        D.append(S[acc])
    E["mstr"] = {a: S[a] for a, *_ in L if a in S}; D = [x for x in D if x.get("tot") or x.get("ven")]
    if not D: raise ValueError("aucune déclaration lue")
    a, b = D[0], (D[1] if len(D) > 1 else None); vend = a.get("ven") or (max(0, b["tot"] - a["tot"]) if b and a.get("tot") and b.get("tot") else 0); jour = dt.datetime.fromtimestamp(a["t"] / 1000, UTC)
    MO = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]; vu = f"déclaration du {jour.day} {MO[jour.month - 1]}"
    if vend >= 1: R["saylor"] = {"n": 3, "vu": vu, "a": al(a["acc"], a["t"], "Strategy vend des bitcoins", "La société de Michael Saylor vient de déclarer une réserve de bitcoins plus petite qu’avant.", [("Bitcoins vendus", ecr(vend))] + ([("Part de sa réserve", fr(vend / (a["tot"] + vend) * 100, 1) + " %")] if a.get("tot") else []) + [("Preuve", "déclaration officielle à la SEC")], a["u"])}
    else: R["saylor"] = {"n": 0, "vu": vu, "c": "dernier geste : achat" if a.get("ach") else "ni achat, ni vente"}
def lit_8k(x, t, acc, doc):
    """tableau « bitcoin holdings » : achats et ventes de la période, puis réserve totale. Le nombre qui suit les titres de colonnes, dans leur ordre."""
    r = {"t": t, "acc": acc, "u": f"https://www.sec.gov/Archives/edgar/data/1050446/{acc}/{doc}", "ach": 0, "ven": 0, "tot": 0}
    m = re.search(r"((?:BTC|Bitcoin)\s+(?:Purchased|Acquired|Sold)\b.{0,900})", x, re.I)
    if m:
        z = m.group(1); T = [(k.start(), k.group(1).lower()) for k in re.finditer(r"\b((?:BTC|Bitcoin)\s+(?:Purchased|Acquired|Sold)|Aggregate\s+(?:BTC|Bitcoin)\s+Holdings|Aggregate\s+(?:Purchase|Sale|Sales)\s+Price|Average\s+(?:Purchase|Sale|Sales)\s+Price)", z, re.I)]
        if T:
            reste = z[T[-1][0]:]; reste = re.sub(r"\((?:\d|in [a-z]+)\)", " ", reste); N = re.findall(r"(?<![\w.])\$?\s?(\d[\d,]*(?:\.\d+)?|-|–|—)(?![\w])", reste)
            for (_, k), v in zip(T, N):
                v = 0 if v in "-–—" else nb(v)
                if "holdings" in k: r["tot"] = v
                elif "sold" in k: r["ven"] = v
                elif "price" not in k: r["ach"] = v
    s = re.search(r"\bsold\s+(?:an aggregate of\s+|approximately\s+)?([\d,]{2,})\s+(?:bitcoins?|BTC)\b", x, re.I)
    if s and not r["ven"]: r["ven"] = nb(s.group(1))
    if not 1e4 < r["tot"] < 5e6: r["tot"] = 0
    return r


# ---------- 6 : les fonds Bitcoin et Ethereum de BlackRock (fichier officiel du jour) ----------
FONDS = {"IBIT": ("https://www.ishares.com/us/products/333011/ibit/latest-holdings.csv", "BTC"), "ETHA": ("https://www.ishares.com/us/products/337614/etha/latest-holdings.csv", "ETH")}
def etf(E, R):
    S = E.setdefault("etf", {}); ok = 0; pire = None
    for k, (u, s) in FONDS.items():
        try:
            t = lire(u); d = re.search(r'as of,?\s*"?([A-Z][a-z]{2} \d{1,2}, \d{4})', t); q = 0
            for l in csv.reader(io.StringIO(t)):
                if l and l[0].strip() == s:
                    q = max((nb(x) for x in l[7:8]), default=0)
            if not d or not q: continue
            j = dt.datetime.strptime(d.group(1), "%b %d, %Y").strftime("%Y-%m-%d"); H_ = S.setdefault(k, []); ok += 1
            if not H_ or H_[-1][0] < j: H_.append([j, q])
            S[k] = H_ = H_[-140:]
            if len(H_) > 1:
                x = (H_[-1][1] / H_[-2][1] - 1) * 100; F = [(b[1] / a[1] - 1) * 100 for a, b in zip(H_, H_[1:])]; c5 = (H_[-1][1] / H_[-min(6, len(H_))][1] - 1) * 100
                n = 3 if x <= -1.5 else 2 if x <= -.6 or c5 <= -2 else 0; z = {"n": n, "x": x, "c5": c5, "k": k, "j": j, "rec": x <= min(F), "nb": len(F)}
                if pire is None or (z["n"], -z["x"]) > (pire["n"], -pire["x"]): pire = z
        except Exception as e:
            print("etf", k, type(e).__name__, str(e)[:80])
    if not ok: raise ValueError("aucun fonds lu")
    if pire and pire["n"]:
        nom = {"IBIT": "Bitcoin", "ETHA": "Ethereum"}[pire["k"]]; from zoneinfo import ZoneInfo
        # le fichier du jour arrive souvent le lendemain, ou après un week-end : l'alerte est datée de sa réception, et le dit
        cle = pire["k"] + pire["j"]; V_ = S.setdefault("recu", {}); t0 = V_.setdefault(cle, max(int(dt.datetime.fromisoformat(pire["j"] + "T21:00:00+00:00").timestamp() * 1000), now() - 20 * H) if not V_ else now())
        if len(V_) == 1: S.setdefault("sans", cle)  # la première, vue avant ce changement : son heure de réception n'est pas connue, elle n'est pas écrite
        S["recu"] = {k_: v_ for k_, v_ in V_.items() if now() - v_ < 40 * 24 * H}; r_ = dt.datetime.fromtimestamp(t0 / 1000, ZoneInfo("Europe/Paris"))
        R["etf"] = {"n": pire["n"], "vu": "chiffres du " + pire["j"][8:] + "/" + pire["j"][5:7], "a": al(cle, t0, f"Grosse sortie du fonds {nom} de BlackRock", f"Le plus gros fonds {nom} a perdu {fr(-(pire['x'] if pire['x'] <= -.6 else pire['c5']), 1)} % de ses pièces en {'une journée' if pire['x'] <= -.6 else 'cinq jours de Bourse'}.", [("Chiffres du", pire["j"][8:] + "/" + pire["j"][5:7])] + ([("Reçu", f"le {r_:%d/%m} à {r_.hour} h {r_.minute:02d}")] if S.get("sans") != cle else []) + [("Preuve", "fichier officiel de BlackRock")] + ([("Taille", f"la plus grosse en {pire['nb']} jours de suivi")] if pire["rec"] and pire["nb"] >= 20 else []), "https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf" if pire["k"] == "IBIT" else "https://www.ishares.com/us/products/337614/ishares-ethereum-trust-etf")}
    else: R["etf"] = {"n": 0, "vu": "fonds de BlackRock", "c": "sorties normales" if pire else "premier jour de suivi"}


# ---------- 7 : les réserves des plateformes ----------
CEX = {"binance-cex": "Binance", "okx": "OKX", "bybit": "Bybit", "bitfinex": "Bitfinex"}
def cex(E, R):
    S = E.setdefault("cex", {})
    if S.get("at") and now() - S["at"] < 50 * MIN and S.get("r"): R["cex"] = dict(S["r"], at=S["at"]); return
    P = []; ok = 0
    for s, nom in CEX.items():
        try:
            j = lj("https://api.llama.fi/protocol/" + s, to=90); T, U = j.get("tokens") or [], j.get("tokensInUsd") or []
            if len(T) < 40 or len(U) < 40: continue
            px = {k: v / T[-1]["tokens"][k] for k, v in U[-1]["tokens"].items() if T[-1]["tokens"].get(k)}; tot = sum(U[-1]["tokens"].values())
            flux = lambda a, b: sum((b["tokens"].get(k, 0) - a["tokens"].get(k, 0)) * p for k, p in px.items())
            # flux au prix d'aujourd'hui : une baisse des prix n'est pas une sortie
            jours = [x for i, x in enumerate(T) if i == len(T) - 1 or x["date"] % 86400 == 0]; F = [flux(a, b) / tot * 100 for a, b in zip(jours[-92:], jours[-91:])]; x = F[-1]; med = sorted(abs(v) for v in F[:-1])[len(F[:-1]) // 2]; ok += 1
            if x <= -max(5, 6 * med): P.append((x, nom, -x / max(med, .05)))
        except Exception as e:
            print("cex", s, type(e).__name__, str(e)[:80])
        time.sleep(1)
    if ok < 2: raise ValueError("réserves illisibles")
    P.sort(); r = {"n": 3 if len(P) > 1 or (P and P[0][0] <= -15) else 2 if P else 0, "vu": f"{ok} plateformes"}
    if P: r["a"] = al("cex" + P[0][1] + str(now() // J), now(), f"Les réserves de {P[0][1]} fondent" if len(P) == 1 else f"Les réserves de {len(P)} plateformes fondent", " et ".join(f"{n} a perdu {fr(-x)} %" for x, n, _ in P[:2]) + " de ses réserves en une journée.", [("Plateformes", f"{len(P)} sur {ok}"), ("Taille", f"{round(P[0][2])} fois l’habitude")], "https://defillama.com/cexs")
    S.update(at=now(), r=r); R["cex"] = r


# ---------- 8 : Wintermute (adresse attribuée par des enquêtes publiques, non confirmée) ----------
WMA = "0xecb63caa47c7c4e77f60f1ce858cf28dc2b82b00"
def wintermute(E, R):
    S = L = 0.0
    for p in hl({"type": "clearinghouseState", "user": WMA}).get("assetPositions") or []:
        q = p.get("position") or {}; v = abs(nb(q.get("positionValue")))
        if nb(q.get("szi")) < 0: S += v
        else: L += v
    W = E.setdefault("win", []); t = now(); h = [x for x in W if 50 * MIN <= t - x[0] <= 110 * MIN]; W.append([t, round(S), round(L)]); E["win"] = W[-200:]; h = h[-1] if h else None
    R["winter"] = {"n": 2, "a": al(f"w{t // H}", t, "Wintermute parie à la baisse", "Ses paris à la baisse sur Hyperliquid ont doublé en une heure.", [("Paris à la baisse", f"{round(S / (S + L) * 100)} % du total"), ("Adresse", "attribuée, non confirmée")], "https://app.hyperliquid.xyz/explorer/address/" + WMA)} if h and S >= 2 * h[1] and S - h[1] >= .25 * (S + L) and S - h[1] >= 2e7 else {"n": 0, "c": "activité normale" if S + L else "aucun pari ouvert"}


# ---------- 9, 10, 11 : quantique, IA, piratages ----------
def quantique(E, R):
    t = lire("https://raw.githubusercontent.com/bitcoin/bips/master/bip-0360.mediawiki"); s = (re.search(r"Status:\s*(\w+)", t) or [None, ""])[1]
    if not s: raise ValueError("statut illisible")
    R["quant"] = {"n": 0, "vu": "BIP-360 : " + {"draft": "brouillon", "complete": "texte terminé", "deployed": "activé"}.get(s.lower(), s)}
def piratages(E, R):
    t = now(); L = sorted(({"t": int(nb(x.get("date")) * 1000), "n": str(x.get("name") or "?")[:40], "v": nb(x.get("amount")), "k": str(x.get("technique") or x.get("classification") or "")[:60], "u": x.get("source")} for x in lj("https://api.llama.fi/hacks", to=60)), key=lambda x: -x["v"]); L = [x for x in L if 0 < x["t"] < t + J and t - x["t"] < 72 * H]
    g = next((x for x in L if x["v"] >= 2.5e7), None); ia = next((x for x in L if x["v"] >= 5e6 and re.search(r"deep ?fake|\bA\.?I\b|artificial intel", x["k"], re.I)), None)
    R["hack"] = {"n": 3 if g["v"] >= 1e8 else 2, "a": al("h" + g["n"] + str(g["t"]), g["t"], ("Énorme" if g["v"] >= 1e8 else "Gros") + f" piratage : {g['n']}", f"{g['n']} vient d’être vidé" + (" de plus de 100 millions de dollars." if g["v"] >= 1e8 else "."), [("Perte", mt(g["v"])), ("Méthode", g["k"] or "pas encore connue"), ("Source", "DefiLlama")], g["u"] or "https://defillama.com/hacks")} if g else {"n": 0, "vu": "liste de DefiLlama"}
    R["ia"] = {"n": 2, "a": al("i" + ia["n"] + str(ia["t"]), ia["t"], f"Une IA a servi au piratage de {ia['n']}", "La liste publique des piratages cite une IA ou de fausses images dans la méthode.", [("Perte", mt(ia["v"])), ("Méthode", ia["k"])], ia["u"] or "https://defillama.com/hacks")} if ia else {"n": 0}


# ---------- 12 : USDC et USDT face au vrai dollar ----------
def stables(E, R):
    j = lj("https://api.kraken.com/0/public/Ticker?pair=USDTUSD,USDCUSD").get("result") or {}; P = {}
    for k, v in j.items(): P["USDT" if "USDT" in k else "USDC"] = nb((v.get("c") or [0])[0])
    if len(P) < 2 or not all(.2 < x < 5 for x in P.values()): raise ValueError("prix illisibles")
    k = max(P, key=lambda x: abs(P[x] - 1)); e = P[k] - 1; S = E.setdefault("stab", {}); S["f"] = S.get("f", 0) + 1 if abs(e) >= .006 else 0
    R["stable"] = {"n": 3 if abs(e) >= .02 else 2, "a": al("s" + k + str(now() // (6 * H)), now(), f"L’{k} s’écarte de 1 dollar", f"Il s’échange à {fr(P[k], 3)} dollar.", [("Écart", fr(abs(e) * 100, 1) + " %"), ("Source", "Kraken")])} if abs(e) >= .02 or S["f"] >= 2 else {"n": 0, "vu": "Kraken"}


# ---------- 13 : le réseau Bitcoin ----------
def reseau(E, R):
    B = json.loads(btc("/blocks")); t = now(); d = (t - max(nb(b.get("timestamp")) for b in B[:3]) * 1000) / MIN; n, a = 0, None
    if d >= 120: n = 3 if d >= 240 else 2; a = al(f"bloc{B[0].get('height')}", t - d * MIN, "Le Bitcoin n’avance plus", f"Aucun nouveau bloc depuis {round(d / 60)} heures, au lieu d’un toutes les dix minutes.", [("Dernier bloc", ecr(B[0].get("height") or 0))], "https://mempool.space")
    try:
        p = lj("https://mempool.space/api/v1/mining/pools/24h"); tot = nb(p.get("blockCount")) or 1; g = max(p.get("pools") or [], key=lambda x: nb(x.get("blockCount")), default=None)
        if g and tot > 100 and nb(g["blockCount"]) / tot >= .51 and n < 3: n = 3; a = al("51" + str(t // J), t, "Un seul groupe contrôle plus de la moitié du réseau", f"{str(g.get('name'))[:30]} a trouvé {round(nb(g['blockCount']) / tot * 100)} % des blocs des dernières 24 heures.", [("Risque", "il pourrait annuler des envois récents")], "https://mempool.space/graphs/mining/pools")
        q = lj("https://mempool.space/api/v1/mining/hashrate/3m").get("hashrates") or []; V = [nb(x.get("avgHashrate")) for x in q]
        if len(V) > 30:
            x = sum(V[-3:]) / 3 / max(sum(V[-17:-3]) / 14, 1) - 1
            if x <= -.3 and n < 2: n = 2; a = al("puis" + str(t // (3 * J)), t, "Le réseau Bitcoin perd sa puissance", f"Sa puissance de calcul a baissé de {round(-x * 100)} % en deux semaines.", [("Source", "mempool.space")], "https://mempool.space/graphs/mining/hashrate-difficulty")
    except Exception as e: print("reseau", type(e).__name__)
    R["reseau"] = {"n": n, "a": a, "vu": f"bloc {ecr(B[0].get('height') or 0)}"}


# ---------- 14 à 18 : Hyperliquid, S&P 500, or, argent, pétrole ----------
def hyper(E, R):
    der = None
    for _ in range(3):
        try:
            s = hl({"type": "exchangeStatus"}, 12).get("specialStatuses"); E["hlko"] = 0; R["hl"] = {"n": 2, "a": al("etat" + json.dumps(s)[:80], now(), "Hyperliquid annonce un état particulier", "La plateforme signale elle-même un fonctionnement différent. Certains ordres peuvent être refusés.")} if s else {"n": 0}; return
        except Exception as e: der = e; time.sleep(20)
    lire("https://api.kraken.com/0/public/Time"); E["hlko"] = E.get("hlko") or now(); R["hl"] = {"n": 3, "a": al(f"panne{E['hlko'] // H}", E["hlko"], "Hyperliquid ne répond plus", "Trois demandes de suite sans réponse, alors que les autres sites répondent.", [("Stops déjà posés", "ils restent chez Hyperliquid")])}
KR = {"sp": ("xyz:SP500", -3.5, -6.5, -2, -3.6, "Le S&P 500 chute", "Krach du S&P 500"), "or": ("xyz:GOLD", -3.8, -5.5, -2, -3, "L’or chute", "L’or s’effondre"), "argent": ("xyz:SILVER", -6.8, -9.5, -3.6, -5, "L’argent chute", "L’argent s’effondre"), "petrole": ("xyz:CL", -8, -13, -4.5, -7, "Le pétrole chute", "Le pétrole s’effondre")}
def krach(i, E, R):
    c, a24, b24, a2, b2, ti, tk = KR[i]; t = now(); K = [(int(k["t"]) + 15 * MIN, nb(k["c"])) for k in hl({"type": "candleSnapshot", "req": {"coin": c, "interval": "15m", "startTime": t - 26 * H, "endTime": t}})]; K = [k for k in K if k[1] > 0]
    if len(K) < 20: raise ValueError("bougies manquantes")
    p = K[-1][1]; av = lambda h: next((k[1] for k in reversed(K) if k[0] <= t - h * H), 0); V = {}
    for h, a, b in ((24, a24, b24), (2, a2, b2)):
        q = av(h); x = (p / q - 1) * 100 if q else 0; V[h] = (3 if x <= b else 2 if x <= a else 0, x)
    n = max(V[24][0], V[2][0]); S = E.setdefault("kr", {}); M = S.get(i); E.setdefault("mv", {})[i] = [round(V[2][1], 2), round(V[24][1], 2)]
    if not n:
        if M and t - M["t0"] < 6 * H and (V[24][1] <= a24 * .6 or V[2][1] <= a2 * .6): R[i] = M["r"]; return
        S.pop(i, None); R[i] = {"n": 0}; return
    h = 2 if V[2][0] >= V[24][0] and V[2][0] else 24; t0 = M["t0"] if M and t - M["t0"] < 6 * H else t; n = max(n, M["r"]["n"] if M and t0 != t else 0)
    r = {"n": n, "a": al(f"{i}{n}{t0 // H}", t0, tk if n > 2 else ti, "Une chute comme il y en a une fois tous les deux ou trois ans." if n > 2 else "Une chute comme il y en a moins d’un jour sur cent.", [("Chute", f"{fr(-V[h][1])} % en {h} h")])}; S[i] = {"t0": t0, "r": r}; R[i] = r


# ---------- 19 à 23 : faillites, interdictions, enlèvements, guerre, Fed ----------
CRY = re.compile(r"crypto|bitcoin|blockchain|digital asset|coinbase|galaxy digital|marathon digital|\bmara\b|riot platforms|cleanspark|bakkt|gemini|circle internet|bullish|exodus|strategy inc|bitmine|bitdeer|hut 8|core scientific|robinhood|etoro|kraken|grayscale", re.I)
def faillites(E, R, F):
    h = {"User-Agent": SEC_UA}; S = E.setdefault("fail", []); vu = E.setdefault("failv", []); ok = 0
    try:
        rang = E.get("rang") or {}
        if not rang or now() - E.get("rangt", 0) > 7 * J: rang = {str(v["cik_str"]): i for i, v in enumerate(list(lj("https://www.sec.gov/files/company_tickers.json", h=h, to=60).values())[:1500])}; E["rang"], E["rangt"] = rang, now()
        x = lire("https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&company=&dateb=&owner=include&count=100&output=atom", h=h, to=40); ok += 1
        for e in re.findall(r"<entry>(.*?)</entry>", x, re.S):
            acc = (re.search(r"accession-number=([\d-]+)", e) or [None, ""])[1]
            if "Item 1.03" not in e or not acc or acc in vu: continue
            vu.append(acc); ti = (re.search(r"<title>(.*?)</title>", e, re.S) or [None, ""])[1]; nom = re.sub(r"^8-K(/A)?\s*-\s*|\s*\(\d{6,10}\).*$", "", ti).strip(); cik = (re.search(r"\((\d{6,10})\)", ti) or [None, "0"])[1].lstrip("0")
            if cik in rang or CRY.search(nom): S.append({"t": now(), "n": nom[:60], "g": 3, "u": (re.search(r'<link[^>]+href="([^"]+)"', e) or [None, None])[1], "p": "document officiel de la SEC"})
    except Exception as e: print("sec", type(e).__name__, str(e)[:80])
    try:
        for d in lj("https://api.fdic.gov/banks/failures?" + urllib.parse.urlencode({"fields": "NAME,CITYST,FAILDATE,QBFASSET", "sort_by": "FAILDATE", "sort_order": "DESC", "limit": 5, "format": "json"})).get("data") or []:
            d = d.get("data") or d; k = "fdic" + str(d.get("NAME")) + str(d.get("FAILDATE")); m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(d.get("FAILDATE") or "")); t = int(dt.datetime(int(m[3]), int(m[1]), int(m[2]), tzinfo=UTC).timestamp() * 1000) if m else 0; v = nb(d.get("QBFASSET")) * 1000
            if k in vu or now() - t > 4 * J: continue
            vu.append(k)
            if v >= 1e9: S.append({"t": t, "n": str(d.get("NAME")).title()[:60], "g": 3 if v >= 2e10 else 2, "u": "https://www.fdic.gov/bank-failures/failed-bank-list", "p": "autorité bancaire américaine"})
        ok += 1
    except Exception as e: print("fdic", type(e).__name__, str(e)[:80])
    E["fail"] = S = [x for x in S if now() - x["t"] < 72 * H][-20:]; E["failv"] = vu[-400:]; pr = presse(F, "faillite", 24)
    if S: g = max(S, key=lambda x: (x["g"], x["t"])); R["faillite"] = {"n": g["g"], "a": al(g["n"] + str(g["t"]), g["t"], f"{g['n']} fait faillite", "Le dossier officiel vient d’être déposé.", [("Preuve", g["p"])], g["u"])}
    elif pr: R["faillite"] = pr if pr["n"] else ({"n": 0, "vu": "SEC et banques"} if ok else pr)
    elif ok: R["faillite"] = {"n": 0, "vu": "SEC et banques"}


AGC = re.compile(r"\b(reuters|bloomberg|associated press|afp|wsj|wall street journal|financial times|cnbc|bbc|le monde|franceinfo|les echos|coindesk|the block|cointelegraph|decrypt|financialjuice|deitaone|firstsquawk|walter bloomberg|watcherguru)\b", re.I)
HIST = r"\b(ftx|mt\.? ?gox|celsius|terraform|blockfi|voyager|genesis|three arrows|3ac|alameda|estate|creditors?|trustee|emerg(?:es|ed)|repay\w*|anniversary|years? ago|sentenc\w*|convicted|trial|lawsuit)\b"
PAYS = r"\b(?:china|chinese|india|indian|u\.?s\.?|united states|america|e\.?u\.?|europe\w*|russia\w*|korea\w*|japan\w*|u\.?k\.?|britain|brazil\w*|turkey|t[üu]rkiye|nigeria\w*|indonesia\w*|vietnam\w*|france|germany|chine|inde|russie|cor[ée]e|japon|br[ée]sil|turquie)\b"
RG = {"faillite": (r"\b(?:files? for (?:chapter 11|bankruptcy)|filed for (?:chapter 11|bankruptcy)|chapter 11|declares? bankruptcy|goes bankrupt|insolven(?:t|cy)|(?:halts?|suspends?|freezes?|pauses?|halted|suspended|frozen|paused) (?:all )?(?:customer )?withdrawals|bank (?:failure|collapses?|run)|seized by (?:the )?(?:fdic|regulators?)|d[ée]p[ôo]t de bilan|(?:est|en) faillite|retraits (?:suspendus|bloqu[ée]s|gel[ée]s))", HIST, None, "Une faillite est annoncée"),
      "interdit": (r"\b(?:bans?|banned|banning|outlaws?|outlawed|prohibits?|prohibited|interdit|interdisent|interdiction)\b.{0,50}\b(?:crypto\w*|bitcoin|stablecoins?|digital assets?)\b|\b(?:crypto\w*|bitcoin|stablecoins?|digital assets?)\b.{0,40}\b(?:banned|outlawed|prohibited|ban\b|interdit\w*)", r"\b(?:lifts?|lifted|revers\w*|overturn\w*|reject\w*|unban\w*|won.?t|will not|no plans?|ends?|eas(?:es|ed|ing)|scraps?|against|oppos\w*|cbdc|ads?|advert\w*|account|user|atm|reddit|x/twitter|could|might|would|consider\w*|propos\w*|calls? for|urges?)\b", PAYS, "Un pays s’attaque à la crypto"),
      "fed": (r"\b(?:fed|federal reserve|fomc)\b.{0,60}\b(?:emergency|unscheduled|inter-?meeting|surprise)\b.{0,30}\b(?:meeting|rate|cut|hike|decision|statement)\b|\b(?:emergency|unscheduled|inter-?meeting|surprise)\b.{0,20}\b(?:fed|fomc|federal reserve|rate cut|rate hike)\b", r"\b(?:calls? for|should|urges?|could|if the|may|might|would|odds|bets?|pric(?:es|ed|ing)|expect\w*|demand\w*|needs?|history|2020|2008)\b|\?", None, "La Fed agit en urgence"),
      "guerre": (r"\b(?:declares? war|declared war|invades?|invaded|invasion of|airstrikes?|air strikes?|missiles? (?:hit|strike|struck|attack|launched)|launch(?:es|ed) (?:an? )?(?:attack|strikes?|missiles?|invasion)|nuclear (?:strike|test|weapon used)|strikes? (?:on )?(?:iran|israel|taiwan|ukraine|russia|tehran|kyiv|moscow)|attacks? (?:on )?(?:iran|israel|taiwan|nato)|d[ée]clare la guerre|frappes? (?:sur|contre))", r"\b(?:trade war|price war|tariff war|ceasefire|cease-fire|truce|peace deal|anniversary|movie|game)\b", None, "Un conflit secoue les marchés")}
def date_(s):
    m = re.match(r"(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)", str(s))
    if m: return int(dt.datetime(*map(int, m.groups()), tzinfo=UTC).timestamp() * 1000)
    try: return iso(s)
    except Exception: pass
    try: from email.utils import parsedate_to_datetime; return int(parsedate_to_datetime(str(s)).timestamp() * 1000)
    except Exception: return 0
def titres(F, h):
    L = []
    def add(t, en, f, s, u):
        en = re.sub(r"\s+", " ", str(en or f or "")).strip(); t = t if isinstance(t, (int, float)) else date_(t)
        if t and 0 <= now() - t + 6e5 < h * H + 6e5 and len(en) >= 12: L.append({"t": int(t), "en": en, "fr": str(f or ""), "h": str(s or "")[:40], "u": u})
    for d in F.get("danger") or []:
        if not d.get("denied"): [add(d.get("story_first") or d.get("first"), d.get("head_en") or d.get("head"), d.get("head"), str(s).lstrip("@"), d.get("url")) for s in (d.get("srcs") or [])[:8]]
    for r in F.get("risks") or []:
        if not r.get("kind"): add(r.get("t"), r.get("title"), r.get("fr"), str(r.get("src") or "").replace("www.", ""), r.get("url"))
    G = (F.get("gnews") or {}).get("by") or {}
    for k in ("BTC", "ETH", "SP500", "GOLD", "SILVER", "CL", "BRENTOIL", "COIN"): [add(x.get("t"), x.get("title"), x.get("fr"), x.get("src") or "presse", x.get("url")) for x in G.get(k) or []]
    return sorted(L, key=lambda x: -x["t"])
def presse(F, i, h):
    r, non, pays, ti = RG[i]; S = {}
    for x in titres(F, h):
        t = x["en"]
        if re.search(r, t, re.I) and not re.search(non, t, re.I) and (not pays or re.search(pays, t, re.I)): S.setdefault(x["h"].lower(), x)
    L = list(S.values()); ag = sum(bool(AGC.search(x["h"]) or AGC.search(x["en"][:60])) for x in L); n = 3 if len(L) >= 3 and ag else 2 if len(L) >= 2 or ag else 0
    if not n: return {"n": 0}
    x = L[0]; t0 = min(y["t"] for y in L); q = re.sub(r"https?://\S+", "", x["fr"] if x["fr"] and x["fr"] != x["en"] else x["en"]).strip()
    return {"n": n, "s": len(L), "a": al(f"{i}{n}{t0 // (12 * H)}", t0, ti, q[:240], [("Preuve", f"{len(L)} sources" if len(L) > 1 else x["h"][:28])], x["u"])}
ENL, SUITE = re.compile(r"enl[eè]v|s[ée]questr|kidnapp|\brapts?\b|ravisseur|crypto-?rapt", re.I), re.compile(r"condamn|proc[eè]s|jug[ée]|garde à vue|mis en examen|mise en examen|arr[eê]t[ée]|interpell|prison|tribunal|assises|requis|suspect|comment |pourquoi |tentative d[ée]jou", re.I)
# ---------- guerre (28 déc.) : la même règle que dans la page ----------
# Orange : une attaque nouvelle contre un pays, lue dans trois journaux au moins (deux avec une agence), même marchés calmes. Rouge : pareil, et les marchés réagissent.
# Une guerre déjà installée n'allume l'écran que si les marchés bougent. Un même pays n'alerte qu'une fois, pendant 24 h après les premiers titres.
CNF = json.loads(r'''{"att":"\\b(?:air|missile|drone|precision|military|nuclear|retaliatory|surprise)[ -]{0,3}strikes?\\b|\\bairstrikes?\\b|\\bstrikes?\\s+(?:on|against|in|at|inside|near)\\b|\\battacks?\\s+(?:on|against)\\b|\\b(?:strikes|struck|attacks|attacked|bombs|bombed|hits)\\s+(?:\\S+\\s+){0,3}?(?=%P%)|\\bbomb(?:ing|ings|ardment|ards|arded)\\b|\\bmissiles?\\s+(?:hit|hits|strike|strikes|struck|fired|launched|attack)|\\b(?:launch(?:es|ed|ing)?|carr(?:y|ies|ied) out|orders?|ordered)\\s+(?:\\S+\\s+){0,3}?(?:strikes?|attacks?|missiles?|invasion|offensive)\\b|\\binva(?:des?|ded|ding|sion of)\\b|\\bdeclare[sd]? war\\b|\\bfrappes?\\s+(?:\\S+\\s+){0,4}?(?:sur|contre|à|au|en)\\b|\\bbombard\\w+|\\battaque\\s+(?:militaire|a[ée]rienne|de missiles?|am[ée]ricaine|russe|chinoise|isra[ée]lienne|iranienne)|\\bd[ée]clare la guerre\\b|\\benvahi(?:t|ssent|e)?\\b","non":"\\b(?:trade war|price war|tariff war|ceasefire|cease-fire|truce|peace (?:deal|talks|plan)|anniversary|movie|film|game|heart attack|shark|panic attack|knife|stabbing|labou?r|unions?|walkout|workers?|nurses|teachers|pilots|dockworkers|strikes? (?:a )?(?:deal|balance|price|agreement|gold|partnership)|tariffs?|duties|nostrada\\w*|prophecy|predict\\w*|simulat\\w*|exercises?|drills?|years? ago|since \\d{4}|cessez-le-feu|tr[êe]ve|gr[èe]ve|crise cardiaque|(?:new|record|all-time|fresh)[ -](?:highs?|lows?|record))\\b|cyber","peut":"\\b(?:could|may|might|would|should|fears? of|threatens? to|threat of|warns? of|plans? to|considers?|considering|weighs?|weighing|mulls|if|ready to|prepares? to|preparing|urges?|calls? for|pourrait|menace de|envisage)\\b","fait":"\\b(?:launched|launches|has struck|struck|killed|kill|kills|hits?|bombed|destroyed|carried out|invaded|under way|underway|a lanc[ée]|ont lanc[ée]|a frapp[ée]|ont frapp[ée])\\b","vieux":"ukrain\\w*|kyiv|kiev|odes+a|kharkiv|zaporizh\\w*|dnipro|russia\\w*|russie|moscow|moscou|crimea|belgorod|kremlin|gaza|hamas|west bank|cisjordanie|rafah|hezbollah|leban\\w*|liban|beirut|beyrouth|houthis?|yemen\\w*|y[ée]men|sanaa|syria\\w*|syrie|damascus|damas|sudan\\w*|soudan|khartoum|darfur|myanmar|birmanie|congo\\w*|somali\\w*|sahel","pays":[["cuba","cuba\\w*|havana|la havane","Cuba"],["iran","iran\\w*|tehran|t[ée]h[ée]ran","l’Iran"],["venezuela","venezuela\\w*|caracas","le Venezuela"],["taiwan","ta[iï]wan\\w*|taipei","Taïwan"],["coree","north korea\\w*|pyongyang|cor[ée]e du nord","la Corée du Nord"],["seoul","south korea\\w*|seoul|s[ée]oul|cor[ée]e du sud","la Corée du Sud"],["chine","chin(?:a|ese|e|ois\\w*)|beijing|p[ée]kin","la Chine"],["japon","japan\\w*|tokyo|japon","le Japon"],["pakistan","pakistan\\w*|islamabad|karachi","le Pakistan"],["inde","india\\w*|new delhi|inde","l’Inde"],["israel","isra[eë]l\\w*|tel aviv|jerusalem|j[ée]rusalem","Israël"],["irak","ira[qk]\\w*|baghdad|bagdad","l’Irak"],["arabie","saudi\\w*|riyadh|arabie saoudite","l’Arabie saoudite"],["golfe","qatar\\w*|doha|emirat\\w*|uae|dubai|abu dhabi|kuwait\\w*|bahrain\\w*|oman\\w*","un pays du Golfe"],["jordanie","jordan(?:ian)?|jordanie","la Jordanie"],["egypte","egypt\\w*|[ée]gypte|cairo","l’Égypte"],["turquie","turkey|turkish|t[üu]rkiye|ankara|turquie","la Turquie"],["otan","nato|otan","un pays de l’OTAN"],["pologne","poland|polish|warsaw|pologne","la Pologne"],["baltes","lithuania\\w*|latvia\\w*|estonia\\w*|baltic|baltes","les pays baltes"],["roumanie","romania\\w*|roumanie|moldova\\w*|moldavie","la Roumanie ou la Moldavie"],["nordiques","finland|finnish|finlande|sweden|norway|denmark|greenland|groenland","un pays nordique"],["france","france|paris","la France"],["allemagne","german\\w*|berlin|allemagne","l’Allemagne"],["royaume","britain|u\\.?k\\.?|london|royaume-uni","le Royaume-Uni"],["mexique","mexic\\w*|mexique","le Mexique"],["colombie","colombia\\w*|colombie|bogota","la Colombie"],["panama","panama\\w*","le Panama"],["nigeria","nigeria\\w*|nig[ée]ria","le Nigeria"],["libye","libya\\w*|libye|tripoli","la Libye"],["afghanistan","afghan\\w*|kabul|kaboul","l’Afghanistan"],["caucase","armenia\\w*|arm[ée]nie|azerbaijan\\w*|azerba[iï]djan","le Caucase"],["philippines","philippin\\w*|manila|manille","les Philippines"],["vietnam","vietnam\\w*|hanoi","le Vietnam"],["asie","thailand|tha[iï]lande|cambodia\\w*|cambodge","la Thaïlande ou le Cambodge"]],"usa":"\\b(?:attacks?|strikes?)\\s+(?:on|against)\\s+(?:the\\s+)?(?:u\\.?s\\.?|united states|america\\w*|washington|pentagon)\\b"}''')
CTOUS = "(?:" + "|".join([CNF["vieux"]] + [x[1] for x in CNF["pays"]]) + r")\b"
CATT, CNON, CPEUT, CFAIT, CVIEUX, CUSA = (re.compile(x, re.I) for x in (CNF["att"].replace("%P%", CTOUS), CNF["non"], CNF["peut"], CNF["fait"], r"\b(?:" + CNF["vieux"] + r")\b", CNF["usa"]))
CPAYS = [(k, re.compile(r"\b(?:" + x + r")\b", re.I)) for k, x, _ in CNF["pays"]]; CNOM = dict([(k, n) for k, _, n in CNF["pays"]] + [("usa", "les États-Unis")]); EXAG = re.compile(r"^(?:rt )?.{0,12}\b(?:opinion|podcast|interview|watch|thread)\b", re.I)
def cible(t):
    """None : pas une attaque ; "" : une guerre déjà installée ; sinon la clé du pays attaqué"""
    m = CATT.search(t)
    if not m or CNON.search(t) or CPEUT.search(t) and not CFAIT.search(t): return None
    def ou(x):
        L = [(q.start(), k) for k, r in CPAYS for q in [r.search(x)] if q] + [(q.start(), "") for q in [CVIEUX.search(x)] if q]
        return min(L)[1] if L else None
    if CUSA.search(t): return "usa"
    a = ou(t[m.start():]); return a if a is not None else ou(t[:m.start()])
def guerre(E, F, bouge):
    t, G, L, M = now(), {}, [], E.setdefault("cnf", {})
    for x in titres(F, 24):
        c = cible(x["en"])
        if c is None: continue
        L.append(x)
        if EXAG.search(x["en"]): continue
        g = G.setdefault(c, {"S": {}, "t0": x["t"]}); g["t0"] = min(g["t0"], x["t"]); g["S"].setdefault(x["h"].lower(), x)
    for k in [k for k, z in M.items() if t - z.get("v", 0) > 5 * J]: del M[k]
    dit = lambda x: re.sub(r"https?://\S+", "", x["fr"] if x["fr"] and x["fr"] != x["en"] else x["en"]).strip(); ti, V, best = [], set(), None
    for x in L:
        k = re.sub(r"\W+", "", x["en"].lower())[:40]
        if k in V or x["h"].lower() in V: continue
        V |= {k, x["h"].lower()}; ti.append({"t": x["t"], "h": x["h"][:28], "x": dit(x)[:150]})
    for c, g in G.items():
        A = [x for x in g["S"].values() if c or t - x["t"] < 6 * H]; n = len(A)
        ag = any(AGC.search(x["h"]) or AGC.search(x["en"][:60]) for x in A)
        if not (n >= 3 or n >= 2 and ag): continue
        if c:
            z = M.setdefault(c, {"t": g["t0"]}); z["v"] = t; t0 = z["t"] = min(z["t"], g["t0"])
            if bouge:
                if t - t0 > 12 * H:
                    if t - z.get("r", 0) >= 24 * H: z["r"] = t
                    t0 = z["r"]
            elif t - t0 > 24 * H: continue
        elif not bouge: continue
        else: t0 = min(x["t"] for x in A)
        if not best or (bool(c), n) > best[0]: best = ((bool(c), n), c, A, t0, 3 if bouge and (c or n >= 3 and ag) else 2)
    if not best:
        g = presse(F, "guerre", 6) if bouge else {"n": 0}
        return dict(g if g["n"] and g.get("s", 0) >= 2 else {"n": 0, "c": "rien de nouveau" if L else ""}, ti=ti[:3])
    (_, n), c, A, t0, niv = best; x = A[0]
    r = {"n": niv, "ti": ti[:3], "a": al(f"g{c or 'x'}{t0 // (3 * J)}{'r' if bouge else ''}", t0, f"Attaque militaire contre {CNOM[c]}" if c else "Un conflit secoue les marchés", dit(x)[:240], [("Preuve", f"{n} médias"), ("Marchés", "ils réagissent" if bouge else "calmes")], x["u"])}
    if not bouge: r["a"]["p"] = "Les marchés sont calmes pour l’instant. Un conflit qui s’étend peut les faire chuter d’un coup."
    return r
def monde(E, R, F):
    if not F or now() - iso(F["generated"]) > 3 * H: raise ValueError("nouvelles trop vieilles")
    R["interdit"] = presse(F, "interdit", 24); fed = presse(F, "fed", 12)
    try:   # le site officiel : un communiqué de politique monétaire un jour sans réunion prévue
        prev = {str(e.get("when"))[:10] for e in F.get("fed") or [] if "FOMC" in str(e.get("type"))}
        for it in re.findall(r"<item>(.*?)</item>", lire("https://www.federalreserve.gov/feeds/press_monetary.xml"), re.S)[:6]:
            ti = (re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", it, re.S) or [None, ""])[1]; t = date_((re.search(r"<pubDate>(.*?)</pubDate>", it) or [None, ""])[1])
            if t and now() - t < J and re.search(r"FOMC statement|unscheduled|emergency", ti, re.I) and dt.datetime.fromtimestamp(t / 1000, UTC).strftime("%Y-%m-%d") not in prev and (prev or E.get("fomc")) and dt.datetime.fromtimestamp(t / 1000, UTC).strftime("%Y-%m-%d") not in (E.get("fomc") or []): fed = {"n": 3, "a": al("fed" + str(t), t, "La Fed agit en urgence", "Un communiqué officiel vient de paraître hors du calendrier prévu.", [("Preuve", "site officiel de la Fed")], (re.search(r"<link>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</link>", it) or [None, None])[1])}
        E["fomc"] = sorted(set(E.get("fomc") or []) | prev)[-24:]
    except Exception as e: print("fed", type(e).__name__)
    R["fed"] = fed; M = E.get("mv") or {}; bouge = any(M.get(k) and (M[k][j] <= s if s < 0 else M[k][j] >= s) for k, j, s in (("sp", 0, -1), ("sp", 1, -1.8), ("petrole", 0, 3), ("or", 0, 1.2)))
    R["guerre"] = guerre(E, F, bouge)
    L = [dict(t=date_(x.get("t")), h=str(x.get("src") or "presse"), u=x.get("url")) for x in F.get("kidnap_fr") or [] if ENL.search(str(x.get("title"))) and not SUITE.search(str(x.get("title")))]; L = sorted((x for x in L if x["t"] and now() - x["t"] < 48 * H), key=lambda x: -x["t"]); S = {x["h"].lower() for x in L}
    R["enlev"] = {"n": 3 if len(S) > 1 else 2, "a": al(f"e{min(x['t'] for x in L) // J}", min(x["t"] for x in L), "Nouvel enlèvement en France", "La presse signale une personne enlevée ou séquestrée à cause de ses cryptos.", [("Preuve", f"{len(S)} médias" if len(S) > 1 else L[0]["h"][:28]), ("Bon réflexe", "ne montrer aucun montant en ligne"), ("En cas de danger", "appeler le 17")], L[0]["u"])} if L else {"n": 0}


# ---------- 24 : les pannes d'Internet ----------
GRANDES = re.compile(r"\b(us-east-1|us-east-2|us-west-2|eu-west-1|eu-west-2|eu-central-1|ap-northeast-1|ap-southeast-1|global)\b")   # régions d'Amazon où tournent les plateformes et les grands sites
def recent(x, E, *cles):
    """une panne commencée depuis moins de 24 h ; sans date lisible, on compte depuis la première fois qu'on la voit. Une page d'état peut garder un incident local ouvert pendant des mois."""
    k = str(x.get("arn") or x.get("id") or x.get("summary"))[-80:]; V = E.setdefault("vues", {}); V.setdefault(k, now())
    if len(V) > 60: E["vues"] = V = dict(sorted(V.items(), key=lambda z: -z[1])[:40])
    D = [V.get(k, now())]
    for c in cles:
        v = x.get(c); t = nb(v) * (1000 if nb(v) < 1e11 else 1) if nb(v) > 1e9 else iso(v) if isinstance(v, str) and re.match(r"\d{4}-\d\d-\d\dT", v) else 0
        if t: D.append(t)
    return now() - min(D) < 24 * H


def internet(E, R):
    P = []; ok = 0
    try:
        i = (lj("https://www.cloudflarestatus.com/api/v2/status.json").get("status") or {}).get("indicator"); ok += 1
        if i in ("major", "critical"): P.append(("Cloudflare", 3 if i == "critical" else 2, "https://www.cloudflarestatus.com"))
    except Exception as e: print("cloudflare", type(e).__name__)
    try:
        L = [x for x in lj("https://status.cloud.google.com/incidents.json") if not x.get("end") and x.get("status_impact") == "SERVICE_OUTAGE" and recent(x, E, "begin")]; ok += 1
        if L: P.append(("Google Cloud", 3 if len(L[0].get("affected_products") or []) > 8 else 2, "https://status.cloud.google.com"))
    except Exception as e: print("google", type(e).__name__)
    try:
        b = lire("https://health.aws.amazon.com/public/currentevents", brut=True); j = json.loads(b.decode("utf-16" if b[:2] in (b"\xfe\xff", b"\xff\xfe") else "utf-8")); ok += 1
        L = [x for x in j if str(x.get("status")) == "3" and GRANDES.search(" ".join(str(x.get(c) or "") for c in ("arn", "service", "region_name", "region"))) and recent(x, E, "date", "start_time")]
        if L: P.append(("Amazon", 3 if any(len(x.get("impacted_service_list") or x.get("impacted_services") or []) > 15 for x in L) else 2, "https://health.aws.amazon.com/health/status"))
    except Exception as e: print("aws", type(e).__name__)
    if ok < 2: raise ValueError("pages d'état illisibles")
    if not P: E["pan"] = 0; R["net"] = {"n": 0, "vu": f"{ok} pages d’état"}; return
    E["pan"] = E.get("pan") or now(); R["net"] = {"n": 3 if len(P) > 1 or P[0][1] > 2 else 2, "a": al(f"net{E['pan'] // H}", max(E["pan"], now() - 3 * H), "Panne géante chez " + " et ".join(p[0] for p in P), "La page d’état officielle annonce une grosse panne : des plateformes peuvent être inaccessibles.", [("Preuve", "page d’état officielle")], P[0][2])}


# ---------- notifications : grave toujours ; à surveiller seulement pour Trump et la Fondation Ethereum, demandés par le propriétaire du dashboard ; jamais de prix ----------
def cache(p, t=None):
    """anti-spoil de l'appareil : de 17 h à 8 h et tout le week-end, sauf réglage contraire. Pendant ce temps, le texte ne dit rien."""
    c = p.get("spo") if isinstance(p.get("spo"), dict) else {}
    try:
        from zoneinfo import ZoneInfo
        d = t or dt.datetime.now(ZoneInfo("Europe/Paris")); a, b = int(c.get("from", 17)), int(c.get("to", 8)); h = d.hour
    except Exception: return True
    return (c.get("we", True) is not False and d.weekday() > 4) or (c.get("auto", True) is not False and ((h >= a or h < b) if a > b else a <= h < b))


def notifie(R, E):
    dit = E.setdefault("dit", {}); neuf = [i for i, r in R.items() if r.get("a") and r.get("n", 0) >= (2 if i in ("trump", "ethf") else 3) and dit.get(i) != r["a"]["id"]]
    for i in neuf: dit[i] = R[i]["a"]["id"]
    premier = not E.get("init"); E["init"] = 1; priv = os.environ.get("VAPID_PRIVATE", "").strip()
    if premier or not neuf or not priv: print("notifications :", len(neuf), "nouvelle(s)", "(premier passage : rien envoyé)" if premier else "" if priv else "(pas de clé)"); return
    from pywebpush import webpush; import notify
    for s in notify.sb("push_subs?select=endpoint,sub,prefs") or []:
        p = s.get("prefs") or {}
        if not p.get("on") or not p.get("danger", True): continue
        muet = cache(p)
        for i in neuf[:4]:
            if R[i]["n"] < 3 and notify.quiet(p, notify.paris_hour()): continue
            a = {"t": "Une alerte attend dans l’onglet Danger", "q": "Texte masqué par l’anti-spoil."} if muet else R[i]["a"]
            try: webpush(subscription_info=s["sub"], data=json.dumps({"title": notify.nonum(a["t"]), "body": notify.nonum(a["q"])[:200], "tag": "danger" if muet else "danger-" + i, "url": "/"}), vapid_private_key=priv, vapid_claims={"sub": "mailto:collecteur@users.noreply.github.com"}, ttl=4 * 3600)
            except Exception as e: print("notification", type(e).__name__)
            if muet: break


# 2 janv. 2027 : un passage sur vingt restait bloqué onze minutes, puis était abandonné : une source envoyait sa réponse au compte-gouttes, et la limite de « urlopen » ne compte que le silence.
# Chaque source a maintenant une durée totale ; passé ce délai, elle est notée en panne et le passage continue.
LIM, TOUT = int(os.environ.get("CRISE_LIM", "150")), int(os.environ.get("CRISE_TOUT", "480"))
def trop_long(*_): raise TimeoutError("trop lent")


def main():
    os.makedirs(OUT, exist_ok=True); p = lambda f: os.path.join(OUT, f); lit = lambda f: json.load(open(p(f), encoding="utf-8")) if os.path.exists(p(f)) else {}
    try: E, V = lit("etat.json"), (lit("crise.json").get("by") or {})
    except Exception: E, V = {}, {}
    R = {}; err = {}; F = {}
    try: F = json.load(open("data/feed.json", encoding="utf-8"))
    except Exception as e: err["feed"] = type(e).__name__
    eth = 0
    try: eth = nb(hl({"type": "allMids"}).get("ETH"))
    except Exception: pass
    debut = time.monotonic(); signal.signal(signal.SIGALRM, trop_long)
    for nom, f in (("hl", lambda: hyper(E, R)), *((i, (lambda i=i: krach(i, E, R))) for i in KR), ("satoshi", lambda: bitcoin(E, R)), ("etats", lambda: etats(E, R)), ("trump", lambda: portefeuilles("trump", R, eth)), ("ethf", lambda: portefeuilles("ethf", R, eth)), ("saylor", lambda: saylor(E, R)), ("etf", lambda: etf(E, R)), ("cex", lambda: cex(E, R)),
                   ("winter", lambda: wintermute(E, R)), ("quant", lambda: quantique(E, R)), ("hack", lambda: piratages(E, R)), ("stable", lambda: stables(E, R)), ("reseau", lambda: reseau(E, R)), ("monde", lambda: monde(E, R, F)), ("faillite", lambda: faillites(E, R, F)), ("net", lambda: internet(E, R))):
        if E.setdefault("att", {}).get(nom, 0) > now(): err[nom] = "site qui refuse, nouvel essai plus tard"; continue
        if time.monotonic() - debut > TOUT: err[nom] = "pas eu le temps, au prochain passage"; print("pas eu le temps :", nom); continue
        t1 = time.monotonic()
        try:
            signal.setitimer(signal.ITIMER_REAL, LIM, 5)   # puis toutes les 5 s : une partie qui avale l'erreur est arrêtée à l'attente suivante
            f(); signal.setitimer(signal.ITIMER_REAL, 0); E["att"].pop(nom, None)
        except Exception as e:
            signal.setitimer(signal.ITIMER_REAL, 0); err[nom] = f"{type(e).__name__} {str(e)[:80]}"; print("en panne :", nom, err[nom])
            if "403" in err[nom]: E["att"][nom] = now() + 6 * 60 * MIN   # un site qui refuse nos passages n'est pas relancé tous les quarts d'heure
        finally: signal.setitimer(signal.ITIMER_REAL, 0)
        if time.monotonic() - t1 > 20: print("lent :", nom, round(time.monotonic() - t1), "s")
    t = now(); by = {i: x for i, x in V.items() if t - x.get("at", 0) < 7 * J}   # une source muette garde sa dernière date : la page la dira « pas vérifiée »
    for i, r in R.items(): by[i] = {"at": r.get("at", t), "n": r.get("n", 0), **{k: r[k] for k in ("c", "vu", "a", "ti") if r.get(k)}}
    try: notifie(R, E)
    except Exception as e: print("notifications en panne :", type(e).__name__)
    for f, d in (("crise.json", {"v": 1, "at": t, "by": by, "err": err}), ("etat.json", E)):
        with open(p(f) + ".tmp", "w", encoding="utf-8") as h: json.dump(d, h, ensure_ascii=False, separators=(",", ":"))
        os.replace(p(f) + ".tmp", p(f))
    print(len(R), "écrans sur 24 ;", len(err), "source(s) en panne", list(err))


if __name__ == "__main__":
    main()
