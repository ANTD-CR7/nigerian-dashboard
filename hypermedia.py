# NPEDATA - HATEOAS hypermedia helpers (Richardson Maturity Model Level 3).
#
# Audit #78: extracted out of main.py as part of shrinking that file.
# Pure functions over `request`/`app.routes` with no reference to any
# monkeypatched global (supabase, fetch, rate-limit state, etc.), so this
# move changes zero test behavior -- main.py imports these back and the
# single caller of _registered_api_v1_paths passes its own `app` in
# explicitly (kept as a parameter rather than importing the FastAPI `app`
# instance here, which would create a circular import with main.py).
#
# Every JSON response from main.py carries a `_links` block describing the
# available next actions, so a client can navigate the whole API from the
# root without hardcoding any URL but the base.

from fastapi import Request
from fastapi.routing import APIRoute

API_LINKS = {
    "summary": "/api/v1/summary",
    "gdp": "/api/v1/gdp",
    "inflation": "/api/v1/inflation",
    "exchange_rate": "/api/v1/exchange-rate",
    "interest_rate": "/api/v1/interest-rate",
    "fx_reserves": "/api/v1/fx-reserves",
    "currency_circulation": "/api/v1/currency-circulation",
    "nfem": "/api/v1/nfem",
    "multicurrency": "/api/v1/multicurrency",
    "gdp_sectors": "/api/v1/gdp-sectors",
    "gdp_current_prices": "/api/v1/gdp-current-prices",
    "gdp_real": "/api/v1/gdp-real",
    "cbn_balance_sheet": "/api/v1/cbn-balance-sheet",
    "analytics": "/api/v1/analytics",
    "leadlag": "/api/v1/leadlag?x=exchange_rate&y=inflation",
    "coverage": "/api/v1/coverage",
    "reconcile_index": "/api/v1/reconcile",
}


def _base_url(request: Request) -> str:
    """The request's own base URL, with the scheme corrected for display.

    Render terminates TLS at its own edge and forwards to this app over
    plain HTTP, so request.base_url's scheme would show "http://" unless
    something restores "https://". That used to be uvicorn's own
    --proxy-headers/--forwarded-allow-ips="*" (trusting X-Forwarded-Proto
    at the ASGI layer) -- but that flag ALSO rewrites request.client.host
    from the same trust, which the rate limiter then used as a per-IP key.
    Render appends to (doesn't replace) a client-supplied X-Forwarded-For,
    and MDN's own guidance is that no part of that header is trustworthy
    for security purposes without a verified, fixed hop count -- which
    Render doesn't document. So the two concerns are split instead: this
    reads X-Forwarded-Proto directly, for display only, and nothing in
    this codebase trusts it (or X-Forwarded-For) for identity or access
    control.
    """
    base = str(request.base_url).rstrip("/")
    if request.headers.get("x-forwarded-proto", "").lower() == "https" and base.startswith("http://"):
        base = "https://" + base[len("http://"):]
    return base


def _link(request: Request, path: str) -> dict:
    return {"href": _base_url(request) + path}


def hypermedia(request: Request, self_path: str, related=None, indicator: str = None, extra: dict = None) -> dict:
    """Build a `_links` block: self + index + docs, plus any related
    collection endpoints, plus per-indicator next actions (analytics/export)."""
    out = {"self": _link(request, self_path)}
    if self_path != "/":
        out["index"] = _link(request, "/")
    out["docs"] = _link(request, "/docs")
    if indicator:
        out["analytics"] = _link(request, f"/api/v1/analytics/{indicator}")
        out["export_csv"] = _link(request, f"/api/v1/export/{indicator}")
    for name in (related or []):
        out[name] = _link(request, API_LINKS[name])
    for rel, path in (extra or {}).items():
        out[rel] = _link(request, path)
    return out


def _registered_api_v1_paths(app) -> list[str]:
    """Derived from the actual registered routes (audit #50): a hand-
    maintained literal here drifted out of sync with reality three ways at
    once (root said 17, docs said 15, there were really 28 routes/26 unique
    paths) and nothing caught it. This can't drift -- it IS the routes."""
    return sorted({r.path for r in app.routes if isinstance(r, APIRoute) and r.path.startswith("/api/v1")})
