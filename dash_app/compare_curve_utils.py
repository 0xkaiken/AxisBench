"""Pure helpers for Compare overlay axes and analysis-state series selection (no Dash page registration)."""

from __future__ import annotations

from core.axis_labels import build_axis_title
from core.example_runs import example_run
from core.signal_comparison import Curve, pick_best_series
from dash_app.api_client import compare_curves
from dash_app.components.xrd_wavelength import DEFAULT_XRD_TUBE, wavelength_for_tube

__all__ = ["axis_titles", "load_curves", "pick_best_series"]


def axis_titles(
    analysis_type: str,
    *,
    x_unit: str | None = None,
    y_unit: str | None = None,
    signal_kind: str | None = None,
    axis_role: str | None = None,
) -> tuple[str, str]:
    """X and Y axis titles for compare overlay."""
    modality = (analysis_type or "").upper()
    return (
        build_axis_title(modality, "x", detected_unit=x_unit, axis_role=axis_role),
        build_axis_title(modality, "y", detected_unit=y_unit, signal_kind=signal_kind),
    )


def load_curves(project: str, technique: str, keys: list[str], mode: str, demo: bool) -> list[Curve]:
    if not demo:
        return [Curve(**item) for item in compare_curves(project, technique, keys, mode)]

    # The read-only lab never touches the project, even if a user has imported
    # a file with exactly the same name as a teaching signal.
    x_role, x_unit, y_role, y_unit = {
        "DSC": ("temperature", "\u00b0C", "heat_flow", "mW/mg"),
        "TGA": ("temperature", "\u00b0C", "mass", "%"),
        "DTA": ("temperature", "\u00b0C", "delta_t", "\u00b5V"),
        "FTIR": ("wavenumber", "cm^-1", "transmittance", "%T"),
        "RAMAN": ("raman_shift", "cm^-1", "intensity", "a.u."),
        "XRD": ("two_theta", "degree_2theta", "intensity", "counts"),
    }[technique]
    return [
        Curve(
            run.filename, technique, run.x.tolist(), run.y.tolist(), x_unit, y_unit, x_role, y_role,
            convention="exo_up" if technique in {"DSC", "DTA"} else None,
            wavelength=wavelength_for_tube(DEFAULT_XRD_TUBE) if technique == "XRD" else None,
        )
        for run in (example_run(technique, "A"), example_run(technique, "B"))
    ]
