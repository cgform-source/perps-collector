"""Essai ponctuel de dosrond.py (écrit dans research/ au lieu de data/)."""
try:
    import jsonsain  # JSON sans demi-emoji : un texte coupé au milieu d'un emoji ne fait plus planter l'écriture
except Exception:
    pass
import os, dosrond
dosrond.PATH = os.path.join("research", "dosrond_try.json")
dosrond.main()
