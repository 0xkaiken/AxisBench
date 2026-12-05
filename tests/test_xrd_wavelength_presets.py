from __future__ import annotations

import pytest

from dash_app.components.xrd_wavelength import (
    CUSTOM_XRD_TUBE,
    DEFAULT_XRD_TUBE,
    resolve_wavelength_source,
    tube_for_wavelength,
    wavelength_for_tube,
    xrd_tube_options,
)


def test_default_tube_is_cu_ka1():
    assert DEFAULT_XRD_TUBE == "cu_ka1"
    assert wavelength_for_tube(DEFAULT_XRD_TUBE) == pytest.approx(1.5406)


def test_every_tube_round_trips_and_custom_is_offered():
    options = xrd_tube_options("tr")
    assert options[-1] == {"label": "Özel değer", "value": CUSTOM_XRD_TUBE}
    for option in options[:-1]:
        assert tube_for_wavelength(wavelength_for_tube(option["value"])) == option["value"]
    assert wavelength_for_tube(CUSTOM_XRD_TUBE) is None


def test_typed_values_select_the_matching_tube_or_custom():
    assert tube_for_wavelength(1.54056) == "cu_ka1"
    assert tube_for_wavelength("0.7093") == "mo_ka1"
    assert tube_for_wavelength(1.4) == CUSTOM_XRD_TUBE
    assert tube_for_wavelength(None) == CUSTOM_XRD_TUBE


def test_wavelength_provenance_separates_file_preset_and_typed_values():
    assert resolve_wavelength_source(1.5406, tube="cu_ka1", parsed=1.5406) == "parsed"
    assert resolve_wavelength_source(1.5406, tube="cu_ka1", parsed=None) == "preset"
    assert resolve_wavelength_source(0.7093, tube="mo_ka1", parsed=1.5406) == "preset"
    assert resolve_wavelength_source(1.4, tube=CUSTOM_XRD_TUBE, parsed=None) == "user"
    assert resolve_wavelength_source(None, tube="cu_ka1", parsed=None) is None
