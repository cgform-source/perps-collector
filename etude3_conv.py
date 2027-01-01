# bougies publiques de 5 minutes (fichiers feather) vers un format simple que node lit   python3 conv.py <dossier feather> <sortie> <actifs à écrire, séparés par des virgules ; vide = tous>
# closes.f32 : les clôtures de tous les actifs sur la même grille ; vol.f32 : volume de chaque bougie rapporté à son habitude, en moyenne sur les actifs ; <nom>.bin : les bougies d'un actif
import pandas as pd, numpy as np, json, sys, os
D, S = sys.argv[1], sys.argv[2]; AC = set(filter(None, (sys.argv[3] if len(sys.argv) > 3 else '').split(','))); os.makedirs(S, exist_ok=True)
M = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'etude3_noms.json'))); N = sorted(M); t0 = int(pd.Timestamp('2024-01-01', tz='UTC').timestamp() // 300); t1 = int(pd.Timestamp('2026-12-02 12:00', tz='UTC').timestamp() // 300); G = t1 - t0
C = np.full((len(N), G), np.nan, np.float32); VS = np.zeros(G); VN = np.zeros(G)
for i, n in enumerate(N):
    d = pd.read_feather(f'{D}/{M[n]}_USDT_USDT-5m-futures.feather'); d = d.drop_duplicates('date').sort_values('date'); k = (d.date.astype('int64').to_numpy() // (10 ** 9 if str(d.date.dtype).startswith('datetime64[ns') else 10 ** 6 if 'us' in str(d.date.dtype) else 10 ** 3) // 300) - t0
    ok = (k >= 0) & (k < G) & (d.close.to_numpy() > 0); d = d[ok]; k = k[ok]; C[i, k] = d.close.to_numpy(np.float32); v = (d.volume * d.close).to_numpy(); m = pd.Series(v).rolling(288, min_periods=50).median().shift(1).to_numpy(); r = np.clip(v / np.maximum(m, 1e-9), 0, 20); g = ~np.isnan(r) & (m > 0); VS[k[g]] += r[g]; VN[k[g]] += 1
    if AC and n not in AC: continue
    F = [[], []]
    for z in ('1h', '8h'):
        f = f'{D}/{M[n]}_USDT_USDT-{z}-funding_rate.feather'
        if not os.path.exists(f): continue
        q = pd.read_feather(f); c = 'funding_rate' if 'funding_rate' in q else 'open'; tt = q.date.astype('int64').to_numpy() // (10 ** 9 if str(q.date.dtype).startswith('datetime64[ns') else 10 ** 6 if 'us' in str(q.date.dtype) else 10 ** 3) // 60
        for a, b in zip(tt, q[c]):
            if b == b and b != 0: F[0].append(int(a)); F[1].append(float(b))
    if F[0]: o = np.argsort(F[0], kind='stable'); a = np.array(F[0])[o]; b = np.array(F[1])[o]; u = np.concatenate([[True], np.diff(a) > 30]); F = [a[u].tolist(), b[u].tolist()]
    h = json.dumps(dict(nom=n, n=int(len(k)), fu=F)).encode() + b'\n'
    with open(f'{S}/{n}.bin', 'wb') as f: f.write(len(h).to_bytes(4, 'little')); f.write(h); f.write(((k + t0) * 5).astype('<i4').tobytes()); [f.write(d[c].to_numpy('<f8').tobytes()) for c in ('open', 'high', 'low', 'close')]; f.write(v.astype('<f8').tobytes())
C.astype('<f4').tofile(f'{S}/closes.f32'); (VS / np.maximum(VN, 1)).astype('<f4').tofile(f'{S}/vol.f32'); json.dump(dict(noms=N, g=G, t0=t0 * 5), open(f'{S}/tete.json', 'w')); print(len(N), 'actifs', G, 'bougies', round(float(np.isfinite(C).sum()) / 1e6, 1), 'millions')
