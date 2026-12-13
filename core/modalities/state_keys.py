"""Helpers for analysis-state key naming."""

from __future__ import annotations


_PREFIX_BY_ANALYSIS_TYPE = {
    "DSC": "dsc_state",
    "DTA": "dta_state",
    "FTIR": "ftir_state",
    "RAMAN": "raman_state",
    "TGA": "tga_state",
    "XRD": "xrd_state",
}


def analysis_type_for_state_key(key: str) -> str | None:
    """Identify a saved analysis without interpreting the dataset name."""
    for technique, prefix in _PREFIX_BY_ANALYSIS_TYPE.items():
        if str(key).startswith(f"{prefix}_"):
            return technique
    return None


def is_analysis_state_key(key: str) -> bool:
    """True when ``key`` is a per-dataset analysis-state key (``dsc_state_...``)."""
    return analysis_type_for_state_key(key) is not None


def analysis_state_key(analysis_type: str | None, dataset_key: str) -> str:
    """Return deterministic analysis-state key for stable modalities."""
    token = str(analysis_type or "").upper().strip()
    prefix = _PREFIX_BY_ANALYSIS_TYPE.get(token)
    if prefix is None:
        raise ValueError(f"Unsupported stable analysis_type for state key: {token or 'UNKNOWN'}")
    return f"{prefix}_{dataset_key}"
