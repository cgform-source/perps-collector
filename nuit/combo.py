import json
exec(open("finals.py").read().split("OUT = []")[0])
lab.PER = P_STK
T = []
for s in H3:
    T += g3(s, S[s]) + g4(s, S[s])
Tf = [t for t in T if lab.per_of(t[1]) == "final"]
out = {"combo_F3b_F4_final": portfolio(Tf), "combo_levier2": portfolio(Tf, lev=2.0), "combo_toutes": portfolio(T), "combo_10places": portfolio(Tf, slots=10, lev=2.0)}
print(json.dumps(out, indent=1)); json.dump(out, open("res_combo.json", "w"))
