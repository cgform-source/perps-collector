# ne garde que certains événements d'un résultat d'étude (pour publier moins lourd)   python3 etude3_garde.py <dossier> <sortie> <types ex. 3,6> [motif ex. va_|vt_]
import sys, glob, gzip, json, os, re, numpy as np
D, S, TY = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(',')]; MO = re.compile(sys.argv[4] if len(sys.argv) > 4 else '.'); os.makedirs(S, exist_ok=True); tot = 0
for f in sorted(glob.glob(D + '/**/*.bin.gz', recursive=True)):
    n = os.path.basename(f)
    if not MO.match(n): continue
    b = gzip.open(f, 'rb').read(); i = b.index(b'\n'); h = json.loads(b[:i]); k = h['n']; o = i + 1; nc = len(h['col']); t = np.frombuffer(b, '<i4', k, o); a = np.frombuffer(b, '<i2', k, o + 4 * k); x = np.frombuffer(b, '<i2', k * nc, o + 6 * k).reshape(k, nc); m = np.isin(np.round(x[:, 0] / 100).astype(int), TY); h['n'] = int(m.sum()); tot += h['n']
    with gzip.open(f'{S}/{n}', 'wb', 9) as g: g.write(json.dumps(h).encode() + b'\n'); g.write(t[m].tobytes()); g.write(a[m].tobytes()); g.write(x[m].tobytes())
print(tot, 'événements gardés')
