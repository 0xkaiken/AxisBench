from __future__ import annotations

import ast
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def _repo_text(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def _uvicorn_run_kwargs() -> dict[str, str | int | None]:
    """Extract the keyword arguments of the ``uvicorn.run(...)`` call in the
    combined Dash server entrypoint. Non-literal arguments (e.g. ``args.host``)
    evaluate to None — the contract only pins literal choices like ``http``."""
    tree = ast.parse(_repo_text("dash_app/server.py"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "run"
            and isinstance(func.value, ast.Name)
            and func.value.id == "uvicorn"
        ):
            kwargs: dict[str, str | int | None] = {}
            for kw in node.keywords:
                if kw.arg is None:
                    continue
                try:
                    kwargs[kw.arg] = ast.literal_eval(kw.value)
                except ValueError:
                    kwargs[kw.arg] = None
            return kwargs
    raise AssertionError("dash_app/server.py does not call uvicorn.run(...)")


def test_combined_server_pins_h11_http_parser():
    """The deployed server must pin uvicorn's HTTP parser to h11.

    requirements.txt depends on plain ``uvicorn`` (no [standard] extra), so
    httptools only ever reaches container images transitively. With
    ``http="auto"`` uvicorn silently selects the httptools parser whenever it
    is importable, and current uvicorn/httptools releases reject valid
    proxy-generated request shapes (e.g. absolute-form targets) with
    ``400 Invalid HTTP request received.`` where h11 accepts them — on Vercel
    that 400s every POST /_dash-update-component and the Dash shell never
    populates. h11 is uvicorn's own hard dependency and accepts those shapes.
    """
    kwargs = _uvicorn_run_kwargs()
    assert kwargs.get("http") == "h11"


def test_combined_server_does_not_trust_forwarded_headers():
    """X-Forwarded-* from arbitrary clients must not rewrite request URLs —
    production OAuth origins come from MATERIALSCOPE_BASE_URL regardless."""
    kwargs = _uvicorn_run_kwargs()
    assert kwargs.get("proxy_headers") is False


def test_standalone_backend_refuses_production_env(monkeypatch):
    """`python -m backend.main` bypasses auth + the persistence contract —
    it must refuse to serve under a production environment marker."""
    import pytest

    import backend.main as backend_main

    monkeypatch.setenv("MATERIALSCOPE_ENV", "production")
    with pytest.raises(SystemExit):
        backend_main.main()


def test_production_startup_contract_enforced_in_code():
    """The doc's startup contract must be real, not prose: each listed
    failure mode must raise at config load / app construction."""
    import pytest

    from dash_app.auth.config import load_auth_config

    prod = {
        "MATERIALSCOPE_ENV": "production",
        "MATERIALSCOPE_AUTH_PROVIDER": "google",
        "GOOGLE_CLIENT_ID": "id",
        "GOOGLE_CLIENT_SECRET": "sec",
        "MATERIALSCOPE_SESSION_SECRET": "s" * 32,
        "MATERIALSCOPE_BASE_URL": "https://scope.example.com",
        "MATERIALSCOPE_DEPLOYMENT_TOPOLOGY": "single-replica",
    }
    # Baseline: a complete environment loads.
    load_auth_config(dict(prod))

    for key in (
        "MATERIALSCOPE_SESSION_SECRET",
        "MATERIALSCOPE_BASE_URL",
        "MATERIALSCOPE_DEPLOYMENT_TOPOLOGY",
    ):
        bad = dict(prod)
        bad[key] = ""
        with pytest.raises(RuntimeError, match="MATERIALSCOPE"):
            load_auth_config(bad)

    with pytest.raises(RuntimeError):
        load_auth_config({**prod, "MATERIALSCOPE_BASE_URL": "http://x.test"})
    with pytest.raises(RuntimeError):
        load_auth_config({**prod, "MATERIALSCOPE_DEPLOYMENT_TOPOLOGY": "multi"})
