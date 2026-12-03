"""Lot 5 bis : portage du funding couvert (short du perp + achat du même actif ailleurs : spot Hyperliquid, action tokenisée).
On mesure seulement la part funding encaissée après sélection, moins les coûts des 4 ordres. Règle écrite avant."""
import json, gzip, glob, numpy as np, datetime as dt
import lab
exec(open("fam_hl.py").read().split("# H0")[0])
CYCLE_COST = 2 * (0.0007 + 0.0002) + 2 * lab.FEE_MKT      # achat/vente de la couverture (0,07 % + glissement) + ouverture/fermeture du short perp
def fwd(univ, k, h, minf=0.0):
    rows = []
    alld = sorted({d for m in univ for d in FD[m]})
    for d in alld[10::h]:
        cand = []
        for m in univ:
            if d - 8 not in FD[m] or d + h not in FD[m]:
                continue
            f7 = sum(FD[m].get(d - j, 0) for j in range(1, 8))
            if f7 > minf:
                cand.append((f7, m))
        if len(cand) < k:
            continue
        cand.sort()
        got = [sum(FD[m].get(d + j, 0) for j in range(0, h)) for _, m in cand[-k:]]
        rows.append((d, float(np.mean(got)) - CYCLE_COST, float(np.mean(got))))
    return rows
H3 = [m for m in FD if m.startswith("xyz:")]
CR = [m for m in FD if not m.startswith("xyz:")]
for nm, U in (("HIP-3", H3), ("crypto", CR)):
    for k in (1, 3, 5):
        for h in (7, 14, 28):
            record("H4 portage couvert : %d marché(s) au funding le plus haut, %d j · %s" % (k, h, nm), {"k": k, "h": h}, fwd(U, k, h))
json.dump(REG, open("/home/claude/rs/res_fam_carry.json", "w"), ensure_ascii=False)
print("essais", len(REG), "passent", sum(1 for r in REG if r["appr"].get("ok") and r["valid"].get("ok")))
