"""Browser E2E for the analysis tools: Kinetics, Peak Deconvolution, and the
spectral / XRD result plots (real Chromium + real server + mock login).

Each test uses its own mock user so workspaces never collide on the shared
session server, and ends by writing a result.json artifact whose numeric
fit/kinetics values are deterministic across reruns.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from e2e_helpers import login, run_analysis
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

_TESTS_DIR = str(Path(__file__).resolve().parents[1])
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from synthetic_samples import sample_for  # noqa: E402

# ---------------------------------------------------------------------------
# Local helpers
# ---------------------------------------------------------------------------


def _write_csv(path: Path, frame: pd.DataFrame) -> Path:
    path.write_text(frame.to_csv(index=False), encoding="utf-8")
    return path


def _import(page, base_url: str, file_path: Path, modality: str) -> None:
    """Six-step wizard import, with an exact modality-button selector.

    ``:has-text()`` on the modality cards can match another card's
    description, so the pattern-matching id is targeted directly. The home
    page is reloaded first: the wizard's pending-upload stores live in page
    memory, and a second upload in the same page can race the stale preview.
    """
    page.goto(f"{base_url}/app/", wait_until="domcontentloaded")
    page.wait_for_selector("#wizard-step-1", timeout=20000)
    page.click(f"[id*='modality-select'][id*='\"{modality}\"']")
    page.wait_for_selector("#wizard-step-2:not([style*='none'])", timeout=15000)
    page.set_input_files("#file-upload input[type='file']", str(file_path))
    page.wait_for_selector("#raw-preview-table", state="attached", timeout=20000)
    page.wait_for_selector("#step2-next-btn:not([disabled])", timeout=15000)
    page.click("#step2-next-btn")
    for step in (3, 4, 5):
        page.wait_for_selector(f"#wizard-step-{step}:not([style*='none'])", timeout=15000)
        page.click(f"#step{step}-next-btn")
    page.wait_for_selector("#wizard-step-6:not([style*='none'])", timeout=15000)
    page.click("#import-mapped-btn")
    page.wait_for_selector(f"#datasets-table >> text={file_path.stem}", timeout=20000)


def _select_option(page, dropdown_selector: str, text: str) -> None:
    page.click(dropdown_selector)
    option = page.locator(".dash-dropdown-option", has_text=text).first
    option.wait_for(state="visible", timeout=15000)
    try:
        option.click(timeout=5000)
    except PlaywrightTimeoutError:
        # The options popover can open partly below the viewport when the
        # dropdown sits low on the page; scrolling does not move a popover,
        # so Playwright refuses the click. Click the option element directly.
        option.evaluate("el => el.click()")
    page.keyboard.press("Escape")


def _plot_report(page, container: str) -> dict:
    """Box size and trace count of the Plotly graph inside ``container``."""
    return page.evaluate(
        """(sel) => {
            const plot = document.querySelector(sel + ' .js-plotly-plot');
            const svg = document.querySelector(sel + ' svg.main-svg');
            const box = (el) => {
              if (!el) return null;
              const r = el.getBoundingClientRect();
              return {width: r.width, height: r.height};
            };
            return {
              plot: box(plot),
              svg: box(svg),
              traces: plot && plot.data ? plot.data.length : 0,
              x_title: plot && plot.layout && plot.layout.xaxis && plot.layout.xaxis.title
                ? (plot.layout.xaxis.title.text || '') : '',
            };
        }""",
        container,
    )


def _table_rows(page, selector: str) -> list[list[str]]:
    return page.evaluate(
        """(sel) => Array.from(document.querySelectorAll(sel + ' tbody tr')).map(
            (tr) => Array.from(tr.querySelectorAll('td')).map((td) => td.innerText.trim())
        )""",
        selector,
    )


def _switch_locale(page, label: str) -> None:
    _select_option(page, "#locale-select", label)


def _nav_link_text(page, href: str) -> str:
    link = page.locator(f"#sidebar-inner a[href='{href}']")
    link.wait_for(state="visible", timeout=20000)
    # textContent: the badge is CSS-uppercased, innerText would be too.
    return link.text_content() or ""


# ---------------------------------------------------------------------------
# Preview modules: navigation, availability, locale
# ---------------------------------------------------------------------------


def test_preview_tools_nav_availability_and_locale(page, live_server, page_errors, e2e_artifact):
    """Kinetics + Deconvolution: sidebar link with Preview badge (EN/TR) under
    Analysis after XRD, pages reachable, run surface rendered (no disabled
    slot), and page chrome switches language."""
    login(page, live_server, user="e2e-tools-nav")
    page.wait_for_selector("#sidebar-inner a[href='/app/kinetics']", timeout=25000)

    # Sidebar order: Analysis section label, then XRD, then the preview tools.
    order = page.evaluate(
        """() => {
            const html = document.querySelector('#sidebar-inner').innerHTML;
            return {
              xrd: html.indexOf('href="/app/xrd"'),
              kinetics: html.indexOf('href="/app/kinetics"'),
              deconvolution: html.indexOf('href="/app/deconvolution"'),
              analysis: document.querySelector('#sidebar-inner').textContent.indexOf('Analysis'),
            };
        }"""
    )
    assert 0 <= order["xrd"] < order["kinetics"] < order["deconvolution"]
    assert order["analysis"] >= 0

    results: dict = {}
    for slug in ("kinetics", "deconvolution"):
        href = f"/app/{slug}"
        nav_en = _nav_link_text(page, href)
        assert "Preview" in nav_en
        page.click(f"#sidebar-inner a[href='{href}']")
        page.wait_for_url(f"{live_server}{href}*", timeout=20000)
        page.wait_for_selector(f"#{slug}-enabled-surface", timeout=25000)
        run_btn = page.locator(f"#{slug}-run-btn")
        run_btn.wait_for(state="visible", timeout=20000)
        page.wait_for_function(
            f"(document.querySelector('#{slug}-run-btn').innerText || '').trim().length > 0",
            timeout=20000,
        )
        assert page.locator(f"#{slug}-disabled-slot").count() == 0
        title_en = page.locator(f"#{slug}-setup-title").inner_text().strip()
        run_en = run_btn.inner_text().strip()
        results[slug] = {"nav_en": nav_en.strip(), "setup_title_en": title_en, "run_en": run_en}

    # Switch to Turkish on the deconvolution page and re-check both pages.
    _switch_locale(page, "Türkçe")
    page.wait_for_function(
        "(document.querySelector('#deconvolution-setup-title').innerText || '').trim() !== "
        f"{results['deconvolution']['setup_title_en']!r}",
        timeout=20000,
    )
    for slug in ("deconvolution", "kinetics"):
        href = f"/app/{slug}"
        if slug == "kinetics":
            page.click(f"#sidebar-inner a[href='{href}']")
            page.wait_for_url(f"{live_server}{href}*", timeout=20000)
            page.wait_for_selector("#kinetics-run-btn", state="visible", timeout=20000)
            page.wait_for_function(
                "(document.querySelector('#kinetics-setup-title').innerText || '').trim() !== "
                f"{results['kinetics']['setup_title_en']!r} && "
                "(document.querySelector('#kinetics-setup-title').innerText || '').trim() !== ''",
                timeout=20000,
            )
        nav_tr = _nav_link_text(page, href)
        assert "Önizleme" in nav_tr
        title_tr = page.locator(f"#{slug}-setup-title").inner_text().strip()
        run_tr = page.locator(f"#{slug}-run-btn").inner_text().strip()
        assert title_tr and title_tr != results[slug]["setup_title_en"]
        assert run_tr and run_tr != results[slug]["run_en"]
        results[slug].update({"nav_tr": nav_tr.strip(), "setup_title_tr": title_tr, "run_tr": run_tr})

    assert not page_errors, page_errors
    e2e_artifact(results, page=page)


# ---------------------------------------------------------------------------
# Kinetics: OFW run through the UI, persisted after reload
# ---------------------------------------------------------------------------


@pytest.fixture()
def tga_series(tmp_path) -> list[Path]:
    """Three deterministic TGA mass-loss steps (shifted like higher rates)."""
    paths = []
    temperature = np.linspace(30.0, 800.0, 300)
    for center in (400, 430, 460):
        mass = 100.0 - 60.0 / (1.0 + np.exp(-(temperature - center) / 45.0))
        frame = pd.DataFrame(
            {"Temperature (°C)": np.round(temperature, 4), "Mass (%)": np.round(mass, 4)}
        )
        paths.append(_write_csv(tmp_path / f"e2e_kin_tga_{center}.csv", frame))
    return paths


def _kinetics_snapshot(page) -> dict:
    page.wait_for_selector("#kinetics-result-figure .js-plotly-plot", state="visible", timeout=90000)
    page.wait_for_selector("#kinetics-result-table tbody tr", timeout=30000)
    plot = _plot_report(page, "#kinetics-result-figure")
    rows = _table_rows(page, "#kinetics-result-table")
    return {"plot": plot, "rows": rows}


@pytest.mark.parametrize("method", ["ofw", "vyazovkin"])
def test_kinetics_ofw_run_renders_and_rehydrates(
    page, live_server, tga_series, page_errors, e2e_artifact, method
):
    login(page, live_server, user=f"e2e-kinetics-{method}")
    for path in tga_series:
        _import(page, live_server, path, "TGA")

    page.goto(f"{live_server}/app/kinetics", wait_until="domcontentloaded")
    page.wait_for_selector("#kinetics-method", state="visible", timeout=30000)
    page.click(f"#kinetics-method input[value='{method}']")
    for path in tga_series:
        _select_option(page, "#kinetics-dataset-select", path.stem)
        page.wait_for_timeout(300)
    page.wait_for_function(
        "document.querySelectorAll('#kinetics-dataset-inputs input[type=\"number\"]').length >= 3",
        timeout=20000,
    )
    # Each dataset row also carries the event-window bounds; target the rate fields.
    rate_inputs = page.locator("#kinetics-dataset-inputs input[id*='kinetics-rate-input']")
    for idx, rate in enumerate(("5", "10", "20")):
        rate_inputs.nth(idx).fill(rate)
    page.click("#kinetics-run-btn")

    first = _kinetics_snapshot(page)
    status = page.locator("#kinetics-run-status").inner_text()
    assert first["plot"]["traces"] > 0
    assert first["plot"]["plot"]["width"] > 300 and first["plot"]["plot"]["height"] > 300
    assert len(first["rows"]) >= 1

    # Hydration: a full reload must reopen the saved workspace result.
    page.reload(wait_until="domcontentloaded")
    second = _kinetics_snapshot(page)
    assert second["plot"]["traces"] > 0
    assert second["rows"] == first["rows"]

    ea_by_alpha = {row[0]: row[1] for row in first["rows"]}
    numeric_ea = [float(v) for v in ea_by_alpha.values() if re.fullmatch(r"-?\d+(\.\d+)?", v)]
    assert numeric_ea, first["rows"]
    assert all(v > 0 for v in numeric_ea)

    assert not page_errors, page_errors
    e2e_artifact(
        {
            "method": method,
            "heating_rates": [5.0, 10.0, 20.0],
            "run_status": status.strip(),
            "trace_count": first["plot"]["traces"],
            "plot_box_over_300px": True,
            "row_count": len(first["rows"]),
            "ea_kj_mol_by_alpha": ea_by_alpha,
            "table_rows": first["rows"],
            "rows_identical_after_reload": second["rows"] == first["rows"],
        },
        page=page,
    )


# ---------------------------------------------------------------------------
# Deconvolution: thermal 2-peak fit, guesses, range, hydration
# ---------------------------------------------------------------------------


@pytest.fixture()
def two_peak_dsc(tmp_path) -> Path:
    temperature = np.linspace(50.0, 250.0, 400)
    signal = 2.0 * np.exp(-0.5 * ((temperature - 120.0) / 8.0) ** 2) + 1.5 * np.exp(
        -0.5 * ((temperature - 170.0) / 10.0) ** 2
    )
    frame = pd.DataFrame(
        {"Temperature": np.round(temperature, 4), "HeatFlow": np.round(signal, 6)}
    )
    return _write_csv(tmp_path / "e2e_deconv_dsc.csv", frame)


def _guess_input_count(page) -> int:
    return page.locator("input[id*='deconvolution-guess-center']").count()


def _toggle_guesses(page, expected: int) -> None:
    page.click("#deconvolution-use-guesses input")
    page.wait_for_function(
        f"document.querySelectorAll(\"input[id*='deconvolution-guess-center']\").length === {expected}",
        timeout=15000,
    )


def _fill_guesses(page) -> None:
    centers = page.locator("input[id*='deconvolution-guess-center']")
    sigmas = page.locator("input[id*='deconvolution-guess-sigma']")
    centers.nth(0).fill("120")
    sigmas.nth(0).fill("8")
    centers.nth(1).fill("170")
    sigmas.nth(1).fill("10")


def _select_deconv_dataset(page, name: str) -> None:
    # The status panel shows the resolved axis unit once a dataset is chosen
    # (a placeholder "no dataset" text is present before that).
    _select_option(page, "#deconvolution-dataset-select", name)
    page.wait_for_function(
        "(() => { const t = (document.querySelector('#deconvolution-dataset-status') || {}).innerText"
        " || ''; return t.includes('°C') || t.includes('cm'); })()",
        timeout=20000,
    )
    page.wait_for_timeout(800)


def _wait_saved(page) -> str:
    page.wait_for_function(
        "((document.querySelector('#deconvolution-run-status') || {}).innerText || '')"
        ".toLowerCase().includes('saved')",
        timeout=120000,
    )
    return page.locator("#deconvolution-run-status").inner_text().strip()


def _deconv_snapshot(page) -> dict:
    page.wait_for_selector(
        "#deconvolution-result-figure .js-plotly-plot", state="visible", timeout=120000
    )
    page.wait_for_selector("#deconvolution-result-table tbody tr", timeout=30000)
    page.wait_for_timeout(500)
    return {
        "plot": _plot_report(page, "#deconvolution-result-figure"),
        "residual_plots": page.locator("#deconvolution-result-residual .js-plotly-plot").count(),
        "rows": _table_rows(page, "#deconvolution-result-table"),
        "header": page.locator("#deconvolution-result-table thead").inner_text(),
        "metrics": page.locator("#deconvolution-result-metrics").inner_text(),
        "scientific": page.evaluate(
            "(document.querySelector('#deconvolution-result-scientific') || {}).textContent || ''"
        ),
    }


def test_deconvolution_thermal_fit_range_and_hydration(
    page, live_server, two_peak_dsc, page_errors, e2e_artifact
):
    login(page, live_server, user="e2e-deconvolution")
    _import(page, live_server, two_peak_dsc, "DSC")
    # A stable DSC run provides the baseline-corrected basis.
    run_analysis(page, live_server, "dsc")

    page.goto(f"{live_server}/app/deconvolution", wait_until="domcontentloaded")
    page.wait_for_selector("#deconvolution-dataset-select", state="visible", timeout=30000)
    _select_deconv_dataset(page, two_peak_dsc.stem)
    dataset_status = page.locator("#deconvolution-dataset-status").inner_text()
    assert "°C" in dataset_status

    _select_option(page, "#deconvolution-basis-select", "Baseline-corrected")
    page.wait_for_timeout(600)
    page.fill("#deconvolution-n-peaks", "2")
    page.keyboard.press("Tab")

    # Initial guesses: rows appear when enabled, disappear when disabled.
    guesses_before = _guess_input_count(page)
    _toggle_guesses(page, 2)
    _toggle_guesses(page, 0)
    _toggle_guesses(page, 2)
    _fill_guesses(page)

    page.click("#deconvolution-run-btn")
    first = _deconv_snapshot(page)
    assert first["plot"]["plot"]["width"] > 200 and first["plot"]["plot"]["height"] > 200
    assert first["plot"]["traces"] > 0
    assert first["residual_plots"] == 1
    assert len(first["rows"]) == 2
    assert "integrated amplitude" in first["header"].lower()
    assert "fwhm" in first["header"].lower()
    assert "unweighted sse / dof" in first["metrics"].lower()
    assert "not a measurement-uncertainty-weighted" in first["scientific"].lower()
    centers = sorted(float(row[1]) for row in first["rows"])
    assert centers[0] == pytest.approx(120.0, abs=3.0)
    assert centers[1] == pytest.approx(170.0, abs=3.0)
    basis_match = re.search(r"signal_basis:\s*(\S+)", first["scientific"])
    assert basis_match and basis_match.group(1) != "raw"

    # Hydration: a hard reload re-renders the saved result without a re-fit.
    page.reload(wait_until="domcontentloaded")
    second = _deconv_snapshot(page)
    assert second["rows"] == first["rows"]
    assert second["residual_plots"] == 1

    # Range panel: hidden until the switch is on; a restricted run persists
    # the realized domain inside the requested window.
    range_hidden_before = not page.locator("#deconvolution-range-min").is_visible()
    _select_deconv_dataset(page, two_peak_dsc.stem)
    _toggle_guesses(page, 2)
    _fill_guesses(page)
    page.click("#deconvolution-use-range input")
    page.locator("#deconvolution-range-min").wait_for(state="visible", timeout=10000)
    range_visible = page.locator("#deconvolution-range-max").is_visible()
    page.fill("#deconvolution-range-min", "100")
    page.fill("#deconvolution-range-max", "200")
    page.click("#deconvolution-run-btn")
    range_status = _wait_saved(page)
    assert range_hidden_before and range_visible

    page.reload(wait_until="domcontentloaded")
    third = _deconv_snapshot(page)
    range_match = re.search(r"selected_range:\s*\[([^\]]+)\]", third["scientific"])
    assert range_match, third["scientific"]
    selected = [float(v) for v in range_match.group(1).split(",")]
    assert 100.0 <= selected[0] <= 101.0
    assert 199.0 <= selected[1] <= 200.0
    assert len(third["rows"]) == 2

    assert not page_errors, page_errors
    e2e_artifact(
        {
            "dataset_status": dataset_status.strip(),
            "guess_inputs_when_disabled": guesses_before,
            "signal_basis": basis_match.group(1),
            "fit_rows": first["rows"],
            "fit_centers": centers,
            "trace_count": first["plot"]["traces"],
            "residual_plots": first["residual_plots"],
            "rows_identical_after_reload": second["rows"] == first["rows"],
            "range_status": range_status,
            "range_selected": selected,
            "range_fit_rows": third["rows"],
        },
        page=page,
    )


# ---------------------------------------------------------------------------
# Spectral + XRD result plots
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("modality", ["FTIR", "RAMAN", "XRD"])
def test_spectral_and_xrd_result_plot_visible(
    page, live_server, modality, page_errors, e2e_artifact
):
    slug = modality.lower()
    sample, _ = sample_for(modality)
    login(page, live_server, user=f"e2e-plot-{slug}")
    _import(page, live_server, sample, modality)
    run_analysis(page, live_server, slug)

    container = f"#{slug}-result-figure"
    page.wait_for_selector(f"{container} .js-plotly-plot", state="visible", timeout=60000)
    page.wait_for_selector(f"{container} svg.main-svg", state="visible", timeout=30000)
    page.wait_for_timeout(500)
    report = _plot_report(page, container)
    assert report["traces"] > 0
    assert report["plot"]["width"] > 300 and report["plot"]["height"] > 300
    assert report["svg"]["width"] > 300 and report["svg"]["height"] > 300

    assert not page_errors, page_errors
    e2e_artifact(
        {
            "modality": modality,
            "sample": sample.name,
            "trace_count": report["traces"],
            "plot_box_over_300px": True,
            "x_axis_title": report["x_title"],
        },
        page=page,
    )
