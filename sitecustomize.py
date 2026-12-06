"""Chargé tout seul par Python quand PYTHONPATH pointe sur la racine du dépôt : active jsonsain partout."""
try:
    import jsonsain  # noqa: F401
except Exception:
    pass
