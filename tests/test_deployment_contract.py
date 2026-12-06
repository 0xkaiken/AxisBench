from __future__ import annotations

import ast
from pathlib import Path

import pytest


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


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20", "example.test"])
def test_dashboard_refuses_non_loopback_bind(monkeypatch, host):
    """No login means any visitor is the local user; never listen off-machine."""
    from dash_app import server

    monkeypatch.setattr("sys.argv", ["server", "--host", host])
    monkeypatch.setattr(server.uvicorn, "run", lambda *a, **k: pytest.fail("server started"))
    with pytest.raises(SystemExit, match="local-only"):
        server.main()


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_dashboard_accepts_loopback_bind(monkeypatch, host):
    from dash_app import server

    started = {}
    monkeypatch.setattr("sys.argv", ["server", "--host", host, "--port", "8799"])
    monkeypatch.setattr(server, "create_combined_app", lambda **k: object())
    monkeypatch.setattr(server.uvicorn, "run", lambda app, **k: started.update(k))
    server.main()
    assert started["host"] == host
