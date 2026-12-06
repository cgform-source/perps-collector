"""JSON sans demi-emoji. Importé en tête de chaque script, et chargé tout seul au démarrage de Python
par sitecustomize.py (les tâches GitHub mettent PYTHONPATH sur la racine du dépôt).

Pourquoi : un texte coupé au milieu d'un emoji laisse un « demi-caractère » (surrogate isolé). Python sait le
lire dans un JSON mais refuse de l'écrire en UTF-8 : le 5 déc. 2026, un seul tweet coupé ainsi a fait planter
l'écriture de feed.json à chaque passage pendant 17 heures.

Ici, tout JSON lu ou écrit par n'importe quel script est débarrassé de ces demi-caractères (remplacés par « � »).
Rien d'autre ne change : mêmes fonctions, mêmes arguments, mêmes résultats pour des données saines."""
try:
    import json as _json

    if not getattr(_json, "_sans_demi_emoji", False):
        _loads0, _dumps0 = _json.loads, _json.dumps

        def _fix(s):
            try:
                s.encode("utf-8")
                return s
            except UnicodeEncodeError:
                # recolle les paires valides restées en deux morceaux, remplace les morceaux isolés
                return s.encode("utf-16", "surrogatepass").decode("utf-16", "replace")

        def _walk(o):
            if isinstance(o, str):
                return _fix(o)
            if isinstance(o, dict):
                return {(_fix(k) if isinstance(k, str) else k): _walk(v) for k, v in o.items()}
            if isinstance(o, (list, tuple)):
                return [_walk(v) for v in o]
            return o

        def loads(s, *a, **k):
            r = _loads0(s, *a, **k)
            try:
                t = s if isinstance(s, str) else bytes(s).decode("utf-8", "ignore")
                if "\\ud" in t or "\\uD" in t:   # un demi-caractère ne peut venir que d'un échappement \uD8xx…\uDFxx
                    return _walk(r)
            except Exception:
                pass
            return r

        def dumps(obj, *a, **k):
            try:
                return _dumps0(_walk(obj), *a, **k)
            except RecursionError:
                return _dumps0(obj, *a, **k)

        def dump(obj, fp, *a, **k):
            fp.write(dumps(obj, *a, **k))   # tout d'un coup : jamais de fichier écrit à moitié

        _json.loads, _json.dumps, _json.dump = loads, dumps, dump
        _json._sans_demi_emoji = True
except Exception:   # ne jamais empêcher Python de démarrer
    pass
