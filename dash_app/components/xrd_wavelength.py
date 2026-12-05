"""X-ray tube presets for the XRD wavelength fields (import mapping and XRD setup review)."""

from __future__ import annotations

from typing import Any

from utils.i18n import translate_ui

# Kα1 emission lines, in ångström.
XRD_TUBE_PRESETS: tuple[tuple[str, str, float], ...] = (
    ("cu_ka1", "Cu Kα1", 1.5406),
    ("mo_ka1", "Mo Kα1", 0.7093),
    ("co_ka1", "Co Kα1", 1.7890),
    ("cr_ka1", "Cr Kα1", 2.2897),
    ("fe_ka1", "Fe Kα1", 1.9360),
    ("ag_ka1", "Ag Kα1", 0.5594),
)
DEFAULT_XRD_TUBE = "cu_ka1"
CUSTOM_XRD_TUBE = "custom"
_PRESET_VALUES = {key: value for key, _label, value in XRD_TUBE_PRESETS}


def xrd_tube_options(loc: str) -> list[dict[str, str]]:
    options = [{"label": f"{label} — {value:.4f} Å", "value": key} for key, label, value in XRD_TUBE_PRESETS]
    options.append({"label": translate_ui(loc, "dash.xrd.wavelength_preset.custom"), "value": CUSTOM_XRD_TUBE})
    return options


def wavelength_for_tube(tube: Any) -> float | None:
    return _PRESET_VALUES.get(str(tube or ""))


def tube_for_wavelength(value: Any) -> str:
    """The preset whose line matches ``value`` (to 1e-4 Å), else ``custom``."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return CUSTOM_XRD_TUBE
    for key, _label, preset in XRD_TUBE_PRESETS:
        if abs(number - preset) < 1e-4:
            return key
    return CUSTOM_XRD_TUBE


def resolve_wavelength_source(value: Any, *, tube: Any, parsed: Any) -> str | None:
    """Provenance for a submitted wavelength: ``parsed`` (read from the file), ``preset``
    (a standard tube line the user kept or picked) or ``user`` (typed by hand)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    try:
        if parsed not in (None, "") and abs(number - float(parsed)) < 1e-9:
            return "parsed"
    except (TypeError, ValueError):
        pass
    preset = wavelength_for_tube(tube)
    if preset is not None and abs(number - preset) < 1e-9:
        return "preset"
    return "user"
