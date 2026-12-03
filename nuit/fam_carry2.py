import json, numpy as np
exec(open("fam_carry.py").read().split("for nm, U in")[0])
MAJ = [m for m in ("BTC", "ETH", "SOL", "HYPE") if m in FD]
for k in (1, 2):
    for h in (14, 28):
        record("H5 portage couvert, grandes cryptos seulement (BTC ETH SOL HYPE) : %d au funding le plus haut, %d j" % (k, h), {"k": k, "h": h}, fwd(MAJ, k, h))
for m in MAJ:
    for h in (28,):
        record("H6 portage couvert permanent %s, cycles de %d j" % (m, h), {"m": m, "h": h}, fwd([m], 1, h, minf=-1))
