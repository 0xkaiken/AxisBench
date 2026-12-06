"""Browser E2E fixtures (PR-29): real Chromium against a real uvicorn server.

The server runs the real entrypoint (`python -m dash_app.server`) in a
subprocess, exactly as a local user starts AxisBench.

Artifacts for CI debugging: on test failure a screenshot + page HTML + a
Playwright trace are written under ``tests/e2e/artifacts/``.

These tests skip cleanly when Playwright or its browser is not installed —
the unit suite remains the authoritative signal on machines without the
browser harness.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

playwright_sync = pytest.importorskip(
    "playwright.sync_api", reason="playwright not installed — browser E2E skipped"
)

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"



def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_for_server(
    base_url: str, proc: subprocess.Popen, log_path: Path, timeout: float = 60.0
) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            out = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(
                f"E2E server exited early (code {proc.returncode}):\n{out[-4000:]}"
            )
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.4)
    raise RuntimeError(f"E2E server did not become healthy at {base_url}")


_LIVE_SERVER_HOME: dict[str, Path] = {}


@pytest.fixture()
def live_server_home(live_server, monkeypatch) -> Path:
    """The live server's storage root, also set as this process's
    ``MATERIALSCOPE_HOME`` so backend stores read the server's databases."""
    home = _LIVE_SERVER_HOME["path"]
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(home))
    return home


@pytest.fixture(autouse=True)
def _default_local_settings(request):
    """Every test starts with the default theme and language.

    All requests run as the one local user, so a theme or language saved by an
    earlier test would otherwise carry over into the next test's fresh session.
    """
    if "live_server" in request.fixturenames:
        body = json.dumps({"theme": "light", "locale": "en"}).encode()
        req = urllib.request.Request(
            f"{request.getfixturevalue('live_server')}/settings",
            data=body,
            method="PUT",
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=10).close()
    yield


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    """Run the real combined server on a free port with the mock provider.

    Server output goes to a file rather than a pipe: a full pipe buffer would
    block the server's writes and deadlock requests (including the nested
    ``/api/me`` calls made by Dash callbacks). The log is copied to the
    artifacts directory after the session for CI debugging.
    """
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    home = tmp_path_factory.mktemp("e2e-home")
    log_path = home / "e2e-server.log"
    env = dict(os.environ)
    env.update(
        {
            "MATERIALSCOPE_HOME": str(home),
            "MATERIALSCOPE_API_URL": base_url,
            "MATERIALSCOPE_ONLINE_SEARCH": "false",
            "MATERIALSCOPE_ENV": "",
            "PYTHONUTF8": "1",
        }
    )
    env.pop("MATERIALSCOPE_API_TOKEN", None)
    env.pop("MATERIALSCOPE_LANDING_DIR", None)
    log_file = open(log_path, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "dash_app.server",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    try:
        _wait_for_server(base_url, proc, log_path)
    except Exception:
        proc.kill()
        log_file.close()
        raise
    _LIVE_SERVER_HOME["path"] = home
    yield base_url
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    log_file.close()
    try:
        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        # One server per xdist worker; keep every worker's log.
        worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
        (ARTIFACTS_DIR / f"e2e-server-{worker}.log").write_bytes(log_path.read_bytes())
    except Exception:
        pass


def _browser_launch_options() -> dict:
    # Playwright's bundled Chromium lags Chrome's security fixes and launches unsandboxed by
    # default, so local runs use the installed Chrome. CI keeps the bundled build: a disposable
    # runner that only reaches the local server, where a sandbox failure would skip the suite.
    if os.environ.get("CI"):
        return {}
    return {"channel": "chrome", "chromium_sandbox": True}


@pytest.fixture(scope="session")
def browser():
    with playwright_sync.sync_playwright() as p:
        try:
            instance = p.chromium.launch(**_browser_launch_options())
        except Exception as exc:  # browser binary not installed
            pytest.skip(f"browser unavailable — install Chrome, or in CI run `playwright install chromium` ({exc})")
        yield instance
        instance.close()


@pytest.fixture()
def context(browser, request):
    ctx = browser.new_context(ignore_https_errors=True)
    ctx.tracing.start(screenshots=True, snapshots=True)
    yield ctx
    failed = getattr(request.node, "rep_call", None) and request.node.rep_call.failed
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    if failed:
        ctx.tracing.stop(path=str(ARTIFACTS_DIR / f"{request.node.name}-trace.zip"))
    else:
        ctx.tracing.stop()
    ctx.close()


@pytest.fixture()
def page_errors() -> list[str]:
    """Uncaught page errors collected by the ``page`` fixture."""
    return []


@pytest.fixture()
def page(context, request, page_errors):
    pg = context.new_page()
    pg.on("pageerror", lambda err: page_errors.append(str(err)))
    yield pg
    failed = getattr(request.node, "rep_call", None) and request.node.rep_call.failed
    if failed:
        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        try:
            pg.screenshot(path=str(ARTIFACTS_DIR / f"{request.node.name}.png"), full_page=True)
            (ARTIFACTS_DIR / f"{request.node.name}.html").write_text(
                pg.content(), encoding="utf-8"
            )
        except Exception:
            pass
    pg.close()


@pytest.fixture()
def e2e_artifact(request):
    """Write the test's verifiable end-state artifact.

    Every E2E test ends by calling ``e2e_artifact(data, page=page)``. It writes
    ``tests/e2e/artifacts/<test name>/result.json`` (sorted keys, so reruns are
    diffable) plus a full-page ``final.png`` when a page is given, and returns
    the artifact directory for extra files (e.g. a saved download).
    """

    def save(data: dict, *, page=None) -> Path:
        out_dir = ARTIFACTS_DIR / request.node.name
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "result.json").write_text(
            json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8"
        )
        if page is not None:
            page.screenshot(path=str(out_dir / "final.png"), full_page=True)
        return out_dir

    return save


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
