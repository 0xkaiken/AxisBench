from __future__ import annotations

import pytest

from core.modalities.registry import require_stable_modality, stable_analysis_types
from core.modalities.state_keys import analysis_state_key


def _assert_lifecycle_surface(adapter) -> None:
    for name in (
        "import_data",
        "preprocess",
        "analyze",
        "serialize",
        "report_context",
        "is_dataset_eligible",
        "run",
    ):
        assert hasattr(adapter, name), f"Adapter missing lifecycle hook: {name}"


def test_require_stable_modality_returns_registered_specs_with_contract_surface():
    for analysis_type in stable_analysis_types():
        spec = require_stable_modality(analysis_type)
        assert spec.analysis_type == analysis_type
        assert spec.stable is True
        assert spec.default_workflow_template_id
        _assert_lifecycle_surface(spec.adapter)


def test_require_stable_modality_rejects_unsupported_types():
    with pytest.raises(ValueError, match="Unsupported stable analysis_type"):
        require_stable_modality("XRF")


def test_state_key_mapping_is_centralized_and_deterministic():
    assert analysis_state_key("DSC", "run_1") == "dsc_state_run_1"
    assert analysis_state_key("DTA", "run_2") == "dta_state_run_2"
    assert analysis_state_key("FTIR", "run_3") == "ftir_state_run_3"
    assert analysis_state_key("RAMAN", "run_4") == "raman_state_run_4"
    assert analysis_state_key("TGA", "run_5") == "tga_state_run_5"
    assert analysis_state_key("XRD", "run_6") == "xrd_state_run_6"

    with pytest.raises(ValueError, match="Unsupported stable analysis_type"):
        analysis_state_key("XRF", "run_7")


@pytest.mark.parametrize(
    ("analysis_type", "dataset_type", "expected"),
    (
        ("DSC", "DSC", True),
        ("DSC", "DTA", True),
        ("DSC", "UNKNOWN", True),
        ("DSC", "TGA", False),
        ("DTA", "DTA", True),
        ("DTA", "UNKNOWN", True),
        ("DTA", "DSC", False),
        ("DTA", "TGA", False),
        ("FTIR", "FTIR", True),
        ("FTIR", "UNKNOWN", True),
        ("FTIR", "RAMAN", False),
        ("RAMAN", "RAMAN", True),
        ("RAMAN", "UNKNOWN", True),
        ("RAMAN", "FTIR", False),
        ("TGA", "TGA", True),
        ("TGA", "UNKNOWN", True),
        ("TGA", "DSC", False),
        ("XRD", "XRD", True),
        ("XRD", "UNKNOWN", True),
        ("XRD", "DSC", False),
    ),
)
def test_dataset_eligibility_follows_stable_rules(analysis_type, dataset_type, expected):
    spec = require_stable_modality(analysis_type)
    assert spec.adapter.is_dataset_eligible(dataset_type) is expected
