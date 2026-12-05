import hashlib
import io
import json
import zipfile

import numpy as np
import pandas as pd
import pytest

from core.data_io import ThermalDataset
from core.dsc_processor import GlassTransition
from core.peak_analysis import ThermalPeak
from core.preset_store import (
    MAX_PRESETS_PER_ANALYSIS,
    count_presets,
    delete_preset,
    load_preset,
    save_preset,
)
from core.processing_schema import ensure_processing_payload, update_method_context, update_processing_step
from core.provenance import build_calibration_reference_context
from core.project_io import (
    ACCEPTED_PROJECT_EXTENSIONS,
    LEGACY_PROJECT_EXTENSIONS,
    PROJECT_EXTENSION,
    commit_pending_preset_restore,
    is_project_archive_filename,
    load_project_archive,
    save_project_archive,
)
from core.result_serialization import serialize_dsc_result, serialize_tga_result
from core.tga_processor import MassLossStep, TGAResult
from utils.license_manager import APP_VERSION as LICENSE_APP_VERSION


@pytest.mark.parametrize("budget", ["compressed", "expanded", "members"])
def test_project_archive_rejects_resource_exhaustion_before_loading(monkeypatch, budget):
    """Bound uploaded bytes, ZIP expansion and member count before loading.

    Use real archives and small budgets so a regression cannot exhaust the
    test runner. Even an unused member must count toward the expansion limit.
    """
    import core.project_io as project_io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps({"datasets": []}))
        archive.writestr("results.json", "{}")
        archive.writestr("history.json", "[]")
        archive.writestr("unused.bin", b"\0" * 65536)
    limits = {
        "compressed": ("MAX_PROJECT_ARCHIVE_BYTES", 32),
        "expanded": ("MAX_PROJECT_EXPANDED_BYTES", 1024),
        "members": ("MAX_PROJECT_ARCHIVE_MEMBERS", 3),
    }
    name, value = limits[budget]
    monkeypatch.setattr(project_io, name, value, raising=False)
    with pytest.raises(ValueError, match="Project archive exceeds"):
        load_project_archive(buffer.getvalue())


def _make_tga_dataset(temperature_range, tga_signal):
    return ThermalDataset(
        data=pd.DataFrame({"temperature": temperature_range, "signal": tga_signal}),
        metadata={
            "sample_name": "SyntheticTGA",
            "sample_mass": 10.0,
            "heating_rate": 20.0,
            "instrument": "TestInstrument",
        },
        data_type="TGA",
        units={"temperature": "degC", "signal": "%"},
        original_columns={"temperature": "temperature", "signal": "signal"},
        file_path="",
    )


def _make_peak():
    return ThermalPeak(
        peak_index=10,
        peak_temperature=250.0,
        peak_signal=2.0,
        onset_temperature=245.0,
        endset_temperature=255.0,
        area=12.3,
        fwhm=4.5,
        peak_type="endotherm",
        height=1.9,
    )


def _make_tg():
    # PR-9: a bare step is never a ΔCp; corrected values carry a basis.
    return GlassTransition(
        tg_midpoint=120.0,
        tg_onset=115.0,
        tg_endset=125.0,
        heat_flow_step=0.12,
    )


def _make_tga_result(dataset, tga_signal):
    return TGAResult(
        steps=[
            MassLossStep(
                onset_temperature=140.0,
                endset_temperature=180.0,
                midpoint_temperature=155.0,
                mass_loss_percent=12.0,
                mass_loss_mg=1.2,
                residual_percent=88.0,
                dtg_peak_temperature=155.0,
            )
        ],
        dtg_peaks=[],
        dtg_signal=np.zeros_like(tga_signal),
        smoothed_signal=tga_signal,
        total_mass_loss_percent=12.0,
        residue_percent=88.0,
        metadata=dataset.metadata,
    )


def test_project_archive_round_trip_restores_stable_state(thermal_dataset, temperature_range, tga_signal):
    tga_dataset = _make_tga_dataset(temperature_range, tga_signal)
    peak = _make_peak()
    tg = _make_tg()
    tga_result = _make_tga_result(tga_dataset, tga_signal)
    dsc_processing = ensure_processing_payload(
        analysis_type="DSC",
        workflow_template="dsc.polymer_tg",
        workflow_template_label="Polymer Tg",
    )
    dsc_processing = update_processing_step(dsc_processing, "baseline", {"method": "asls"})
    dsc_processing = update_method_context(
        dsc_processing,
        build_calibration_reference_context(
            dataset=thermal_dataset,
            analysis_type="DSC",
            reference_temperature_c=peak.peak_temperature,
        ),
        analysis_type="DSC",
    )
    tga_processing = ensure_processing_payload(
        analysis_type="TGA",
        workflow_template="tga.general",
        workflow_template_label="General TGA",
    )
    tga_processing = update_processing_step(tga_processing, "step_detection", {"method": "savgol"})
    tga_processing = update_method_context(
        tga_processing,
        build_calibration_reference_context(
            dataset=tga_dataset,
            analysis_type="TGA",
            reference_temperature_c=tga_result.steps[0].midpoint_temperature,
        ),
        analysis_type="TGA",
    )

    dsc_record = serialize_dsc_result(
        "synthetic_dsc",
        thermal_dataset,
        [peak],
        glass_transitions=[tg],
        artifacts={"figure_keys": ["DSC Analysis - synthetic_dsc"]},
        processing=dsc_processing,
        provenance={"saved_at_utc": "2026-03-07T10:02:00+00:00", "app_version": "2.0"},
        validation={"status": "warn", "issues": [], "warnings": ["Calibration identifier is not recorded for this DSC dataset."]},
        review={"commercial_scope": "stable_dsc"},
    )
    tga_record = serialize_tga_result(
        "synthetic_tga",
        tga_dataset,
        tga_result,
        artifacts={"figure_keys": ["TGA Analysis - synthetic_tga"]},
        processing=tga_processing,
        provenance={"saved_at_utc": "2026-03-07T10:03:00+00:00", "app_version": "2.0"},
        validation={"status": "warn", "issues": [], "warnings": ["Atmosphere is not recorded for this TGA dataset."]},
        review={"commercial_scope": "stable_tga"},
    )

    session_state = {
        "datasets": {
            "synthetic_dsc": thermal_dataset,
            "synthetic_tga": tga_dataset,
        },
        "active_dataset": "synthetic_tga",
        "results": {
            dsc_record["id"]: dsc_record,
            tga_record["id"]: tga_record,
        },
        "figures": {
            "DSC Analysis - synthetic_dsc": b"fake-dsc-png",
            "TGA Analysis - synthetic_tga": b"fake-tga-png",
            "Comparison Workspace - DSC": b"fake-compare-png",
        },
        "analysis_history": [
            {"step_number": 1, "timestamp": "10:00:00", "action": "Data Loaded", "details": "demo", "page": "Import Data"}
        ],
        "branding": {
            "report_title": "Acme Thermal Report",
            "company_name": "Acme Lab",
            "lab_name": "Polymer Lab",
            "analyst_name": "Ada",
            "report_notes": "Release batch passes overlay check.",
            "logo_bytes": b"fake-logo",
            "logo_name": "logo.png",
        },
        "comparison_workspace": {
            "analysis_type": "DSC",
            "selected_datasets": ["synthetic_dsc", "synthetic_tga"],
            "notes": "Synthetic comparison notes",
            "figure_key": "Comparison Workspace - DSC",
            "saved_at": "2026-03-07T10:05:00",
            "batch_run_id": "batch_dsc_20260307_demo",
            "batch_template_id": "dsc.polymer_tg",
            "batch_template_label": "Polymer Tg",
            "batch_completed_at": "2026-03-07T10:06:00",
            "batch_summary": [
                {
                    "dataset_key": "synthetic_dsc",
                    "sample_name": "SyntheticDSC",
                    "workflow_template": "Polymer Tg",
                    "execution_status": "saved",
                    "validation_status": "warn",
                    "calibration_state": "missing_calibration",
                    "reference_state": "reference_out_of_window",
                    "result_id": "dsc_synthetic_dsc",
                    "error_id": "",
                }
            ],
            "batch_result_ids": ["dsc_synthetic_dsc", "tga_synthetic_tga"],
            "batch_last_feedback": {"total": 2, "saved": 2, "blocked": 0, "failed": 0},
        },
        "dsc_state_synthetic_dsc": {
            "smoothed": thermal_dataset.data["signal"].values,
            "baseline": np.zeros(len(thermal_dataset.data)),
            "corrected": thermal_dataset.data["signal"].values,
            "peaks": [peak],
            "glass_transitions": [tg],
            "processor": None,
            "processing": dsc_processing,
        },
        "tga_state_synthetic_tga": {
            "smoothed": tga_signal,
            "dtg": np.zeros_like(tga_signal),
            "tga_result": tga_result,
            "processing": tga_processing,
        },
    }

    archive_bytes = save_project_archive(session_state)
    restored = load_project_archive(io.BytesIO(archive_bytes))

    assert set(restored["datasets"].keys()) == {"synthetic_dsc", "synthetic_tga"}
    assert restored["active_dataset"] == "synthetic_tga"
    assert set(restored["results"].keys()) == {"dsc_synthetic_dsc", "tga_synthetic_tga"}
    assert restored["figures"]["DSC Analysis - synthetic_dsc"] == b"fake-dsc-png"
    assert restored["figures"]["Comparison Workspace - DSC"] == b"fake-compare-png"
    assert len(restored["analysis_history"]) == 1
    assert restored["branding"]["company_name"] == "Acme Lab"
    assert restored["branding"]["logo_bytes"] == b"fake-logo"
    assert restored["comparison_workspace"]["notes"] == "Synthetic comparison notes"
    assert restored["comparison_workspace"]["batch_run_id"] == "batch_dsc_20260307_demo"
    assert restored["comparison_workspace"]["batch_summary"][0]["result_id"] == "dsc_synthetic_dsc"
    assert restored["comparison_workspace"]["batch_result_ids"] == ["dsc_synthetic_dsc", "tga_synthetic_tga"]
    assert restored["comparison_workspace"]["batch_last_feedback"]["saved"] == 2
    assert restored["results"]["dsc_synthetic_dsc"]["processing"]["workflow_template"] == "Polymer Tg"
    assert restored["results"]["dsc_synthetic_dsc"]["processing"]["workflow_template_id"] == "dsc.polymer_tg"
    assert restored["results"]["dsc_synthetic_dsc"]["processing"]["method_context"]["reference_state"] == "reference_out_of_window"
    assert restored["results"]["dsc_synthetic_dsc"]["provenance"]["app_version"] == "2.0"
    assert restored["results"]["tga_synthetic_tga"]["review"]["commercial_scope"] == "stable_tga"
    assert restored["dsc_state_synthetic_dsc"]["peaks"][0].peak_temperature == pytest.approx(250.0)
    assert restored["dsc_state_synthetic_dsc"]["processing"]["workflow_template"] == "Polymer Tg"
    assert restored["dsc_state_synthetic_dsc"]["processing"]["workflow_template_id"] == "dsc.polymer_tg"
    assert restored["tga_state_synthetic_tga"]["processing"]["workflow_template"] == "General TGA"
    assert restored["tga_state_synthetic_tga"]["processing"]["workflow_template_id"] == "tga.general"
    assert restored["tga_state_synthetic_tga"]["processing"]["method_context"]["reference_state"] == "reference_out_of_window"
    assert restored["dsc_state_synthetic_dsc"]["glass_transitions"][0].tg_midpoint == pytest.approx(120.0)
    assert restored["tga_state_synthetic_tga"]["tga_result"] is not None
    assert restored["tga_state_synthetic_tga"]["tga_result"].steps[0].mass_loss_percent == pytest.approx(12.0)


def test_load_project_archive_missing_manifest_raises():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("results.json", json.dumps({}))
        archive.writestr("history.json", json.dumps([]))
    buffer.seek(0)

    with pytest.raises(ValueError, match="manifest.json"):
        load_project_archive(buffer)


def test_load_project_archive_duplicate_dataset_key_raises():
    manifest = {
        "app_version": "1.1",
        "created_at": "2026-03-07T12:00:00",
        "updated_at": "2026-03-07T12:00:00",
        "active_dataset": None,
        "datasets": [
            {
                "key": "duplicate",
                "archive_path": "datasets/a.csv",
                "display_name": "duplicate",
                "data_type": "DSC",
                "units": {"temperature": "degC", "signal": "mW/mg"},
                "original_columns": {"temperature": "temperature", "signal": "signal"},
                "metadata": {},
                "file_path": "",
            },
            {
                "key": "duplicate",
                "archive_path": "datasets/b.csv",
                "display_name": "duplicate",
                "data_type": "DSC",
                "units": {"temperature": "degC", "signal": "mW/mg"},
                "original_columns": {"temperature": "temperature", "signal": "signal"},
                "metadata": {},
                "file_path": "",
            },
        ],
        "analysis_states": {"dsc": {}, "tga": {}},
        "figure_files": {},
    }

    csv_bytes = pd.DataFrame({"temperature": [1, 2], "signal": [3, 4]}).to_csv(index=False).encode("utf-8")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("results.json", json.dumps({}))
        archive.writestr("history.json", json.dumps([]))
        archive.writestr("datasets/a.csv", csv_bytes)
        archive.writestr("datasets/b.csv", csv_bytes)
    buffer.seek(0)

    with pytest.raises(ValueError, match="Duplicate dataset key"):
        load_project_archive(buffer)


# ---------------------------------------------------------------------------
# PR-21 archive v2: schema versioning, member checksums, raw bytes, curves
# ---------------------------------------------------------------------------


def _archive_members(archive_bytes):
    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    return members, json.loads(members["manifest.json"].decode("utf-8"))


def _rebuild_archive(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    buffer.seek(0)
    return buffer


def _v2_session_state(thermal_dataset, raw_bytes=None):
    dataset = thermal_dataset.copy()
    dataset.metadata.setdefault("file_name", "synthetic_dsc.csv")
    dataset.file_path = "synthetic_dsc.csv"
    dataset.raw_bytes = raw_bytes
    return {
        "datasets": {"synthetic_dsc": dataset},
        "active_dataset": "synthetic_dsc",
        "results": {},
        "figures": {},
        "analysis_history": [],
        "dsc_state_synthetic_dsc": {
            "smoothed": dataset.data["signal"].values,
            "baseline": np.zeros(len(dataset.data)),
            "corrected": dataset.data["signal"].values * 0.5,
            "peaks": [],
            "glass_transitions": [],
            "processing": {},
        },
    }


def test_archive_v2_manifest_covers_every_non_manifest_member(thermal_dataset):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, manifest = _archive_members(archive_bytes)

    assert manifest["archive_schema_version"] == 2
    # app_version stays as provenance only.
    assert manifest["app_version"] == LICENSE_APP_VERSION

    checksums = manifest["member_checksums"]
    # A member never vouches for itself: manifest.json is not self-hashed.
    assert "manifest.json" not in checksums
    assert set(checksums) == set(members) - {"manifest.json"}
    for name, digest in checksums.items():
        assert hashlib.sha256(members[name]).hexdigest() == digest


def test_raw_bytes_round_trip_byte_identical_and_hash_verified(thermal_dataset):
    # Non-UTF-8 bytes prove the payload is stored verbatim, not re-encoded.
    raw = b"\xff\xfebinary header\r\nTemp,DSC\r\n25,0.1\r\n"
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset, raw_bytes=raw))
    members, manifest = _archive_members(archive_bytes)

    entry = manifest["datasets"][0]
    assert entry["raw_state"] == "stored"
    raw_file = entry["raw_file"]
    assert raw_file and raw_file.startswith("raw/")
    assert members[raw_file] == raw
    assert manifest["member_checksums"][raw_file] == hashlib.sha256(raw).hexdigest()

    restored = load_project_archive(io.BytesIO(archive_bytes))
    restored_dataset = restored["datasets"]["synthetic_dsc"]
    assert restored_dataset.raw_bytes == raw


def test_dataset_without_raw_bytes_records_absence_explicitly(thermal_dataset):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    _, manifest = _archive_members(archive_bytes)

    entry = manifest["datasets"][0]
    assert entry["raw_file"] is None
    assert entry["raw_state"] == "unavailable"

    restored = load_project_archive(io.BytesIO(archive_bytes))
    assert restored["datasets"]["synthetic_dsc"].raw_bytes is None


def test_tampered_member_rejected(thermal_dataset):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, _ = _archive_members(archive_bytes)
    victim = next(name for name in members if name.startswith("datasets/"))
    corrupted = bytearray(members[victim])
    corrupted[0] ^= 0xFF
    members[victim] = bytes(corrupted)

    with pytest.raises(ValueError, match="Checksum mismatch"):
        load_project_archive(_rebuild_archive(members))


def test_missing_member_rejected(thermal_dataset):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, _ = _archive_members(archive_bytes)
    victim = next(name for name in members if name.startswith("datasets/"))
    del members[victim]

    with pytest.raises(ValueError, match="missing"):
        load_project_archive(_rebuild_archive(members))


def test_uncovered_member_rejected(thermal_dataset):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, _ = _archive_members(archive_bytes)
    members["smuggled.bin"] = b"not-in-checksums"

    with pytest.raises(ValueError, match="not covered"):
        load_project_archive(_rebuild_archive(members))


def test_v2_manifest_without_checksums_rejected(thermal_dataset):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, manifest = _archive_members(archive_bytes)
    manifest.pop("member_checksums")
    members["manifest.json"] = json.dumps(manifest).encode("utf-8")

    with pytest.raises(ValueError, match="member_checksums"):
        load_project_archive(_rebuild_archive(members))


def test_unversioned_archive_loads_via_v1_migration(thermal_dataset):
    # Legacy v1 shape: no archive_schema_version, no member_checksums.
    dataset = thermal_dataset.copy()
    manifest = {
        "app_version": "1.1",
        "created_at": "2026-03-07T12:00:00",
        "updated_at": "2026-03-07T12:00:00",
        "active_dataset": "legacy",
        "datasets": [
            {
                "key": "legacy",
                "archive_path": "datasets/legacy.csv",
                "display_name": "legacy.csv",
                "data_type": "DSC",
                "units": dataset.units,
                "original_columns": dataset.original_columns,
                "metadata": dataset.metadata,
                "file_path": "legacy.csv",
            }
        ],
        "analysis_states": {"dsc": {}, "tga": {}},
        "figure_files": {},
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("results.json", json.dumps({}))
        archive.writestr("history.json", json.dumps([]))
        archive.writestr("datasets/legacy.csv", dataset.data.to_csv(index=False).encode("utf-8"))
    buffer.seek(0)

    restored = load_project_archive(buffer)
    assert set(restored["datasets"]) == {"legacy"}
    assert restored["datasets"]["legacy"].raw_bytes is None
    assert restored["active_dataset"] == "legacy"


def test_future_schema_version_gated_with_clear_error(thermal_dataset):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, manifest = _archive_members(archive_bytes)
    manifest["archive_schema_version"] = 99
    members["manifest.json"] = json.dumps(manifest).encode("utf-8")

    with pytest.raises(ValueError, match="archive_schema_version 99"):
        load_project_archive(_rebuild_archive(members))


def test_future_schema_version_fails_before_results_parse():
    """Schema gate runs before results/history parsing: a future-version
    archive with malformed results.json must fail with the version error,
    not a JSON parse complaint."""
    members = {
        "manifest.json": json.dumps(
            {
                "archive_schema_version": 99,
                "app_version": "2.0",
                "datasets": [],
                "member_checksums": {"results.json": "0" * 64, "history.json": "0" * 64},
            }
        ).encode("utf-8"),
        "results.json": b"{not valid json",
        "history.json": b"[]",
    }

    with pytest.raises(ValueError, match="Unsupported archive_schema_version 99"):
        load_project_archive(_rebuild_archive(members))


def test_v2_checksum_failure_fails_before_results_parse(thermal_dataset):
    """Integrity beats parsing: a tampered results.json must fail the
    checksum gate, never reach the JSON parser."""
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, _ = _archive_members(archive_bytes)
    members["results.json"] = b"{not valid json"

    with pytest.raises(ValueError, match="Checksum mismatch"):
        load_project_archive(_rebuild_archive(members))


@pytest.mark.parametrize("bad_version", ["not-a-version", 0, -3])
def test_invalid_schema_version_rejected(thermal_dataset, bad_version):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, manifest = _archive_members(archive_bytes)
    manifest["archive_schema_version"] = bad_version
    members["manifest.json"] = json.dumps(manifest).encode("utf-8")

    with pytest.raises(ValueError, match="invalid archive_schema_version"):
        load_project_archive(_rebuild_archive(members))


def test_derived_curves_export_is_opt_in_and_attached(thermal_dataset):
    state = _v2_session_state(thermal_dataset)

    default_members, default_manifest = _archive_members(save_project_archive(state))
    assert not any(name.startswith("curves/") for name in default_members)
    assert "curve_file" not in default_manifest["analysis_states"]["dsc"]["synthetic_dsc"]

    archive_bytes = save_project_archive(state, include_derived_curves=True)
    members, manifest = _archive_members(archive_bytes)

    dsc_entry = manifest["analysis_states"]["dsc"]["synthetic_dsc"]
    curve_file = dsc_entry["curve_file"]
    assert curve_file.startswith("curves/dsc_")
    # The curve member is covered by member checksums like every other member.
    assert manifest["member_checksums"][curve_file] == hashlib.sha256(members[curve_file]).hexdigest()

    # Exact content: columns mirror the serialized derived curves verbatim.
    curve_frame = pd.read_csv(io.BytesIO(members[curve_file]))
    assert list(curve_frame.columns) == ["smoothed", "baseline", "corrected"]
    np.testing.assert_allclose(curve_frame["smoothed"].to_numpy(), state["dsc_state_synthetic_dsc"]["smoothed"])
    np.testing.assert_allclose(curve_frame["corrected"].to_numpy(), state["dsc_state_synthetic_dsc"]["corrected"])

    # Derived curves never leak into the base dataset CSV.
    dataset_csv = next(name for name in members if name.startswith("datasets/"))
    dataset_frame = pd.read_csv(io.BytesIO(members[dataset_csv]))
    assert not {"smoothed", "baseline", "corrected"} & set(dataset_frame.columns)

    restored = load_project_archive(io.BytesIO(archive_bytes))
    restored_state = restored["dsc_state_synthetic_dsc"]
    assert restored_state["curve_file"] == curve_file
    np.testing.assert_allclose(
        restored_state["derived_curves"]["smoothed"],
        state["dsc_state_synthetic_dsc"]["smoothed"],
    )


def test_derived_curve_member_missing_rejected(thermal_dataset):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset), include_derived_curves=True)
    members, manifest = _archive_members(archive_bytes)
    curve_file = manifest["analysis_states"]["dsc"]["synthetic_dsc"]["curve_file"]

    # Removing the member is caught by checksum coverage.
    dropped = dict(members)
    del dropped[curve_file]
    with pytest.raises(ValueError, match="missing"):
        load_project_archive(_rebuild_archive(dropped))

    # A manifest that references a curve member the checksums do not know
    # fails as uncovered (member rewritten + checksums updated to drop it).
    members[curve_file] = b"tampered"
    manifest["member_checksums"].pop(curve_file)
    members["manifest.json"] = json.dumps(manifest).encode("utf-8")
    with pytest.raises(ValueError, match="not covered"):
        load_project_archive(_rebuild_archive(members))


# ---------------------------------------------------------------------------
# PR-24: presets.json member — presets travel inside project archives
# ---------------------------------------------------------------------------


def _preset_payload(analysis_type, workflow_template_id):
    processing = ensure_processing_payload(
        analysis_type=analysis_type,
        workflow_template=workflow_template_id,
    )
    return {"workflow_template_id": workflow_template_id, "processing": processing}


def test_presets_member_written_and_checksum_covered(thermal_dataset):
    save_preset("DSC", "arch-preset", _preset_payload("DSC", "dsc.general"))

    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, manifest = _archive_members(archive_bytes)

    assert "presets.json" in members
    assert manifest["member_checksums"]["presets.json"] == hashlib.sha256(members["presets.json"]).hexdigest()

    document = json.loads(members["presets.json"].decode("utf-8"))
    assert document["format"] == "materialscope.processing-presets"
    assert document["presets_export_version"] == 1
    names = {(e["analysis_type"], e["preset_name"]) for e in document["presets"]}
    assert ("DSC", "arch-preset") in names


def test_presets_member_restored_on_load(thermal_dataset):
    save_preset("DSC", "restore-me", _preset_payload("DSC", "dsc.general"))
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    delete_preset("DSC", "restore-me")
    assert count_presets("DSC") == 0

    restored = load_project_archive(io.BytesIO(archive_bytes))

    # Deferred-commit contract: load alone does not mutate the store.
    assert count_presets("DSC") == 0
    assert restored["presets_restore_plan"]
    summary = commit_pending_preset_restore(restored)
    assert summary["restored"] == 1
    assert summary["collisions"] == []
    assert summary["applied"][0]["preset_name"] == "restore-me"
    assert load_preset("DSC", "restore-me")["workflow_template_id"] == "dsc.general"


def test_presets_restore_collision_renames_and_reports(thermal_dataset):
    save_preset("DSC", "collide", _preset_payload("DSC", "dsc.general"))
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))

    # "collide" still exists -> incoming archived preset must never overwrite it.
    restored = load_project_archive(io.BytesIO(archive_bytes))

    summary = commit_pending_preset_restore(restored)
    assert summary["restored"] == 1
    assert summary["applied"][0]["preset_name"] == "collide (imported)"
    assert summary["collisions"] == [
        {
            "analysis_type": "DSC",
            "requested_name": "collide",
            "preset_name": "collide (imported)",
            "reason": "name_conflict",
        }
    ]
    assert load_preset("DSC", "collide") is not None
    assert load_preset("DSC", "collide (imported)") is not None


def test_presets_restore_numeric_suffix_when_imported_name_taken(thermal_dataset):
    save_preset("DSC", "dup", _preset_payload("DSC", "dsc.general"))
    save_preset("DSC", "dup (imported)", _preset_payload("DSC", "dsc.polymer_tg"))
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))

    # Archive carries "dup" and "dup (imported)" and BOTH still exist in the
    # store.  Deterministic outcome (entries are applied in sorted order):
    # archived "dup" collides, "dup (imported)" is already taken, so it lands
    # on "dup (imported 2)"; archived "dup (imported)" collides as-is and is
    # renamed by the same rule.
    restored = load_project_archive(io.BytesIO(archive_bytes))

    applied = {item["requested_name"]: item["preset_name"] for item in commit_pending_preset_restore(restored)["applied"]}
    assert applied == {"dup": "dup (imported 2)", "dup (imported)": "dup (imported) (imported)"}
    assert load_preset("DSC", "dup")["workflow_template_id"] == "dsc.general"
    assert load_preset("DSC", "dup (imported)")["workflow_template_id"] == "dsc.polymer_tg"
    assert load_preset("DSC", "dup (imported 2)") is not None
    assert load_preset("DSC", "dup (imported) (imported)") is not None


def test_presets_member_invalid_entry_fails_atomically(thermal_dataset):
    save_preset("DSC", "kept", _preset_payload("DSC", "dsc.general"))
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, manifest = _archive_members(archive_bytes)

    document = json.loads(members["presets.json"].decode("utf-8"))
    document["presets"].append(
        {
            "analysis_type": "DSC",
            "preset_name": "broken",
            "workflow_template_id": "dsc.general",
            "processing": "corrupted",  # non-dict processing fails entry validation
        }
    )
    members["presets.json"] = json.dumps(document).encode("utf-8")
    manifest["member_checksums"]["presets.json"] = hashlib.sha256(members["presets.json"]).hexdigest()
    members["manifest.json"] = json.dumps(manifest).encode("utf-8")

    with pytest.raises(ValueError, match="presets"):
        load_project_archive(_rebuild_archive(members))

    # Atomic: the valid archived preset was not applied either.
    assert count_presets("DSC") == 1
    assert load_preset("DSC", "kept") is not None


def test_presets_restore_limit_violation_fails_load_atomically(thermal_dataset):
    save_preset("DSC", "archived", _preset_payload("DSC", "dsc.general"))
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))

    # Store is at capacity (including "archived"): the incoming preset would
    # need an 11th slot even after renames -> whole preset restore fails.
    for index in range(MAX_PRESETS_PER_ANALYSIS - 1):
        save_preset("DSC", f"filler-{index}", _preset_payload("DSC", "dsc.general"))
    assert count_presets("DSC") == MAX_PRESETS_PER_ANALYSIS

    with pytest.raises(ValueError, match="limit"):
        load_project_archive(io.BytesIO(archive_bytes))
    assert count_presets("DSC") == MAX_PRESETS_PER_ANALYSIS


def test_v2_archive_without_presets_member_loads_unchanged(thermal_dataset):
    archive_bytes = save_project_archive(_v2_session_state(thermal_dataset))
    members, manifest = _archive_members(archive_bytes)

    # Simulate a pre-PR-24 v2 archive: drop the member and its checksum entry.
    del members["presets.json"]
    manifest["member_checksums"].pop("presets.json")
    members["manifest.json"] = json.dumps(manifest).encode("utf-8")

    restored = load_project_archive(_rebuild_archive(members))
    assert set(restored["datasets"]) == {"synthetic_dsc"}
    # Absence means no presets to restore — not an error, and nothing pending.
    assert "presets_restore_plan" not in restored
    assert commit_pending_preset_restore(restored) is None


# --- Archive file extension (AxisBench rename) -------------------------------
# New downloads are ``.axisbench``.  Archives users downloaded under the old
# product names (``.scopezip``, ``.thermozip``) must keep opening: a user never
# loses access to their own results.


def test_new_archives_use_axisbench_extension():
    assert PROJECT_EXTENSION == ".axisbench"
    assert set(LEGACY_PROJECT_EXTENSIONS) == {".scopezip", ".thermozip"}
    assert ACCEPTED_PROJECT_EXTENSIONS[0] == PROJECT_EXTENSION


@pytest.mark.parametrize(
    "file_name",
    [
        "axisbench_project.axisbench",
        "Thesis Run 3.AXISBENCH",
        "materialscope_project.scopezip",
        "old.SCOPEZIP",
        "thermo_project.thermozip",
    ],
)
def test_current_and_legacy_archive_names_accepted(file_name):
    assert is_project_archive_filename(file_name)


@pytest.mark.parametrize("file_name", [None, "", "project.zip", "project.axisbench.txt", "scopezip", "run.csv"])
def test_non_archive_names_rejected(file_name):
    assert not is_project_archive_filename(file_name)


def test_axisbench_archive_round_trips_from_disk(tmp_path, thermal_dataset):
    archive_path = tmp_path / f"axisbench_project{PROJECT_EXTENSION}"
    raw = b"raw,run\n1,2\n"
    archive_path.write_bytes(save_project_archive(_v2_session_state(thermal_dataset, raw_bytes=raw)))

    assert is_project_archive_filename(archive_path.name)
    with archive_path.open("rb") as handle:
        restored = load_project_archive(handle)

    assert set(restored["datasets"]) == {"synthetic_dsc"}
    assert restored["active_dataset"] == "synthetic_dsc"
    assert restored["datasets"]["synthetic_dsc"].raw_bytes == raw
    assert "dsc_state_synthetic_dsc" in restored


@pytest.mark.parametrize("legacy_extension", [".scopezip", ".thermozip"])
def test_legacy_named_archive_still_imports(tmp_path, thermal_dataset, legacy_extension):
    # An archive downloaded before the rename: same zip format, old file name,
    # older app_version provenance.
    archive_path = tmp_path / f"materialscope_project{legacy_extension}"
    archive_path.write_bytes(save_project_archive(_v2_session_state(thermal_dataset), app_version="1.1"))

    assert is_project_archive_filename(archive_path.name)
    with archive_path.open("rb") as handle:
        restored = load_project_archive(handle)

    assert set(restored["datasets"]) == {"synthetic_dsc"}
    assert restored["active_dataset"] == "synthetic_dsc"
    assert "dsc_state_synthetic_dsc" in restored
