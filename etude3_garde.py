# ne garde que certains événements d'un résultat d'étude (pour publier moins lourd)   python3 etude3_garde.py <dossier> <sortie> <types ex. 3,6> [motif ex. va_|vt_] [filtre ex. rz3,rz12:1.5]
import sys, glob, gzip, json, os, re, numpy as np
D, S, TY = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(',')]; MO = re.compile(sys.argv[4] if len(sys.argv) > 4 else '.'); FI = sys.argv[5] if len(sys.argv) > 5 else ''; os.makedirs(S, exist_ok=True); tot = 0
for f in sorted(glob.glob(D + '/**/*.bin.gz', recursive=True)):
    n = os.path.basename(f)
    if not MO.match(n): continue
    b = gzip.open(f, 'rb').read(); i = b.index(b'\n'); h = json.loads(b[:i]); k = h['n']; o = i + 1; nc = len(h['col']); t = np.frombuffer(b, '<i4', k, o); a = np.frombuffer(b, '<i2', k, o + 4 * k); x = np.frombuffer(b, '<i2', k * nc, o + 6 * k).reshape(k, nc); m = np.isin(np.round(x[:, 0] / 100).astype(int), TY);
    if FI:  # filtre facultatif « colonne,colonne:seuil » : au moins une des colonnes dépasse le seuil en valeur absolue
        q, z = FI.split(':'); y = np.abs(x[:, [h['col'].index(c) for c in q.split(',')]].astype(np.int32)); m = m & ((y >= float(z) * 100) & (y < 32768)).any(1)
    h['n'] = int(m.sum()); tot += h['n']
    with gzip.open(f'{S}/{n}', 'wb', 9) as g: g.write(json.dumps(h).encode() + b'\n'); g.write(t[m].tobytes()); g.write(a[m].tobytes()); g.write(x[m].tobytes())
print(tot, 'événements gardés')
