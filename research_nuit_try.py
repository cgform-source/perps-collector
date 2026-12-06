"""Essai ponctuel de nuit.py (écrit dans research/ au lieu de data/)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import os, nuit
nuit.PATH = os.path.join("research", "nuit_try.json")
nuit.main()
