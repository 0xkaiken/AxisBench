"""Per-modality browser E2E: import → run → rendered result surface.

Replaces the fully mocked ``display_result`` unit tests of the DSC/DTA/FTIR/
Raman pages, the FTIR %T → absorbance and Raman-shift → nm route tests, and
the opt-in Playwright CLI stability sweep (formerly
``tests/dash_stability_browser.js``). Every test drives
the real server through Chromium and ends with an ``e2e_artifact`` whose
values are deterministic across runs.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from e2e_helpers import CallbackTracker, login
from playwright.sync_api import expect

from core.recipe import resolve_replay_recipe

_TESTS_DIR = Path(__file__).resolve().parents[1]
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

from synthetic_samples import _SAMPLE_BUILDERS  # noqa: E402

# slug → id of the summary panel rendered by that page's display_result.
_SUMMARY_PANEL = {
    "dsc": "dsc-result-dataset-summary",
    "tga": "tga-result-analysis-summary",
    "dta": "dta-result-dataset-summary",
    "ftir": "ftir-result-analysis-summary",
    "raman": "raman-result-analysis-summary",
    "xrd": "xrd-result-analysis-summary",
}


def _write_sample(tmp_path: Path, modality: str) -> Path:
    """Materialize the deterministic synthetic sample into this test's tmp dir.

    Written per test (not into the shared ``pytest_temp`` folder) so parallel
    sessions never read a half-written file.
    """
    file_name, builder = _SAMPLE_BUILDERS[modality]
    path = tmp_path / file_name
    path.write_text(builder().to_csv(index=False), encoding="utf-8", newline="")
    return path


def _import(page, file_path: Path, modality: str, *, metadata: dict | None = None) -> None:
    """Import one file through the wizard, optionally filling mapping metadata."""
    page.wait_for_selector("#wizard-step-1:not([style*='none'])", timeout=20000)
    page.click(f"[id*='modality-select']:has-text('{modality}')")
    page.wait_for_selector("#wizard-step-2:not([style*='none'])", timeout=15000)
    page.set_input_files("#file-upload input[type='file']", str(file_path))
    # Wait for the preview of *this* file: after an earlier import the preview
    # table is still attached and would let the wizard confirm a stale preview.
    page.wait_for_function(
        """name => {
            const el = document.getElementById('mapping-preview-status');
            return el && el.textContent.includes('Preview ready: ' + name);
        }""",
        arg=file_path.name,
        timeout=20000,
    )
    page.wait_for_selector("#step2-next-btn:not([disabled])", timeout=15000)
    page.click("#step2-next-btn")
    page.wait_for_selector("#wizard-step-3:not([style*='none'])", timeout=15000)
    page.click("#step3-next-btn")
    page.wait_for_selector("#wizard-step-4:not([style*='none'])", timeout=15000)
    for field_id, value in (metadata or {}).items():
        page.fill(f"#{field_id}", str(value))
    page.click("#step4-next-btn")
    page.wait_for_selector("#wizard-step-5:not([style*='none'])", timeout=15000)
    page.click("#step5-next-btn")
    page.wait_for_selector("#wizard-step-6:not([style*='none'])", timeout=15000)
    page.click("#import-mapped-btn")
    page.wait_for_selector(f"#datasets-table >> text={file_path.stem}", timeout=20000)


def _run(page, base_url: str, slug: str, *, before_run=None) -> None:
    """Open the analysis page, optionally adjust the draft, run the default template."""
    page.goto(f"{base_url}/app/{slug}", wait_until="domcontentloaded")
    if before_run is not None:
        before_run(page)
    page.click(f"#{slug}-left-tabs .nav-link:has-text('Run')")
    page.wait_for_selector(f"#{slug}-run-btn:not([disabled])", timeout=25000)
    page.click(f"#{slug}-run-btn")
    page.wait_for_selector(
        f"#{slug}-run-status .alert-success, #{slug}-run-status [class*='success']",
        timeout=60000,
    )


def _result_figure(page, slug: str) -> dict:
    """Wait for the result Plotly graph and read its rendered traces/axes."""
    selector = f"#{slug}-result-figure .js-plotly-plot"
    page.wait_for_selector(selector, state="visible", timeout=30000)
    page.wait_for_function(
        "sel => { const gd = document.querySelector(sel); return gd && gd.data && gd.data.length > 0; }",
        arg=selector,
        timeout=20000,
    )
    return page.evaluate(
        """sel => {
            const gd = document.querySelector(sel);
            const title = axis => {
                const t = (gd.layout[axis] || {}).title;
                return typeof t === 'string' ? t : ((t && t.text) || '');
            };
            return {
                trace_count: gd.data.length,
                trace_names: gd.data.map(t => t.name || ''),
                max_points: Math.max(...gd.data.map(t => (t.x || []).length)),
                x_title: title('xaxis'),
                y_title: title('yaxis'),
            };
        }""",
        selector,
    )


def _panel_text(page, element_id: str) -> str:
    """Full text of a result panel, including collapsed (hidden) sections."""
    page.wait_for_function(
        "id => { const el = document.getElementById(id); return el && el.textContent.trim().length > 0; }",
        arg=element_id,
        timeout=30000,
    )
    return page.locator(f"#{element_id}").text_content() or ""


# (modality, page slug, workflow label and version shown in the processing panel)
_MODALITY_CASES = [
    ("DSC", "dsc", "General DSC (v2)"),
    ("TGA", "tga", "General TGA (v2)"),
    ("DTA", "dta", "General DTA (v2)"),
    ("FTIR", "ftir", "General FTIR (v1)"),
    ("RAMAN", "raman", "General Raman (v1)"),
    ("XRD", "xrd", "General XRD (v5)"),
]


@pytest.mark.parametrize(
    ("modality", "slug", "workflow_label"), _MODALITY_CASES, ids=[c[1] for c in _MODALITY_CASES]
)
def test_modality_import_run_renders_result_surface(
    page, page_errors, live_server, tmp_path, e2e_artifact, modality, slug, workflow_label
):
    """Import the synthetic sample, run the default template, check the result surface."""
    sample = _write_sample(tmp_path, modality)
    metadata = None
    if modality == "DTA":
        metadata = {
            "mapping-sample-name": "E2E DTA Sample",
            "mapping-sample-mass": "15.6",
            "mapping-heating-rate": "10",
        }
    login(page, live_server, user=f"e2e-mod-{slug}")
    _import(page, sample, modality, metadata=metadata)
    _run(page, live_server, slug)

    figure = _result_figure(page, slug)
    summary = _panel_text(page, _SUMMARY_PANEL[slug])
    processing = _panel_text(page, f"{slug}-result-processing")

    # Figure: real curves drawn from the analysis state, labelled axes.
    assert figure["trace_count"] >= 2, figure
    assert figure["max_points"] > 100, figure
    assert figure["x_title"] and figure["y_title"], figure
    # Summary card names the imported file; processing card shows the recipe.
    assert "Dataset" in summary and sample.name in summary, summary
    assert f"Workflow: {workflow_label}" in processing, processing
    assert page_errors == []

    dta_checks: dict = {}
    if modality == "DTA":
        dta_checks = {
            "sample_name": "E2E DTA Sample" in summary,
            "mass": "15.6 mg" in summary,
            "heating_rate": "10 °C/min" in summary,
        }
        assert all(dta_checks.values()), (dta_checks, summary)

    page.reload(wait_until="domcontentloaded")
    reopened = _result_figure(page, slug)
    assert reopened == figure
    assert _panel_text(page, _SUMMARY_PANEL[slug]) == summary
    assert _panel_text(page, f"{slug}-result-processing") == processing

    # The exported method must belong to this saved input and pass the real
    # replay checks, not just happen to display a plausible template name.
    page.get_by_role("navigation", name="Result sections").get_by_text("Method").press("Enter")
    expect(page.locator(f"#{slug}-result-processing")).to_be_focused()
    with page.expect_download() as export:
        page.get_by_role("link", name="Download recipe (JSON)").click()
    content = export.value.path().read_bytes()
    recipe = resolve_replay_recipe(json.loads(content))
    assert recipe["analysis_type"] == modality
    assert recipe["dataset_key"] == sample.name
    assert recipe["parameters"]["signal_pipeline"]["smoothing"]["method"] == "savgol"

    # A receipt must identify the exact file just downloaded and verify the
    # plotted samples, not merely echo the saved template and dataset name.
    page.get_by_role("button", name="Verify recipe").press("Enter")
    with page.expect_download() as verification:
        page.get_by_role("link", name="Download verification (JSON)").click(timeout=30000)
    evidence = verification.value.path().read_bytes()
    report = json.loads(evidence)
    assert report["recipe_sha256"] == hashlib.sha256(content).hexdigest()
    assert report["recorded_content_hash"] == recipe["dataset_content_hash"]
    assert report["status"] == "exact", report
    assert report["sample_count"] == figure["max_points"]
    basis = report["measurement_basis"]
    assert basis["local"] == basis["recorded"]
    if modality == "DTA":
        assert basis["recorded"]["sample_mass"] == 15.6
        assert basis["recorded"]["heating_rate"] == 10
    if modality == "TGA":
        assert basis["recorded"]["signal_unit"] == "%"
        assert "Input signal: %" in page.locator(".recipe-evidence").inner_text()
    if modality in {"FTIR", "RAMAN", "XRD"}:
        library = report["library"]
        assert library["recorded"]["library_result_source"] == recipe["reference_library"]["library_result_source"]
        assert library["local"]["library_result_source"] != "cloud_search"
        if not library["local"]["ranking"]:
            assert library["rankings_equal"] is None
    assert page_errors == []

    out = e2e_artifact(
        {
            "modality": modality,
            "dataset_file": sample.name,
            "input_hash": recipe["dataset_content_hash"],
            "verified_curves": report["curve_names"],
            "verified_events": report["event_count"],
            "figure": figure,
            "reopened_figure": reopened,
            "summary_names_file": sample.name in summary,
            "processing_workflow": workflow_label,
            "dta_summary_checks": dta_checks,
            "page_errors": page_errors,
        },
        page=page,
    )
    (out / "recipe.json").write_bytes(content)
    (out / "verification.json").write_bytes(evidence)


def test_dsc_default_baseline_reports_only_real_events(
    page, page_errors, live_server, tmp_path, e2e_artifact
):
    """Default DSC run on a curve with one event in each direction.

    Regression: the one-sided AsLS default sank into the downward event and
    reported five events — three of them invented — with wrong areas.  The
    sample's analytic areas are -0.55*7*sqrt(2pi) at 130 C and
    +0.9*6*sqrt(2pi) at 250 C (mW/mg*K).
    """
    sample = _write_sample(tmp_path, "DSC")
    login(page, live_server, user="e2e-dsc-baseline")
    _import(page, sample, "DSC")
    _run(page, live_server, "dsc")

    page.wait_for_selector("#dsc-peaks-table td[data-dash-column='peak_temperature']", state="attached", timeout=30000)
    rows = page.evaluate(
        """() => Array.from(document.querySelectorAll('#dsc-peaks-table tbody tr'))
            .map(tr => Object.fromEntries(Array.from(tr.querySelectorAll('td[data-dash-column]'))
                .map(td => [td.getAttribute('data-dash-column'), td.textContent.trim()])))
            .filter(row => row.peak_temperature)"""
    )
    events = sorted(
        (float(row["peak_temperature"]), float(row["area"])) for row in rows
    )
    expected = [
        (130.0, -0.55 * 7.0 * np.sqrt(2.0 * np.pi)),
        (250.0, 0.9 * 6.0 * np.sqrt(2.0 * np.pi)),
    ]

    assert len(events) == 2, rows
    for (temp, area), (exp_temp, exp_area) in zip(events, expected):
        assert temp == pytest.approx(exp_temp, abs=1.5), rows
        assert area == pytest.approx(exp_area, rel=0.03), rows
    assert page_errors == []

    e2e_artifact(
        {
            "dataset_file": sample.name,
            "events": [
                {"peak_temperature": round(t, 1), "area": round(a, 2)} for t, a in events
            ],
            "expected": [
                {"peak_temperature": t, "area": round(a, 2)} for t, a in expected
            ],
            "page_errors": page_errors,
        },
        page=page,
    )


def test_tga_default_steps_match_the_sample_composition(
    page, page_errors, live_server, tmp_path, e2e_artifact
):
    """Default TGA run on the three-step oxalate-like sample (12 / 19 / 45 %).

    Regression: mass loss was read off the curve at onset/endset with
    sample-count windows, and an 11-point smoothing let noise split steps;
    this sample came out as ten steps and the 45 % step as four pieces.
    """
    sample = _write_sample(tmp_path, "TGA")
    login(page, live_server, user="e2e-tga-steps")
    _import(page, sample, "TGA")
    _run(page, live_server, "tga")

    page.wait_for_selector("#tga-steps-table td[data-dash-column='mass_loss_percent']", state="attached", timeout=30000)
    rows = page.evaluate(
        """() => Array.from(document.querySelectorAll('#tga-steps-table tbody tr'))
            .map(tr => Object.fromEntries(Array.from(tr.querySelectorAll('td[data-dash-column]'))
                .map(td => [td.getAttribute('data-dash-column'), td.textContent.trim()])))
            .filter(row => row.mass_loss_percent)"""
    )
    steps = sorted(
        (float(row["midpoint_temperature"]), float(row["mass_loss_percent"])) for row in rows
    )
    expected = [(200.0, 12.0), (480.0, 19.0), (700.0, 45.0)]

    assert len(steps) == 3, rows
    for (temp, loss), (exp_temp, exp_loss) in zip(steps, expected):
        assert temp == pytest.approx(exp_temp, abs=10.0), rows
        assert loss == pytest.approx(exp_loss, rel=0.05), rows
    assert page_errors == []

    e2e_artifact(
        {
            "dataset_file": sample.name,
            "steps": [
                {"midpoint_temperature": round(t, 1), "mass_loss_percent": round(m, 2)}
                for t, m in steps
            ],
            "expected": [
                {"midpoint_temperature": t, "mass_loss_percent": m} for t, m in expected
            ],
            "page_errors": page_errors,
        },
        page=page,
    )


def test_tga_rerun_restores_auto_and_verifies_the_new_method(page, page_errors, live_server, e2e_artifact):
    """An explicit switch to Auto is not a request to reuse the saved Percent override."""
    login(page, live_server, user="tga-auto", return_to="/app/?example=TGA")
    expect(page.locator("#example-technique")).to_have_value("TGA", timeout=20000)
    page.click("#example-add")
    page.click("#modality-select-status .ta-import-next a")
    tracker = CallbackTracker(page)
    tabs = page.locator("#tga-left-tabs .nav-link")
    downloads = {}
    runs = []
    for mode in ("percent", "auto"):
        tabs.get_by_text("Setup", exact=True).click()
        page.select_option("#tga-unit-mode-select", mode)
        if mode == "percent":
            tabs.get_by_text("Processing", exact=True).click()
            page.select_option("#tga-smooth-method", "gaussian")
            page.fill("#tga-smooth-window-c", "2.75")
            page.locator("#tga-smooth-window-c").press("Tab")
        tracker.wait_idle(quiet_ms=350)
        tabs.get_by_text("Run", exact=True).click()
        page.click("#tga-run-btn:not([disabled])")
        tracker.wait_idle(quiet_ms=500, timeout_ms=60000)
        expect(page.locator("#tga-run-status .alert-success")).to_be_visible()
        expect(page.locator(".check-download")).to_have_count(0)
        with page.expect_download() as exported:
            page.locator(".recipe-download").click()
        content = exported.value.path().read_bytes()
        method = resolve_replay_recipe(json.loads(content))["parameters"]
        assert method["method_context"]["tga_unit_mode_declared"] == mode
        smooth = method["signal_pipeline"]["smoothing"]
        assert smooth["method"] == "gaussian" and smooth["sigma_celsius"] == 2.75
        # The DTG window is not the Gaussian width used on the mass signal.
        summary = page.locator("#tga-result-processing .method-record > dl").inner_text()
        assert f"σ = {smooth['sigma_celsius']} °C" in summary, summary
        page.get_by_role("button", name="Verify recipe").click()
        with page.expect_download() as verified:
            page.locator(".check-download").click(timeout=30000)
        report = json.loads(verified.value.path().read_bytes())
        assert report["status"] == "exact" and report["recipe_sha256"] == hashlib.sha256(content).hexdigest()
        assert report["measurement_basis"]["local"]["tga_unit_mode_resolved"] == "percent"
        runs.append(report["batch_run_id"])
        downloads[mode] = content

    assert runs[0] != runs[1] and not tracker.http_errors and not page_errors
    out = e2e_artifact({"declared": list(downloads), "resolved": "percent", "smoothing": smooth}, page=page)
    for mode, content in downloads.items():
        (out / f"{mode}.recipe.json").write_bytes(content)


def _ftir_transmittance_csv(path: Path) -> Path:
    """Deterministic FTIR %T spectrum (descending axis, downward band dips)."""
    wn = np.arange(400.0, 4000.0001, 2.0)[::-1]
    rng = np.random.default_rng(20260403)

    def band(center: float, depth: float, width: float) -> np.ndarray:
        return depth * np.exp(-0.5 * ((wn - center) / width) ** 2)

    pct_t = (
        92.0
        - 0.001 * (4000.0 - wn)
        - band(3400.0, 35.0, 220.0)
        - band(2920.0, 22.0, 45.0)
        - band(1715.0, 55.0, 30.0)
        - band(1050.0, 70.0, 60.0)
        + rng.normal(0.0, 0.15, wn.size)
    )
    lines = ["Wavenumber (cm-1),Transmittance (%T)"]
    lines += [f"{w:g},{t:.4f}" for w, t in zip(wn, pct_t)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_ftir_transmittance_converted_to_absorbance(
    page, page_errors, live_server, tmp_path, e2e_artifact
):
    """%T import + absorbance switch → absorbance axis, converted values, provenance."""
    sample = _ftir_transmittance_csv(tmp_path / "e2e_ftir_transmittance.csv")
    login(page, live_server, user="e2e-ftir-absorbance")
    _import(page, sample, "FTIR")

    def enable_absorbance(pg) -> None:
        pg.click("#ftir-left-tabs .nav-link:has-text('Processing')")
        switch = pg.locator("#ftir-absorbance-enabled input[type='checkbox']")
        switch.wait_for(state="visible", timeout=20000)
        switch.check()
        assert switch.is_checked()

    _run(page, live_server, "ftir", before_run=enable_absorbance)
    figure = _result_figure(page, "ftir")
    trace_max = page.evaluate(
        """() => Object.fromEntries(
            document.querySelector('#ftir-result-figure .js-plotly-plot').data
                .map(t => [t.name, Math.max(...(t.y || []))])
        )"""
    )
    summary = _panel_text(page, "ftir-result-analysis-summary")
    quality = _panel_text(page, "ftir-result-quality")

    assert figure["y_title"] == "Absorbance (a.u.)", figure
    # %T peaks near 92; A = -log10(T) of the same spectrum stays well below 1.5.
    assert trace_max["Imported Spectrum"] > 50.0, trace_max
    assert 0.0 < trace_max["Query Spectrum"] < 1.5, trace_max
    assert "Absorbance (converted from %T)" in summary, summary
    assert "converted to absorbance" in quality, quality
    assert page_errors == []

    e2e_artifact(
        {
            "y_title": figure["y_title"],
            "x_title": figure["x_title"],
            "trace_names": figure["trace_names"],
            "imported_max_is_percent_t": trace_max["Imported Spectrum"] > 50.0,
            "query_max_absorbance": round(trace_max["Query Spectrum"], 4),
            "summary_signal_basis": "Absorbance (converted from %T)",
            "quality_mentions_conversion": True,
            "page_errors": page_errors,
        },
        page=page,
    )


_ROUTES = [
    ("/app/project", "Project Workspace"),
    ("/app/export", "Report Center"),
    ("/app/compare", "Compare Workspace"),
    ("/app/dsc", "DSC Analysis"),
    ("/app/tga", "TGA Analysis"),
    ("/app/dta", "DTA Analysis"),
    ("/app/ftir", "FTIR Analysis"),
    ("/app/raman", "RAMAN Analysis"),
    ("/app/xrd", "XRD Analysis"),
    ("/app/about", "About AxisBench"),
    ("/app/", "Data Import"),
]


def test_route_sweep_and_six_modality_import_settle(
    page, page_errors, live_server, tmp_path, e2e_artifact
):
    """Stale-workspace recovery, sidebar route sweep, six imports, idle callbacks."""
    console_errors: list[str] = []
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    tracker = CallbackTracker(page)
    login(page, live_server, user="e2e-route-sweep")
    page.wait_for_selector("#wizard-step-1", timeout=20000)
    # Reloading with callbacks in flight aborts them (a browser artifact, not
    # an app failure) — let the initial hydration finish first.
    tracker.wait_idle()

    # A project id left over from a previous server process must be replaced.
    page.evaluate(
        """() => {
            sessionStorage.setItem('project-id', JSON.stringify('stale-browser-workspace'));
            sessionStorage.setItem('project-id-timestamp', String(Date.now()));
        }"""
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function(
        """() => {
            const id = JSON.parse(sessionStorage.getItem('project-id'));
            return id && id !== 'stale-browser-workspace';
        }""",
        timeout=15000,
    )

    tracker.wait_idle()
    visited = []
    for route, heading in _ROUTES:
        page.click(f".sidebar a[href='{route}']")
        page.get_by_role("heading", name=heading, exact=True).wait_for(
            state="visible", timeout=15000
        )
        visited.append(route)

    imported = []
    for modality in ("DSC", "TGA", "DTA", "FTIR", "RAMAN", "XRD"):
        _import(page, _write_sample(tmp_path, modality), modality)
        imported.append(modality)

    # Each file lands as its own dataset (no stale-preview re-import) and the
    # per-modality counter shows one run of every technique.
    table_text = page.locator("#datasets-table").inner_text()
    dataset_keys = sorted(
        name for name, _ in (_SAMPLE_BUILDERS[m] for m in imported) if name in table_text
    )
    assert len(dataset_keys) == len(imported), table_text
    assert "_2" not in table_text, table_text
    metrics_text = page.locator("#import-metrics").inner_text()
    counts = page.locator("#import-metrics strong").all_inner_texts()
    assert sorted(counts) == sorted(f"{technique} 1" for technique in imported), metrics_text

    # Report Center with real data: dynamically mounted controls must settle.
    page.click(".sidebar a[href='/app/export']")
    page.wait_for_selector("#prepare-support-snapshot-btn", state="visible", timeout=20000)
    tracker.wait_idle()
    settled = tracker.issued
    page.wait_for_timeout(3000)
    late = tracker.issued - settled
    assert late == 0, f"{late} callbacks fired after the page settled"
    assert tracker.http_errors == [], tracker.http_errors
    assert page_errors == []
    assert console_errors == [], console_errors

    e2e_artifact(
        {
            "stale_workspace_replaced": True,
            "routes_visited": visited,
            "imported_modalities": imported,
            "dataset_keys": dataset_keys,
            "import_metrics": metrics_text.splitlines(),
            "late_callbacks": late,
            "console_errors": console_errors,
            "page_errors": page_errors,
        },
        page=page,
    )



def _raman_shift_csv(path: Path) -> Path:
    """Deterministic Raman spectrum on a declared ``Raman Shift (cm-1)`` axis."""
    shift = np.arange(200.0, 3500.0001, 1.5)
    rng = np.random.default_rng(20260917)

    def band(center: float, amp: float, fwhm: float) -> np.ndarray:
        sigma = fwhm / (2.0 * np.sqrt(2.0 * np.log(2.0)))
        return amp * np.exp(-0.5 * ((shift - center) / sigma) ** 2)

    intensity = (
        300.0
        + 0.35 * (shift - 200.0)
        + band(520.0, 4200.0, 8.0)
        + band(1080.0, 1500.0, 18.0)
        + band(1600.0, 2800.0, 22.0)
        + band(2900.0, 900.0, 40.0)
        + rng.normal(0.0, 8.0, shift.size)
    )
    lines = ["Raman Shift (cm-1),Raman Signal (CPS)"]
    lines += [f"{s:g},{t:.4f}" for s, t in zip(shift, intensity)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_raman_shift_nm_target_withheld_then_converted_with_laser(
    page, page_errors, live_server, tmp_path, e2e_artifact
):
    """nm target without excitation is withheld (Raman Shift axis); 532 nm converts."""
    sample = _raman_shift_csv(tmp_path / "e2e_raman_shift.csv")
    login(page, live_server, user="e2e-raman-axis")
    _import(page, sample, "RAMAN")

    def target_nm(pg) -> None:
        pg.click("#raman-left-tabs .nav-link:has-text('Processing')")
        pg.wait_for_selector("#raman-axis-target option[value='nm']", state="attached", timeout=20000)
        pg.select_option("#raman-axis-target", "nm")

    _run(page, live_server, "raman", before_run=target_nm)
    withheld = _result_figure(page, "raman")
    withheld_summary = _panel_text(page, "raman-result-analysis-summary")
    withheld_quality = _panel_text(page, "raman-result-quality")
    assert "Raman Shift" in withheld["x_title"], withheld
    assert "raman_shift (cm-1)" in withheld_summary, withheld_summary
    assert "conversion to 'nm' was withheld (excitation_wavelength_missing)" in withheld_quality

    # Same page, same draft: add the 532 nm excitation and run again.
    page.click("#raman-left-tabs .nav-link:has-text('Processing')")
    page.fill("#raman-laser-wavelength", "532")
    page.click("#raman-left-tabs .nav-link:has-text('Run')")
    page.click("#raman-run-btn")
    page.wait_for_function(
        """() => {
            const gd = document.querySelector('#raman-result-figure .js-plotly-plot');
            const t = gd && gd.layout && gd.layout.xaxis && gd.layout.xaxis.title;
            const text = typeof t === 'string' ? t : ((t && t.text) || '');
            return text.includes('Wavelength');
        }""",
        timeout=60000,
    )
    converted = _result_figure(page, "raman")
    x_range = page.evaluate(
        """() => {
            const gd = document.querySelector('#raman-result-figure .js-plotly-plot');
            const tr = gd.data.find(t => t.name === 'Query Spectrum');
            return [Math.min(...tr.x), Math.max(...tr.x)];
        }"""
    )
    converted_summary = _panel_text(page, "raman-result-analysis-summary")
    assert "Wavelength" in converted["x_title"], converted
    # 200-3500 cm-1 shift from a 532 nm line lands between ~537 and ~657 nm.
    assert 533.0 < x_range[0] < x_range[1] < 700.0, x_range
    assert "(nm)" in converted_summary, converted_summary
    assert page_errors == []

    e2e_artifact(
        {
            "withheld_x_title": withheld["x_title"],
            "withheld_notice": True,
            "converted_x_title": converted["x_title"],
            "converted_x_range_nm": [round(x_range[0], 1), round(x_range[1], 1)],
            "converted_peak_traces": sorted(n for n in converted["trace_names"] if n.startswith("Peak")),
            "page_errors": page_errors,
        },
        page=page,
    )
