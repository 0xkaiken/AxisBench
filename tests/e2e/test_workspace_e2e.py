"""Browser E2E: workspace lifecycle through the real UI.

Covers modality-first import (FTIR/XRD), wizard metadata honesty (mass and
heating rate stay blank), active-dataset switching and removal, a project
archive save -> fresh workspace -> load round-trip, and the Compare page
recipe diff between two DSC runs with different smoothing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pytest
from e2e_helpers import login
from playwright.sync_api import expect

# ---------------------------------------------------------------------------
# Deterministic input files
# ---------------------------------------------------------------------------


def _write(path: Path, header: str, x: np.ndarray, y: np.ndarray) -> Path:
    path.write_text(
        header + "\n" + "\n".join(f"{a:.4f},{b:.6f}" for a, b in zip(x, y)),
        encoding="utf-8",
    )
    return path


def _dsc_file(tmp_path: Path, stem: str, peak: float) -> Path:
    temperature = np.linspace(30.0, 300.0, 400)
    signal = 0.0002 * (temperature - 30.0) - 1.6 * np.exp(
        -0.5 * ((temperature - peak) / 9.0) ** 2
    )
    return _write(tmp_path / f"{stem}.csv", "Temperature,HeatFlow", temperature, signal)


@pytest.fixture()
def ftir_csv(tmp_path) -> Path:
    axis = np.linspace(4000.0, 400.0, 360)
    signal = 0.05 + 0.8 * np.exp(-0.5 * ((axis - 1720.0) / 25.0) ** 2)
    signal += 0.5 * np.exp(-0.5 * ((axis - 2920.0) / 40.0) ** 2)
    return _write(tmp_path / "e2e_ftir.csv", "Wavenumber (cm-1),Absorbance", axis, signal)


@pytest.fixture()
def xrd_csv(tmp_path) -> Path:
    axis = np.linspace(5.0, 90.0, 850)
    signal = 100.0 + 900.0 * np.exp(-0.5 * ((axis - 28.4) / 0.15) ** 2)
    signal += 500.0 * np.exp(-0.5 * ((axis - 47.3) / 0.2) ** 2)
    return _write(tmp_path / "e2e_xrd.csv", "2Theta,Intensity", axis, signal)


# ---------------------------------------------------------------------------
# Browser steps
# ---------------------------------------------------------------------------


def _wizard_import(page, file_path: Path, modality: str) -> dict:
    """Import one file through the six-step wizard, recording what the user sees.

    Returns the step-2 modality badge, the step-4 mass / heating-rate input
    values right after the preview is built, the step-5 review texts and the
    final import alert.
    """
    page.wait_for_selector("#wizard-step-1:not([style*='none'])", timeout=20000)
    # A previous import resets the preview asynchronously; wait until the old
    # preview is gone so it cannot be mistaken for this file's preview.
    page.wait_for_selector("#raw-preview-table", state="detached", timeout=20000)
    page.click(f"[id*='modality-select'][id*='\"modality\":\"{modality}\"']")
    page.wait_for_selector("#wizard-step-2:not([style*='none'])", timeout=15000)
    badge = page.locator("#step2-modality-badge").inner_text().strip()
    page.set_input_files("#file-upload input[type='file']", str(file_path))
    page.wait_for_selector("#raw-preview-table", state="attached", timeout=20000)
    expect(page.locator("#mapping-preview-status")).to_contain_text(file_path.name, timeout=20000)
    page.wait_for_selector("#step2-next-btn:not([disabled])", timeout=15000)
    page.click("#step2-next-btn")
    page.wait_for_selector("#wizard-step-3:not([style*='none'])", timeout=15000)
    page.click("#step3-next-btn")
    page.wait_for_selector("#wizard-step-4:not([style*='none'])", timeout=15000)
    mass = page.input_value("#mapping-sample-mass")
    rate = page.input_value("#mapping-heating-rate")
    # Fields the technique does not use are hidden, not just left empty.
    thermal_fields_visible = page.locator("#mapping-rate-col").is_visible()
    axis_column = page.locator("#mapping-temp-select").input_value()
    page.click("#step4-next-btn")
    page.wait_for_selector("#wizard-step-5:not([style*='none'])", timeout=15000)
    expect(page.locator("#review-unit-status")).to_contain_text(axis_column, timeout=15000)
    review_units = page.locator("#review-unit-status").inner_text()
    review_meta = page.locator("#review-metadata-summary").inner_text()
    page.click("#step5-next-btn")
    page.wait_for_selector("#wizard-step-6:not([style*='none'])", timeout=15000)
    page.click("#import-mapped-btn")
    page.wait_for_selector(f"#datasets-table >> text={file_path.stem}", timeout=20000)
    alert = page.locator("#modality-select-status").inner_text().strip()
    cta_href = page.locator("#modality-select-status .ta-import-next a").get_attribute("href")
    return {
        "badge": badge,
        "mass_after_preview": mass,
        "heating_rate_after_preview": rate,
        "axis_column": axis_column,
        "review_units": review_units,
        "review_meta": review_meta,
        "import_alert": alert,
        "thermal_fields_visible": thermal_fields_visible,
        "cta_href": cta_href,
    }


def _dataset_rows(page, table: str = "#datasets-summary-table") -> list[dict[str, str]]:
    """Read a Dash DataTable into ``[{column_id: cell}]`` via its rendered cells.

    Keyed by the column id (``data-dash-column``), not the header text, which
    is localized.
    """
    return page.evaluate(
        """(sel) => {
            const root = document.querySelector(sel);
            if (!root) return [];
            return [...root.querySelectorAll('tbody tr')]
                .map(tr => [...tr.querySelectorAll('td.dash-cell')])
                .filter(cells => cells.length)
                .map(cells => Object.fromEntries(
                    cells.map(td => [td.getAttribute('data-dash-column'), td.innerText.trim()])));
        }""",
        table,
    )


def _row_for(rows: list[dict[str, str]], stem: str) -> dict[str, str]:
    matches = [r for r in rows if stem in (r.get("display_name") or "")]
    assert len(matches) == 1, rows
    return matches[0]


def _run_dsc(page, base_url: str, dataset_key: str, *, window: int | None = None) -> None:
    page.goto(f"{base_url}/app/dsc", wait_until="domcontentloaded")
    page.wait_for_selector(f"#dsc-dataset-select option[value='{dataset_key}']", state="attached", timeout=25000)
    page.select_option("#dsc-dataset-select", dataset_key)
    if window is not None:
        page.click("#dsc-left-tabs .nav-link:has-text('Processing')")
        page.fill("#dsc-smooth-window", str(window))
        page.click("#dsc-smooth-apply-btn")
        # Applying pushes an undo snapshot — the undo button enabling proves
        # the draft now carries the new window.
        page.wait_for_selector("#dsc-undo-btn:not([disabled])", timeout=15000)
        expect(page.locator("#dsc-smooth-window")).to_have_value(str(window))
    page.click("#dsc-left-tabs .nav-link:has-text('Run')")
    page.wait_for_selector("#dsc-run-btn:not([disabled])", timeout=25000)
    assert page.input_value("#dsc-dataset-select") == dataset_key
    page.click("#dsc-run-btn")
    page.wait_for_selector(
        "#dsc-run-status .alert-success, #dsc-run-status [class*='success']",
        timeout=60000,
    )


def _normalize_id(value: str) -> str:
    """Strip run-specific hex/uuid/timestamp suffixes so artifacts diff cleanly."""
    return re.sub(r"[0-9a-f]{8,}|\d{8,}", "<id>", value)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_ftir_and_xrd_import_through_modality_picker(
    page, page_errors, live_server, ftir_csv, xrd_csv, e2e_artifact
):
    login(page, live_server, user="e2e-modality")
    ftir = _wizard_import(page, ftir_csv, "FTIR")
    xrd = _wizard_import(page, xrd_csv, "XRD")

    assert ftir["badge"] == "FTIR"
    assert xrd["badge"] == "XRD"
    assert ftir["axis_column"] == "Wavenumber (cm-1)"
    # The XRD preview normalizes the 2-theta header to its canonical unit label.
    assert xrd["axis_column"] == "2theta (deg)"
    assert "Wavenumber (cm-1)" in ftir["review_units"]
    assert "Absorbance" in ftir["review_units"]
    assert "2theta (deg)" in xrd["review_units"]
    assert "intensity" in xrd["review_units"].lower()
    assert "FTIR" in ftir["review_meta"]
    assert "XRD" in xrd["review_meta"]
    assert "Next step: run the FTIR analysis." in ftir["import_alert"]
    assert "Next step: run the XRD analysis." in xrd["import_alert"]
    # The import ends on a button into the technique's analysis page.
    assert ftir["cta_href"] == "/app/ftir"
    assert xrd["cta_href"] == "/app/xrd"
    assert ftir["thermal_fields_visible"] is False
    assert xrd["thermal_fields_visible"] is False
    # A wavelength kept at import is stated once, not raised as "not found".
    assert "wavelength metadata was not found" not in xrd["import_alert"]

    rows = _dataset_rows(page)
    ftir_row = _row_for(rows, "e2e_ftir")
    xrd_row = _row_for(rows, "e2e_xrd")
    assert ftir_row["data_type"] == "FTIR"
    assert xrd_row["data_type"] == "XRD"
    assert ftir_row["points"] == "360"
    assert xrd_row["points"] == "850"
    assert page_errors == [], page_errors

    e2e_artifact(
        {
            "ftir": {
                "badge": ftir["badge"],
                "axis_column": ftir["axis_column"],
                "import_alert": ftir["import_alert"].splitlines()[0],
                "table_row": {k: ftir_row[k] for k in ("data_type", "points")},
            },
            "xrd": {
                "badge": xrd["badge"],
                "axis_column": xrd["axis_column"],
                "import_alert": xrd["import_alert"].splitlines()[0],
                "table_row": {k: xrd_row[k] for k in ("data_type", "points")},
            },
        },
        page=page,
    )


def test_dataset_lifecycle_blank_metadata_active_switch_and_remove(
    page, page_errors, live_server, tmp_path, e2e_artifact
):
    login(page, live_server, user="e2e-lifecycle")
    first = _dsc_file(tmp_path, "e2e_life_a", 215.0)
    second = _dsc_file(tmp_path, "e2e_life_b", 180.0)
    imp_a = _wizard_import(page, first, "DSC")
    imp_b = _wizard_import(page, second, "DSC")

    # Wizard honesty: mass and heating rate are never pre-filled by the preview.
    for imp in (imp_a, imp_b):
        assert imp["mass_after_preview"] == ""
        assert imp["heating_rate_after_preview"] == ""
        assert imp["review_meta"].count("Not set") >= 2

    rows = _dataset_rows(page)
    key_a = _row_for(rows, "e2e_life_a")["key"]
    key_b = _row_for(rows, "e2e_life_b")["key"]

    # --- switch the active dataset to A; it must survive a reload.
    page.select_option("#active-dataset-select", key_a)
    expect(page.locator("#dataset-detail-panel h5").first).to_contain_text("e2e_life_a", timeout=15000)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector(f"#active-dataset-select option[value='{key_a}']", state="attached", timeout=25000)
    expect(page.locator("#active-dataset-select")).to_have_value(key_a, timeout=15000)
    expect(page.locator("#dataset-detail-panel h5").first).to_contain_text("e2e_life_a", timeout=15000)

    # --- the analysis page defaults to the active dataset.
    page.goto(f"{live_server}/app/dsc", wait_until="domcontentloaded")
    page.wait_for_selector(f"#dsc-dataset-select option[value='{key_a}']", state="attached", timeout=25000)
    expect(page.locator("#dsc-dataset-select")).to_have_value(key_a, timeout=15000)
    dsc_selected_label = page.evaluate(
        "(() => { const s = document.querySelector('#dsc-dataset-select');"
        " return s.options[s.selectedIndex].text; })()"
    )
    assert "e2e_life_a" in dsc_selected_label

    # --- remove the active dataset (A) from the workspace list.
    page.goto(f"{live_server}/app/", wait_until="domcontentloaded")
    page.wait_for_selector("#datasets-table >> text=e2e_life_a", timeout=25000)
    expect(page.locator("#active-dataset-select")).to_have_value(key_a, timeout=15000)
    page.click("#remove-dataset-btn")
    expect(page.locator("#dataset-action-status")).to_contain_text(
        f"Removed dataset: {key_a}", timeout=15000
    )
    expect(page.locator("#datasets-table")).not_to_contain_text("e2e_life_a", timeout=15000)
    remaining = _dataset_rows(page)
    assert [r["key"] for r in remaining] == [key_b]
    assert page_errors == [], page_errors

    e2e_artifact(
        {
            "mass_after_preview": [imp_a["mass_after_preview"], imp_b["mass_after_preview"]],
            "heating_rate_after_preview": [
                imp_a["heating_rate_after_preview"],
                imp_b["heating_rate_after_preview"],
            ],
            "active_after_reload": key_a,
            "dsc_page_selected": dsc_selected_label,
            "removed": key_a,
            "remaining_keys": [r["key"] for r in remaining],
        },
        page=page,
    )


def test_project_archive_save_new_workspace_and_load_roundtrip(
    page, page_errors, live_server, tmp_path, e2e_artifact
):
    login(page, live_server, user="e2e-archive")
    source = _dsc_file(tmp_path, "e2e_archive_dsc", 215.0)
    _wizard_import(page, source, "DSC")
    dataset_key = _row_for(_dataset_rows(page), "e2e_archive_dsc")["key"]
    _run_dsc(page, live_server, dataset_key)

    page.goto(f"{live_server}/app/project", wait_until="domcontentloaded")
    page.wait_for_selector("#project-results-table", timeout=25000)
    results_before = _dataset_rows(page, "#project-results-table")
    assert len(results_before) == 1
    result_id = results_before[0]["id"]
    assert results_before[0]["analysis_type"] == "DSC"
    assert results_before[0]["dataset_key"] == dataset_key

    # --- save the project archive (browser download).
    page.wait_for_selector("#save-project-btn:not([disabled])", timeout=25000)
    with page.expect_download(timeout=30000) as download_info:
        page.click("#save-project-btn")
    download = download_info.value
    archive_name = download.suggested_filename
    assert archive_name.endswith(".axisbench")
    archive_path = tmp_path / archive_name
    download.save_as(str(archive_path))
    assert archive_path.stat().st_size > 0

    # --- start a fresh workspace: data is gone.
    page.click("#new-workspace-btn")
    page.wait_for_selector("#project-confirm-actions:not([style*='none'])", timeout=15000)
    page.click("#project-confirm-btn")
    expect(page.locator("#load-project-output")).to_contain_text(
        "Started a fresh workspace.", timeout=15000
    )
    expect(page.locator("#project-datasets-table")).to_have_count(0, timeout=15000)
    expect(page.locator("#project-results-table")).to_have_count(0, timeout=15000)

    # --- load the archive back.
    page.set_input_files("#project-upload input[type='file']", str(archive_path))
    expect(page.locator("#selected-project-upload")).to_contain_text(archive_name, timeout=15000)
    page.click("#load-project-btn")
    page.wait_for_selector("#project-confirm-actions:not([style*='none'])", timeout=15000)
    page.click("#project-confirm-btn")
    expect(page.locator("#load-project-output")).to_contain_text(
        "Project loaded: 1 datasets, 1 results.", timeout=20000
    )
    page.wait_for_selector("#project-results-table", timeout=20000)
    datasets_after = _dataset_rows(page, "#project-datasets-table")
    results_after = _dataset_rows(page, "#project-results-table")
    assert [r["key"] for r in datasets_after] == [dataset_key]
    assert [r["id"] for r in results_after] == [result_id]
    assert results_after[0]["analysis_type"] == "DSC"
    assert page_errors == [], page_errors

    out_dir = e2e_artifact(
        {
            "archive_suffix": archive_path.suffix,
            "dataset_key": dataset_key,
            "result_id": _normalize_id(result_id),
            "after_load": {
                "datasets": [r["key"] for r in datasets_after],
                "results": [_normalize_id(r["id"]) for r in results_after],
                "result_types": [r["analysis_type"] for r in results_after],
            },
        },
        page=page,
    )
    (out_dir / "project.axisbench").write_bytes(archive_path.read_bytes())


def test_compare_recipe_diff_lists_smoothing_window_change(
    page, page_errors, live_server, tmp_path, e2e_artifact
):
    login(page, live_server, user="e2e-recipe")
    _wizard_import(page, _dsc_file(tmp_path, "e2e_recipe_a", 215.0), "DSC")
    _wizard_import(page, _dsc_file(tmp_path, "e2e_recipe_b", 220.0), "DSC")
    rows = _dataset_rows(page)
    key_a = _row_for(rows, "e2e_recipe_a")["key"]
    key_b = _row_for(rows, "e2e_recipe_b")["key"]

    _run_dsc(page, live_server, key_a)  # default Savitzky-Golay window (11)
    _run_dsc(page, live_server, key_b, window=25)

    # Select A while B's draft is still in the controls. Hold only the redraw:
    # neither the old recipe nor the old plot may be used for the new result.
    recipe_link = page.locator("#dsc-result-processing .recipe-download")
    use_in_report = page.locator("#dsc-figure-use-report-btn")
    expect(recipe_link).to_have_attribute("download", f"{key_b}.recipe.json", timeout=20000)
    expect(use_in_report).to_be_visible()
    page.click("#dsc-left-tabs .nav-link:has-text('Setup')")
    pending = []

    def is_redraw(request):
        return "_dash-update-component" in request.url and "dsc-result-processing.children" in request.post_data_json["output"]

    def delay_redraw(route):
        if is_redraw(route.request):
            pending.append(route)
        else:
            route.continue_()

    page.context.route("**/_dash-update-component*", delay_redraw)
    try:
        with page.expect_request(is_redraw, timeout=10000):
            page.select_option("#dsc-dataset-select", key_a)
        expect(page.locator(".ms-results-surface .dash-spinner")).to_be_in_viewport()
        expect(recipe_link).to_be_hidden()
        expect(use_in_report).to_be_hidden()
    finally:
        for route in pending:
            route.continue_()
        page.context.unroute("**/_dash-update-component*", delay_redraw)
    assert pending

    with page.expect_download() as download:
        recipe_link.click()
    exported = download.value.path().read_bytes()
    recipe = json.loads(exported)
    assert recipe["dataset_key"] == key_a
    assert recipe["parameters"]["signal_pipeline"]["smoothing"]["window_length"] == 11

    page.goto(f"{live_server}/app/compare", wait_until="domcontentloaded")
    # Options load asynchronously (results carrying a recorded recipe).
    page.wait_for_function(
        "[...document.querySelectorAll('#compare-recipe-left option')]"
        ".filter(o => o.value).length >= 2",
        timeout=25000,
    )
    options = page.evaluate(
        "[...document.querySelectorAll('#compare-recipe-left option')]"
        ".map(o => ({value: o.value, label: o.text}))"
    )
    left = [o["value"] for o in options if o["label"].endswith(f"· {key_a}")]
    right = [o["value"] for o in options if o["label"].endswith(f"· {key_b}")]
    assert len(left) == 1 and len(right) == 1, (key_a, key_b, options)
    left, right = left[0], right[0]
    page.select_option("#compare-recipe-left", left)
    page.select_option("#compare-recipe-right", right)
    page.click("#compare-recipe-diff-btn")
    page.wait_for_selector("#compare-recipe-diff-table", timeout=20000)
    diff_rows = _dataset_rows(page, "#compare-recipe-diff-table")
    window_rows = [r for r in diff_rows if r["path"].endswith("smoothing.window_length")]
    assert len(window_rows) == 1, diff_rows
    assert window_rows[0]["left"] == "11"
    assert window_rows[0]["right"] == "25"
    assert window_rows[0]["status"] == "changed"
    expect(page.locator("#compare-recipe-diff-output")).to_contain_text("parameter difference(s)")

    # Old numbers and input hashes must disappear when either side changes.
    page.select_option("#compare-recipe-right", left)
    expect(page.locator("#compare-recipe-diff-output")).to_be_empty()
    page.select_option("#compare-recipe-left", right)
    page.click("#compare-recipe-diff-btn")
    page.wait_for_selector("#compare-recipe-diff-table", timeout=15000)
    reverse = _dataset_rows(page, "#compare-recipe-diff-table")
    assert [(r["left"], r["right"]) for r in reverse if r["path"].endswith("smoothing.window_length")] == [("25", "11")]
    assert page_errors == [], page_errors

    out = e2e_artifact({"differences": diff_rows, "reversed": reverse, "exported_input": recipe["dataset_key"]}, page=page)
    (out / "recipe.json").write_bytes(exported)
