import numpy as np, lab
rng = np.random.default_rng(0)
def fake(plant):
    S = {}
    days = np.arange(int((2005 - 1970) * 365.25), int((2026.9 - 1970) * 365.25))
    days = days[(days + 4) % 7 < 5]
    for k in range(120):
        r = rng.normal(0.0003, 0.02, len(days))
        if plant:
            for i in range(1, len(r)):
                if r[i - 1] < -0.03: r[i] += 0.006
        c = 100 * np.exp(np.cumsum(r)); o = c * np.exp(rng.normal(0, .004, len(c)))
        h = np.maximum(o, c) * (1 + abs(rng.normal(0, .006, len(c)))); l = np.minimum(o, c) * (1 - abs(rng.normal(0, .006, len(c))))
        S["F%d" % k] = {"d": days, "o": o, "h": h, "l": l, "c": c, "v": np.ones(len(c))}
        x = S["F%d" % k]; pc = np.r_[c[0], c[:-1]]; tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
        atr = np.convolve(tr, np.ones(14) / 14, "full")[:len(tr)]; atr[:14] = np.nan; x["atrc"] = atr; x["atr"] = np.r_[np.nan, atr[:-1]]; x["ret"] = np.r_[np.nan, c[1:] / c[:-1] - 1]
    return S
lab.REG = "/tmp/verif.jsonl"
S = fake(True)
T = []
for s, x in S.items():
    idx = np.where(x["ret"] < -0.03)[0]; T += lab.trades_from(S, s, idx, 1, "c", 1, "c")
r = lab.evaluate("règle cachée", "verif", {}, T, S, final=True); print(lab.short(r))
S = fake(False); n_ok = 0; N = 60
for k in range(N):
    T = []
    for s, x in S.items():
        idx = np.where(rng.random(len(x["c"])) < 0.03)[0]; T += lab.trades_from(S, s, idx, int(rng.choice([1, -1])), "c", int(rng.choice([1, 3, 5])), "c")
    r = lab.evaluate("hasard %d" % k, "verif", {}, T, S)
    n_ok += r["appr"]["ok"] and r["valid"]["ok"]
    if k < 3: print(lab.short(r))
print("hasard pur : passent les deux périodes", n_ok, "sur", N)
