import sqlite3

import pytest

from core.preset_store import (
    MAX_PRESETS_PER_ANALYSIS,
    PRESET_EXPORT_FORMAT,
    PRESET_EXPORT_VERSION,
    PRESETS_ARCHIVE_FORMAT,
    PRESETS_ARCHIVE_VERSION,
    PresetLimitError,
    PresetStoreError,
    count_presets,
    delete_preset,
    export_preset,
    export_presets_document,
    import_preset,
    list_presets,
    load_preset,
    restore_presets,
    save_preset,
)
from core.processing_schema import ensure_processing_payload


def _payload(analysis_type: str, workflow_template_id: str) -> dict:
    processing = ensure_processing_payload(
        analysis_type=analysis_type,
        workflow_template=workflow_template_id,
    )
    return {
        "workflow_template_id": workflow_template_id,
        "processing": processing,
    }


def test_preset_store_crud_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))

    save_preset("XRD", "xrd-default", _payload("XRD", "xrd.general"))
    save_preset("XRD", "xrd-screening", _payload("XRD", "xrd.phase_screening"))

    items = list_presets("XRD")
    names = {item["preset_name"] for item in items}
    assert names == {"xrd-default", "xrd-screening"}
    assert count_presets("XRD") == 2

    loaded = load_preset("XRD", "xrd-default")
    assert loaded is not None
    assert loaded["workflow_template_id"] == "xrd.general"
    assert loaded["processing"]["workflow_template_id"] == "xrd.general"

    assert delete_preset("XRD", "xrd-default") is True
    assert delete_preset("XRD", "xrd-default") is False
    assert count_presets("XRD") == 1


def test_preset_store_enforces_per_analysis_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))

    for index in range(MAX_PRESETS_PER_ANALYSIS):
        save_preset("DSC", f"preset-{index}", _payload("DSC", "dsc.general"))

    assert count_presets("DSC") == MAX_PRESETS_PER_ANALYSIS
    with pytest.raises(PresetLimitError):
        save_preset("DSC", "preset-overflow", _payload("DSC", "dsc.general"))


def test_preset_store_same_name_updates_without_increasing_count(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))

    for index in range(MAX_PRESETS_PER_ANALYSIS):
        save_preset("TGA", f"preset-{index}", _payload("TGA", "tga.general"))

    # Same-name save must update existing row, not consume another slot.
    save_preset("TGA", "preset-0", _payload("TGA", "tga.multi_step_decomposition"))

    assert count_presets("TGA") == MAX_PRESETS_PER_ANALYSIS
    loaded = load_preset("TGA", "preset-0")
    assert loaded is not None
    assert loaded["workflow_template_id"] == "tga.multi_step_decomposition"


def test_preset_store_rejects_invalid_payload(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))

    with pytest.raises(PresetStoreError):
        save_preset("FTIR", "bad", None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# PR-24: portable preset export/import + atomic archive restore
# ---------------------------------------------------------------------------


def _member_entry(analysis_type: str, preset_name: str, workflow_template_id: str) -> dict:
    """Archive/restore-shape preset entry (as found in presets.json)."""
    payload = _payload(analysis_type, workflow_template_id)
    return {
        "analysis_type": analysis_type,
        "preset_name": preset_name,
        "workflow_template_id": payload["workflow_template_id"],
        "processing": payload["processing"],
    }


def test_preset_export_document_is_self_describing(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    save_preset("DSC", "dsc-lab", _payload("DSC", "dsc.general"))

    document = export_preset("DSC", "dsc-lab")

    assert document is not None
    assert document["format"] == PRESET_EXPORT_FORMAT
    assert document["preset_export_version"] == PRESET_EXPORT_VERSION
    assert document["analysis_type"] == "DSC"
    assert document["preset_name"] == "dsc-lab"
    assert document["workflow_template_id"] == "dsc.general"
    assert document["processing"]["workflow_template_id"] == "dsc.general"
    assert document["exported_at"]
    assert document["app_version"]


def test_preset_export_import_lossless_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    save_preset("TGA", "tga-slow", _payload("TGA", "tga.multi_step_decomposition"))
    original = load_preset("TGA", "tga-slow")

    document = export_preset("TGA", "tga-slow")
    delete_preset("TGA", "tga-slow")

    result = import_preset(document)
    assert result["analysis_type"] == "TGA"
    assert result["requested_name"] == "tga-slow"
    assert result["preset_name"] == "tga-slow"
    assert result["renamed"] is False

    restored = load_preset("TGA", "tga-slow")
    assert restored == original


@pytest.mark.parametrize(
    "document",
    [
        "not-a-dict",
        {"format": "other.format", "preset_export_version": PRESET_EXPORT_VERSION},
        {"format": PRESET_EXPORT_FORMAT, "preset_export_version": 999},
        {
            "format": PRESET_EXPORT_FORMAT,
            "preset_export_version": PRESET_EXPORT_VERSION,
            "analysis_type": "NOPE",
            "preset_name": "x",
            "workflow_template_id": "dsc.general",
            "processing": {},
        },
        {
            "format": PRESET_EXPORT_FORMAT,
            "preset_export_version": PRESET_EXPORT_VERSION,
            "analysis_type": "DSC",
            "preset_name": "   ",
            "workflow_template_id": "dsc.general",
            "processing": {},
        },
        {
            "format": PRESET_EXPORT_FORMAT,
            "preset_export_version": PRESET_EXPORT_VERSION,
            "analysis_type": "DSC",
            "preset_name": "x",
            "workflow_template_id": "dsc.general",
            "processing": "not-a-dict",
        },
        {
            "format": PRESET_EXPORT_FORMAT,
            "preset_export_version": PRESET_EXPORT_VERSION,
            "analysis_type": "DSC",
            "preset_name": "x" * 90,  # exceeds the 80-char preset-name limit
            "workflow_template_id": "dsc.general",
            "processing": {},
        },
    ],
)
def test_preset_import_rejects_invalid_documents(tmp_path, monkeypatch, document):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    with pytest.raises(PresetStoreError):
        import_preset(document)
    assert count_presets("DSC") == 0


def test_preset_import_collision_renames_deterministically(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    save_preset("DSC", "alpha", _payload("DSC", "dsc.general"))
    document = export_preset("DSC", "alpha")

    first = import_preset(document)
    assert first["renamed"] is True
    assert first["requested_name"] == "alpha"
    assert first["preset_name"] == "alpha (imported)"

    second = import_preset(document)
    assert second["renamed"] is True
    assert second["preset_name"] == "alpha (imported 2)"

    # The pre-existing preset was never overwritten.
    assert load_preset("DSC", "alpha")["workflow_template_id"] == "dsc.general"
    assert load_preset("DSC", "alpha (imported)") is not None
    assert load_preset("DSC", "alpha (imported 2)") is not None


def test_export_presets_document_covers_all_analysis_types(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    save_preset("DSC", "d1", _payload("DSC", "dsc.general"))
    save_preset("RAMAN", "r1", _payload("RAMAN", "raman.general"))

    document = export_presets_document()
    assert document["format"] == PRESETS_ARCHIVE_FORMAT
    assert document["presets_export_version"] == PRESETS_ARCHIVE_VERSION
    names = {(e["analysis_type"], e["preset_name"]) for e in document["presets"]}
    assert ("DSC", "d1") in names
    assert ("RAMAN", "r1") in names


def test_restore_presets_is_atomic_on_invalid_entry(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    entries = [
        _member_entry("DSC", "good", "dsc.general"),
        {
            "analysis_type": "DSC",
            "preset_name": "broken",
            "workflow_template_id": "dsc.general",
            "processing": "corrupted",  # non-dict processing fails entry validation
        },
    ]
    with pytest.raises(PresetStoreError):
        restore_presets(entries)
    # All-or-nothing: the valid entry was never applied.
    assert count_presets("DSC") == 0


def test_restore_presets_collision_rename_and_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    save_preset("TGA", "shared", _payload("TGA", "tga.general"))

    summary = restore_presets(
        [
            _member_entry("TGA", "shared", "tga.multi_step_decomposition"),
            _member_entry("TGA", "fresh", "tga.general"),
        ]
    )

    assert summary["restored"] == 2
    applied_names = {item["preset_name"] for item in summary["applied"]}
    assert applied_names == {"shared (imported)", "fresh"}
    assert summary["collisions"] == [
        {
            "analysis_type": "TGA",
            "requested_name": "shared",
            "preset_name": "shared (imported)",
            "reason": "name_conflict",
        }
    ]
    # Existing preset untouched; renamed incoming carries the new payload.
    assert load_preset("TGA", "shared")["workflow_template_id"] == "tga.general"
    assert load_preset("TGA", "shared (imported)")["workflow_template_id"] == "tga.multi_step_decomposition"


def test_restore_presets_enforces_per_analysis_limit_atomically(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    for index in range(MAX_PRESETS_PER_ANALYSIS - 1):
        save_preset("XRD", f"existing-{index}", _payload("XRD", "xrd.general"))

    # Two incoming presets cannot fit into one remaining slot — whole restore fails.
    with pytest.raises(PresetLimitError):
        restore_presets(
            [
                _member_entry("XRD", "incoming-1", "xrd.general"),
                _member_entry("XRD", "incoming-2", "xrd.phase_screening"),
            ]
        )
    assert count_presets("XRD") == MAX_PRESETS_PER_ANALYSIS - 1
    assert load_preset("XRD", "incoming-1") is None


def test_restore_presets_rejects_duplicate_identity_in_set(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    entries = [
        _member_entry("FTIR", "dup", "ftir.general"),
        _member_entry("FTIR", "dup", "ftir.functional_groups"),
    ]
    with pytest.raises(PresetStoreError, match="duplicate"):
        restore_presets(entries)
    assert count_presets("FTIR") == 0


def test_restore_presets_empty_set_is_noop(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    summary = restore_presets([])
    assert summary == {"restored": 0, "applied": [], "collisions": []}


def test_store_operations_close_their_sqlite_connection(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    opened = []
    real_connect = sqlite3.connect

    def recording_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        opened.append(conn)
        return conn

    monkeypatch.setattr("core.preset_store.sqlite3.connect", recording_connect)

    save_preset("DSC", "closing", _payload("DSC", "dsc.general"))
    list_presets("DSC")

    assert opened
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")
