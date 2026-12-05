"""Isoconversional kinetics on simulated multi-rate data with known Ea.

Failure modes covered (each seen on main before the fix):
- conversion integrated the whole run, so a melt endotherm beside a cure
  exotherm entered alpha: OFW Ea came out 112-138 kJ/mol for a true 100;
- TGA alpha ran from the first to the last point, so a moisture step entered
  it, and Friedman differentiated alpha numerically: 142-163 for a true 150;
- several events must not be integrated silently: without a declared window
  or an index the run is blocked;
- noise spikes and bumps on an event's flank must not count as events;
- an event cut off by the end of the scan must be reported;
- a process whose Ea drifts across alpha must be flagged as multi-step.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scipy.integrate import solve_ivp

from backend.kinetics_service import KineticsValidationError, run_kinetics_workflow
from backend.models import KineticsDatasetSelection, KineticsRunRequest
from core.data_io import ThermalDataset

R = 8.314462
RATES = (5.0, 10.0, 20.0, 40.0)


def _reaction(temperature_c, beta, ea_kj, ln_a, n=1.5):
    """alpha(T) and dalpha/dT of an nth-order reaction at heating rate beta (K/min)."""
    t_k = temperature_c + 273.15
    ea = ea_kj * 1000.0

    def rhs(t, a):
        return [np.exp(ln_a - ea / (R * t)) / beta * (1.0 - min(max(a[0], 0.0), 1.0)) ** n]

    alpha = np.clip(
        solve_ivp(rhs, (t_k[0], t_k[-1]), [0.0], t_eval=t_k, rtol=1e-9, atol=1e-12, max_step=0.5).y[0], 0.0, 1.0
    )
    return alpha, np.exp(ln_a - ea / (R * t_k)) / beta * (1.0 - alpha) ** n


def _dataset(temperature, signal, beta, data_type):
    return ThermalDataset(
        data=pd.DataFrame({"temperature": temperature, "signal": signal}),
        metadata={"heating_rate": beta, "heating_rate_source": "user"},
        data_type=data_type,
        units={"temperature": "°C", "signal": "mW/mg" if data_type == "DSC" else "%"},
        original_columns={"temperature": "temperature", "signal": "signal"},
    )


def _state(curves, data_type):
    datasets, extra = {}, {}
    for beta, (temperature, signal) in curves.items():
        key = f"{data_type.lower()}_{int(beta)}"
        datasets[key] = _dataset(temperature, signal, beta, data_type)
        if data_type == "DSC":
            extra[f"dsc_state_{key}"] = {
                "axis": temperature.tolist(),
                "temperature": temperature.tolist(),
                "corrected": signal.tolist(),
                "peaks": [],
            }
    return {"datasets": datasets, "results": {}, "analysis_history": [], **extra}


def _dsc_curves(*, melt=True, upper=360.0, extra=None):
    rng = np.random.default_rng(0)
    temperature = np.arange(40.0, upper, 0.2)
    curves = {}
    for beta in RATES:
        _alpha, rate = _reaction(temperature, beta, 100.0, 23.0)
        heat = beta * rate
        if melt:
            heat = heat - 0.15 * np.exp(-0.5 * ((temperature - 110.0) / 2.5) ** 2) * np.sqrt(beta / 10.0)
        if extra is not None:
            heat = heat + extra(temperature, beta)
        curves[beta] = (temperature, heat + rng.normal(0.0, 0.002, temperature.size))
    return curves


def _tga_curves():
    rng = np.random.default_rng(0)
    temperature = np.arange(30.0, 700.0, 0.25)
    curves = {}
    for beta in RATES:
        alpha, _rate = _reaction(temperature, beta, 150.0, 25.0)
        mass = 100.0 - 5.0 / (1.0 + np.exp(-(temperature - 95.0) / 8.0)) - 60.0 * alpha
        curves[beta] = (temperature, mass + rng.normal(0.0, 0.02, temperature.size))
    return curves


def _run(state, method, **selection):
    request = KineticsRunRequest(
        method=method,
        dataset_selections=[KineticsDatasetSelection(dataset_key=key, **selection) for key in state["datasets"]],
        alpha_min=0.2,
        alpha_max=0.8,
        alpha_step=0.1,
    )
    return run_kinetics_workflow(state=state, request=request)


def _ea(outcome):
    return [row["activation_energy_kj_mol"] for row in outcome["record"]["rows"]]


def test_several_dsc_events_block_the_run_until_one_is_chosen():
    with pytest.raises(KineticsValidationError, match="2 DSC events detected"):
        _run(_state(_dsc_curves(), "DSC"), "ofw")


@pytest.mark.parametrize(("method", "tolerance"), [("friedman", 0.04), ("ofw", 0.05)])
def test_cure_beside_a_melt_recovers_its_activation_energy(method, tolerance):
    outcome = _run(_state(_dsc_curves(), "DSC"), method, peak_index=1)
    assert _ea(outcome) == pytest.approx([100.0] * 7, rel=tolerance)
    sources = {entry["event_window_source"] for entry in outcome["record"]["processing"]["inputs"]}
    assert all(source.startswith("auto:event at 2") for source in sources)


def test_tga_step_after_moisture_loss_recovers_its_activation_energy():
    outcome = _run(_state(_tga_curves(), "TGA"), "friedman", peak_index=1)
    assert _ea(outcome) == pytest.approx([150.0] * 7, rel=0.01)
    assert outcome["record"]["summary"]["ea_alpha_dependence"] == "single_step_consistent"


def test_noise_spikes_and_flank_bumps_are_not_events():
    outcome = _run(_state(_dsc_curves(melt=False), "DSC"), "friedman")
    assert len(outcome["record"]["rows"]) == 7


def test_event_cut_off_by_the_scan_end_is_reported():
    outcome = _run(_state(_dsc_curves(melt=False, upper=300.0), "DSC"), "friedman")
    assert any("end of the measured range" in w for w in outcome["validation"]["warnings"])


def test_declared_window_is_used_and_half_a_window_is_rejected():
    state = _state(_dsc_curves(), "DSC")
    outcome = _run(state, "friedman", event_t_min=140.0, event_t_max=359.0)
    assert {entry["event_window_source"] for entry in outcome["record"]["processing"]["inputs"]} == {"user"}
    with pytest.raises(KineticsValidationError, match="both event window bounds"):
        _run(state, "friedman", event_t_min=140.0)


def test_two_processes_in_one_window_are_flagged_multi_step():
    def second_reaction(temperature, beta):
        _alpha, rate = _reaction(temperature, beta, 180.0, 40.5)
        return beta * rate

    state = _state(_dsc_curves(melt=False, upper=420.0, extra=second_reaction), "DSC")
    outcome = _run(state, "friedman", event_t_min=140.0, event_t_max=419.0)
    summary = outcome["record"]["summary"]
    assert summary["ea_alpha_dependence"] == "multi_step_likely"
    assert any("multi-step process is likely" in w for w in outcome["validation"]["warnings"])


def _in_kelvin(state):
    """The same measurement imported from a 'Temperature (K)' column."""
    datasets, extra = {}, {}
    for key, dataset in state["datasets"].items():
        frame = dataset.data.copy()
        frame["temperature"] = frame["temperature"] + 273.15
        datasets[key] = ThermalDataset(
            data=frame,
            metadata=dict(dataset.metadata),
            data_type=dataset.data_type,
            units={**dataset.units, "temperature": "K"},
            original_columns=dict(dataset.original_columns),
        )
        dsc_state = state.get(f"dsc_state_{key}")
        if dsc_state is not None:
            axis = (np.asarray(dsc_state["axis"]) + 273.15).tolist()
            extra[f"dsc_state_{key}"] = {
                **dsc_state,
                "axis": axis,
                "temperature": axis,
                "peaks": [{"peak_temperature": p["peak_temperature"] + 273.15} for p in dsc_state["peaks"]],
            }
    return {**state, "datasets": datasets, **extra}


@pytest.mark.parametrize(("method", "data_type"), [("friedman", "DSC"), ("ofw", "DSC"), ("kas", "TGA")])
def test_kelvin_axis_gives_the_same_activation_energy(method, data_type):
    if data_type == "DSC":
        state = _state(_dsc_curves(melt=False), "DSC")
        celsius = _run(state, method)
    else:
        state = _state(_tga_curves(), "TGA")
        celsius = _run(state, method, peak_index=1)
    kelvin = _run(_in_kelvin(state), method, **({} if data_type == "DSC" else {"peak_index": 1}))
    assert _ea(kelvin) == pytest.approx(_ea(celsius), rel=1e-6)
    windows = [entry["event_window"] for entry in kelvin["record"]["processing"]["inputs"]]
    assert all(lo < 400.0 for lo, _hi in windows)  # reported in °C


def test_kissinger_reuses_a_saved_kelvin_peak_as_celsius():
    state = _state(_dsc_curves(melt=False), "DSC")
    for key, dataset in state["datasets"].items():
        temperature = dataset.data["temperature"].to_numpy()
        tp = float(temperature[int(np.argmax(dataset.data["signal"].to_numpy()))])
        state[f"dsc_state_{key}"]["peaks"] = [{"peak_temperature": tp}]
    celsius = _run(state, "kissinger")
    kelvin = _run(_in_kelvin(state), "kissinger")
    ea = [outcome["record"]["summary"]["activation_energy_kj_mol"] for outcome in (celsius, kelvin)]
    assert ea[1] == pytest.approx(ea[0], rel=1e-9)
    assert ea[0] == pytest.approx(100.0, rel=0.05)
