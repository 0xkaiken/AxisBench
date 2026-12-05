"""MaterialScope web authentication (PR-26).

Google OIDC login -> first-party signed session cookie -> request-scoped
principal propagation into the co-located FastAPI backend.
"""
