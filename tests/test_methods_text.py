"""Methods text built from saved results (core.methods_text).

The paragraphs are pasted into papers, so every failure is a false statement in print.
Ways it could go wrong, each covered below:

- a parameter is stated that the record does not carry (an invented default);
- a point-count window is stated when a physical window (°C for TGA, ° 2θ for XRD) set
  the width at run time, or an even window is stated that the filter widened by one;
- a step is described as applied when the run skipped it (DSC mass normalization of an
  already specific signal, a suppressed spectral baseline, skipped normalization, a
  disabled XRD baseline);
- matching is claimed when the library was unavailable, a library is named that no
  reported candidate came from, a version is attached to the wrong library, or an
  uncited/user-supplied library gets a citation;
- references are duplicated across results, or placeholders (None, nan) leak into text;
- an unsupported or empty record raises instead of producing nothing.

Records come from real ``execute_batch_template`` runs on the shared synthetic fixtures.
"""

from __future__ import annotations

import copy

import pytest

from core.batch_runner import execute_batch_template
from core.methods_text import build_methods_text, record_methods
from core.open_reference_pack import OPENSPECY_CITATION
from tests.test_batch_runner import _make_spectral_dataset, _make_tga_dataset, _make_xrd_dataset


def _run(dataset, analysis_type, template, **kwargs):
    outcome = execute_batch_template(
        dataset_key=f"methods_{analysis_type.lower()}",
        dataset=dataset,
        analysis_type=analysis_type,
        workflow_template_id=template,
        app_version="2.4.0",
        **kwargs,
    )
    assert outcome["status"] == "saved"
    return outcome["record"]


def _hosted(record, rows):
    """The same result as if its candidates had come from the hosted library."""
    record = copy.deepcopy(record)
    for row, (provider, version) in zip(record["rows"], rows):
        row["library_provider"] = provider
        row["library_package"] = f"{provider.lower()}_ftir_{version}"
        row["library_version"] = version
        row["reference_metadata"] = {"provider": provider, "package_version": version}
    record["rows"] = record["rows"][: len(rows)]
    record["summary"]["library_result_source"] = "cloud_search"
    return record


@pytest.fixture
def ftir_record():
    return _run(_make_spectral_dataset(analysis_type="FTIR"), "FTIR", "ftir.general")


def test_dsc_paragraph_states_only_recorded_processing(thermal_dataset):
    record = _run(thermal_dataset.copy(), "DSC", "dsc.general")

    paragraph, references = record_methods(record)

    # The fixture is already in mW/mg, so the run skipped mass normalization.
    assert record["processing"]["signal_pipeline"]["normalization"]["applied"] is False
    assert paragraph == (
        "DSC curves were smoothed with a Savitzky–Golay filter (11-point window, polynomial order 3) "
        "and baseline-corrected with a standard-deviation-distribution baseline "
        "in AxisBench (version 2.4.0; https://github.com/0xkaiken/AxisBench)."
    )
    assert references == ["AxisBench, version 2.4.0. https://github.com/0xkaiken/AxisBench"]


def test_dsc_mass_normalization_is_stated_when_the_run_applied_it(thermal_dataset):
    dataset = thermal_dataset.copy()
    dataset.units["signal"] = "mW"

    paragraph, _ = record_methods(_run(dataset, "DSC", "dsc.general"))

    assert "and normalized to sample mass (5 mg) in AxisBench" in paragraph


def test_tga_states_the_celsius_window_that_set_the_width_not_the_point_count(temperature_range, tga_signal):
    record = _run(_make_tga_dataset(temperature_range, tga_signal), "TGA", "tga.general")

    paragraph, _ = record_methods(record)

    assert record["processing"]["signal_pipeline"]["smoothing"]["window_length"] == 11
    assert paragraph == (
        "TGA curves were smoothed with a Savitzky–Golay filter (12 °C window, polynomial order 3) "
        "in AxisBench (version 2.4.0; https://github.com/0xkaiken/AxisBench). "
        "Mass-loss steps were located from peaks of the derivative (DTG) curve; "
        "steps below 0.5% mass loss were not reported."
    )


def test_ftir_names_each_matched_library_with_its_own_version_and_citation(ftir_record):
    record = _hosted(ftir_record, [("OpenSpecy", "2026.09.28"), ("RRUFF", "2025.11.02")])

    paragraph, references = record_methods(record)

    assert paragraph == (
        "FTIR spectra were smoothed with a moving average (11-point window), baseline-corrected with "
        "a linear baseline between the end points and vector-normalized (unit L2 norm) "
        "in AxisBench (version 2.4.0; https://github.com/0xkaiken/AxisBench). "
        "Each spectrum was matched against the Open Specy (Cowger et al., 2021; version 2026.09.28) "
        "and RRUFF (Lafuente et al., 2015; version 2025.11.02) reference libraries by cosine similarity "
        "(minimum match score 0.45)."
    )
    assert OPENSPECY_CITATION in references
    assert any(entry.startswith("Lafuente B, Downs RT, Yang H, Stone N (2015)") for entry in references)


def test_only_libraries_of_reported_candidates_are_named(ftir_record):
    record = _hosted(ftir_record, [("OpenSpecy", "2026.09.28")])

    paragraph, references = record_methods(record)

    assert "the Open Specy (Cowger et al., 2021; version 2026.09.28) reference library by" in paragraph
    assert "RRUFF" not in paragraph
    assert not any("Lafuente" in entry for entry in references)


def test_library_without_a_recorded_citation_is_named_but_not_cited(ftir_record):
    record = _hosted(ftir_record, [("Demo Spectral", "1.0")])

    paragraph, references = record_methods(record)

    assert "matched against the Demo Spectral (version 1.0) reference library" in paragraph
    assert references == ["AxisBench, version 2.4.0. https://github.com/0xkaiken/AxisBench"]


def test_dataset_supplied_references_are_described_without_a_library_citation(ftir_record):
    paragraph, references = record_methods(ftir_record)

    assert "matched against 2 reference entries supplied with the dataset by cosine similarity" in paragraph
    assert references == ["AxisBench, version 2.4.0. https://github.com/0xkaiken/AxisBench"]


def test_no_matching_claim_when_the_library_was_unavailable(ftir_record):
    record = _hosted(ftir_record, [("OpenSpecy", "2026.09.28")])
    record["summary"]["match_status"] = "library_unavailable"

    paragraph, references = record_methods(record)

    assert "matched" not in paragraph
    assert OPENSPECY_CITATION not in references


def test_raman_omits_a_suppressed_baseline_and_a_skipped_normalization():
    record = _run(_make_spectral_dataset(analysis_type="RAMAN"), "RAMAN", "raman.general")
    assert "normalized by standard normal variate (SNV)" in record_methods(record)[0]

    record["validation"]["warnings"] += [
        "RAMAN baseline estimation was suppressed because the fit was implausible: variance grew.",
        "RAMAN normalization was skipped: Signal has zero range; normalization skipped.",
    ]
    paragraph, _ = record_methods(record)

    assert paragraph.startswith(
        "Raman spectra were smoothed with a moving average (9-point window) in AxisBench (version 2.4.0;"
    )
    assert "baseline" not in paragraph
    assert "SNV" not in paragraph


def test_xrd_states_degree_windows_wavelength_and_matching_settings():
    record = _run(_make_xrd_dataset(), "XRD", "xrd.general")
    record = _hosted(record, [("COD", "2026.08.01")])

    paragraph, references = record_methods(record)

    assert paragraph == (
        "XRD patterns (λ = 1.5406 Å) were smoothed with a Savitzky–Golay filter "
        "(0.2° 2θ window, 5 points, polynomial order 3) and baseline-corrected with a rolling-minimum "
        "baseline (3° 2θ window) in AxisBench (version 2.4.0; https://github.com/0xkaiken/AxisBench). "
        "Diffraction peaks were located with the SciPy find_peaks routine. "
        "Peak lists were matched against the Crystallography Open Database "
        "(Gražulis et al., 2009; version 2026.08.01) reference library by intensity-weighted "
        "peak-position overlap (position tolerance 0.28° 2θ; fitted zero offset up to 0.3°; "
        "minimum match score 0.42)."
    )
    assert any(entry.startswith("Gražulis S et al. (2009)") for entry in references)


def test_xrd_disabled_baseline_is_not_described():
    record = _run(
        _make_xrd_dataset(),
        "XRD",
        "xrd.general",
        existing_processing={"signal_pipeline": {"baseline": {"method": "none"}}},
    )

    paragraph, _ = record_methods(record)

    assert "baseline" not in paragraph
    assert "smoothed with a Savitzky–Golay filter" in paragraph


def test_even_or_missing_windows_and_placeholder_values_are_left_out(ftir_record):
    record = copy.deepcopy(ftir_record)
    record["processing"]["signal_pipeline"]["smoothing"] = {"method": "savgol", "window_length": 10, "polyorder": None}
    record["processing"]["signal_pipeline"]["normalization"] = {"method": "nan"}
    record["processing"]["method_context"]["matching_minimum_score"] = None
    record["processing"]["analysis_steps"]["similarity_matching"] = {"metric": "unknown_metric"}

    paragraph, _ = record_methods(record)

    assert "smoothed with a Savitzky–Golay filter and baseline-corrected with a linear baseline" in paragraph
    assert paragraph.endswith("matched against 2 reference entries supplied with the dataset.")
    for placeholder in ("None", "nan", "10-point", "unknown"):
        assert placeholder not in paragraph


def test_several_results_share_one_reference_list_without_duplicates(ftir_record, temperature_range, tga_signal):
    first = _hosted(ftir_record, [("OpenSpecy", "2026.09.28"), ("RRUFF", "2025.11.02")])
    second = _hosted(ftir_record, [("RRUFF", "2025.11.02")])
    tga = _run(_make_tga_dataset(temperature_range, tga_signal), "TGA", "tga.general")

    methods = build_methods_text([first, second, tga, first])

    assert len(methods.paragraphs) == 3
    assert methods.references == (
        "AxisBench, version 2.4.0. https://github.com/0xkaiken/AxisBench",
        OPENSPECY_CITATION,
        methods.references[2],
    )
    assert methods.references[2].startswith("Lafuente")
    text = methods.as_text()
    assert text.count(OPENSPECY_CITATION) == 1
    assert "\n\nReferences\n" in text


def test_api_text_and_report_methods_section_carry_the_same_paragraph(thermal_dataset):
    """The copy block and the DOCX/PDF section show one text; the section stays out unless asked for."""
    import base64
    import io

    from docx import Document
    from fastapi.testclient import TestClient

    from backend.app import create_app
    from tests.test_backend_exports import _headers, _seed_workspace_with_result

    client = TestClient(create_app(api_token="exports-token"))
    project_id, result_id = _seed_workspace_with_result(client, thermal_dataset)
    body = {"selected_result_ids": [result_id]}

    methods = client.post(f"/workspace/{project_id}/exports/methods-text", headers=_headers(), json=body)
    assert methods.status_code == 200
    payload = methods.json()
    assert payload["included_result_ids"] == [result_id]
    (paragraph,) = payload["paragraphs"]
    assert paragraph.startswith("DSC curves were smoothed with a Savitzky–Golay filter")
    assert payload["text"].startswith(paragraph)

    def docx_text(**options) -> str:
        response = client.post(f"/workspace/{project_id}/exports/report-docx", headers=_headers(), json={**body, **options})
        assert response.status_code == 200
        document = Document(io.BytesIO(base64.b64decode(response.json()["artifact_base64"])))
        return "\n".join(item.text for item in document.paragraphs)

    assert paragraph not in docx_text()
    with_methods = docx_text(include_methods=True)
    assert "\nMethods\n" in with_methods and paragraph in with_methods
    assert "Methods References" in with_methods

    pypdf = pytest.importorskip("pypdf")
    pytest.importorskip("reportlab")
    pdf = client.post(f"/workspace/{project_id}/exports/report-pdf", headers=_headers(), json={**body, "include_methods": True})
    assert pdf.status_code == 200
    pages = pypdf.PdfReader(io.BytesIO(base64.b64decode(pdf.json()["artifact_base64"]))).pages
    extracted = " ".join(" ".join((page.extract_text() or "").split()) for page in pages)
    assert "Methods References" in extracted
    assert "baseline-corrected with a standard-deviation-distribution baseline" in extracted


@pytest.mark.parametrize("record", [None, {}, {"analysis_type": "KISSINGER"}, {"analysis_type": "FTIR"}])
def test_unsupported_or_empty_records_produce_nothing_or_only_the_software(record):
    paragraph, references = record_methods(record)
    methods = build_methods_text([record])

    if record and record.get("analysis_type") == "FTIR":
        assert paragraph == "FTIR spectra were processed in AxisBench (https://github.com/0xkaiken/AxisBench)."
        assert references == ["AxisBench. https://github.com/0xkaiken/AxisBench"]
    else:
        assert (paragraph, references) == ("", [])
        assert methods.empty and methods.as_text() == ""
