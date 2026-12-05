"""Opt-in live check for the preview Peak Deconvolution Dash page.

``test_deconvolution_page_real_browser_spectral_flow`` drives a real browser
via ``playwright-cli run-code`` against the combined Dash/FastAPI server and
verifies that a non-temperature axis is never labelled °C. The thermal fit /
hydration / range flow lives in ``tests/e2e/test_analysis_tools_e2e.py``.

Set ``MATERIALSCOPE_RUN_BROWSER_TESTS=1`` to enable the browser portion.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
WORK_ROOT = REPO_ROOT / "pytest_temp" / "deconvolution_browser"


@pytest.fixture(scope="module")
def live_dash_preview():
    """Combined server on a free port, without the removed preview flag."""
    import httpx

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(
        os.environ,
        MATERIALSCOPE_API_URL=f"http://127.0.0.1:{port}",
    )
    env.pop("MATERIALSCOPE_ENABLE_PREVIEW_MODULES", None)
    script = """
import sys, uvicorn
from dash_app.server import create_combined_app
app = create_combined_app()
uvicorn.run(app, host='127.0.0.1', port=int(sys.argv[1]), log_level='error')
"""
    process = subprocess.Popen([sys.executable, "-c", script, str(port)], env=env)
    try:
        with httpx.Client(base_url=env["MATERIALSCOPE_API_URL"], timeout=5, trust_env=False) as client:
            for _ in range(150):
                try:
                    if client.get("/health").is_success:
                        break
                except httpx.TransportError:
                    pass
                assert process.poll() is None, "Preview Dash server exited during startup"
                time.sleep(0.1)
            else:
                pytest.fail("Preview Dash server did not start")
            client.get("/app/_dash-layout").raise_for_status()
            yield client
    finally:
        process.terminate()
        process.wait(timeout=10)


def _write_csv(name: str, frame: pd.DataFrame) -> Path:
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    path = WORK_ROOT / name
    path.write_text(frame.to_csv(index=False), encoding="utf-8")
    return path


def _spectral_csv(name: str) -> Path:
    """Deterministic FTIR-like CSV (wavenumber cm^-1 / absorbance)."""
    wavenumber = np.linspace(4000.0, 400.0, 400)
    signal = 1.0 * np.exp(-0.5 * ((wavenumber - 1700.0) / 30.0) ** 2) + 0.6 * np.exp(
        -0.5 * ((wavenumber - 1600.0) / 25.0) ** 2
    )
    return _write_csv(
        name,
        pd.DataFrame(
            {
                "Wavenumber (cm-1)": np.round(wavenumber, 4),
                "Absorbance": np.round(signal, 6),
            }
        ),
    )


def _import_dataset(client, project_id: str, path: Path, data_type: str) -> str:
    response = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": path.name,
            "file_base64": base64.b64encode(path.read_bytes()).decode("ascii"),
            "data_type": data_type,
        },
    )
    response.raise_for_status()
    return response.json()["dataset"]["key"]


# ---------------------------------------------------------------------------
# Real-browser rendering via playwright-cli run-code
# ---------------------------------------------------------------------------


def _pw_session(session: str, *args: str) -> str:
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        pytest.skip("npx is required for Playwright CLI browser checks.")
    completed = subprocess.run(
        [npx, "--yes", "--package", "@playwright/cli", "playwright-cli", f"-s={session}", *args],
        cwd=REPO_ROOT,
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=300,
        check=False,
    )
    if completed.returncode != 0:
        # Surface the browser-side error instead of a bare CalledProcessError.
        raise RuntimeError(f"playwright-cli {' '.join(args)} failed:\n{completed.stdout}")
    return completed.stdout.strip()


def _run_browser_script(template: str, params: dict, session_name: str) -> dict:
    base_url = params["base"]
    script_path = WORK_ROOT / f"{session_name}.js"
    script_path.parent.mkdir(parents=True, exist_ok=True)
    script_path.write_text(template % params, encoding="utf-8")

    session = f"{session_name}-{os.getpid()}"
    try:
        _pw_session(session, "open", base_url)
        _pw_session(session, "run-code", "--filename", str(script_path))
        output = _pw_session(session, "eval", "() => window.__deconvolutionReport")
    finally:
        npx = shutil.which("npx") or shutil.which("npx.cmd")
        if npx:
            subprocess.run(
                [npx, "--yes", "--package", "@playwright/cli", "playwright-cli", f"-s={session}", "close"],
                cwd=REPO_ROOT,
                capture_output=True,
                timeout=60,
            )

    marker = "### Result\n"
    assert marker in output, output
    payload = output.split(marker, 1)[1].split("\n### ", 1)[0].strip()
    report = json.loads(payload)
    assert isinstance(report, dict), output
    return report


_SPECTRAL_BROWSER_JS = """
async (page) => {
  const BASE = %(base)r;
  const PROJECT_ID = %(project)r;
  const DATASET = %(dataset)r;
  const textOf = (sel) => page.evaluate((s) => {
    const el = document.querySelector(s);
    return el ? (el.innerText || el.textContent || '') : '';
  }, sel);
  await page.goto(BASE + '/app/deconvolution', {waitUntil: 'domcontentloaded'});
  await page.evaluate((pid) => {
    sessionStorage.setItem('project-id', JSON.stringify(pid));
    sessionStorage.setItem('project-id-timestamp', String(Date.now()));
  }, PROJECT_ID);
  await page.reload({waitUntil: 'domcontentloaded'});
  await page.locator('#deconvolution-dataset-select').waitFor({state: 'visible', timeout: 30000});

  await page.locator('#deconvolution-dataset-select').click();
  const option = page.locator('.dash-dropdown-option', {hasText: DATASET}).first();
  await option.waitFor({state: 'visible', timeout: 15000});
  await option.click();
  await page.keyboard.press('Escape');
  await page.waitForTimeout(1500);

  const datasetStatus = await textOf('#deconvolution-dataset-status');

  await page.locator('#deconvolution-n-peaks').fill('2');
  await page.keyboard.press('Tab');
  await page.locator('#deconvolution-use-guesses input').click();
  await page.waitForTimeout(800);
  const centers = page.locator('input[id*="deconvolution-guess-center"]');
  const sigmas = page.locator('input[id*="deconvolution-guess-sigma"]');
  await centers.nth(0).fill('1700');
  await sigmas.nth(0).fill('30');
  await centers.nth(1).fill('1600');
  await sigmas.nth(1).fill('25');

  await page.locator('#deconvolution-run-btn').click();
  await page.waitForSelector('#deconvolution-result-figure .js-plotly-plot', {state: 'visible', timeout: 120000});
  await page.waitForTimeout(2000);

  const report = await page.evaluate(() => {
    const table = document.querySelector('#deconvolution-result-table');
    const figure = document.querySelector('#deconvolution-result-figure .js-plotly-plot');
    const rangeLabel = (document.querySelector('#deconvolution-lbl-range-min') || {}).innerText || '';
    return {
      tableHeader: (table || {}).innerText || '',
      rangeLabel,
      yAxisTitle: (((figure || {}).layout || {}).yaxis || {}).title ? figure.layout.yaxis.title.text : '',
      plotVisible: !!figure,
    };
  });
  await page.evaluate((r) => { window.__deconvolutionReport = r; }, {datasetStatus, ...report});
}
"""


@pytest.mark.skipif(
    os.environ.get("MATERIALSCOPE_RUN_BROWSER_TESTS") != "1",
    reason="Set MATERIALSCOPE_RUN_BROWSER_TESTS=1 to run live browser rendering checks.",
)
def test_deconvolution_page_real_browser_spectral_flow(live_dash_preview):
    """FLOW 2: a non-temperature axis must never be labelled as °C."""
    client = live_dash_preview
    base_url = str(client.base_url).rstrip("/")
    project_id = client.post("/workspace/new").json()["project_id"]
    dataset_key = _import_dataset(client, project_id, _spectral_csv("spectral_flow_ftir.csv"), "FTIR")

    report = _run_browser_script(
        _SPECTRAL_BROWSER_JS,
        {"base": base_url, "project": project_id, "dataset": dataset_key},
        "deconvolution-spectral",
    )

    assert report["plotVisible"] is True
    assert "°C" not in report["datasetStatus"]
    assert "cm" in report["datasetStatus"]
    assert "°C" not in report["rangeLabel"]
    assert "cm" in report["rangeLabel"]
    assert "°C" not in report["tableHeader"]
    assert "cm" in report["tableHeader"]
    assert "Integrated amplitude" in report["tableHeader"]
