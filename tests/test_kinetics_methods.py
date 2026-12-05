"""KAS and advanced Vyazovkin on simulated multi-rate data with known Ea.

Failure modes covered:
- a linearised integral method inherits its temperature-integral
  approximation: OFW (Doyle) reads a 150 kJ/mol step as 153-154; KAS and
  Vyazovkin must not carry that bias;
- Vyazovkin has no regression, so no Student-t interval exists; it must
  report the interval as withheld with a reason, never a fabricated one,
  while KAS keeps its regression interval;
- the advanced (Delta-alpha) Vyazovkin form must follow an Ea that changes
  with conversion instead of averaging it from alpha = 0;
- the new analysis types must pass record validation and report export.
"""

from __future__ import annotations

import io

import numpy as np
import pytest
from docx import Document

from core.report_generator import generate_docx_report
from core.result_serialization import split_valid_results
from tests.test_kinetics_events import _dsc_curves, _reaction, _run, _state, _tga_curves


def _ea(outcome):
    return np.array([row["activation_energy_kj_mol"] for row in outcome["record"]["rows"]])


@pytest.mark.parametrize("method", ["kas", "vyazovkin"])
def test_integral_methods_recover_ea_without_the_doyle_bias(method):
    state = _state(_tga_curves(), "TGA")
    accurate = _ea(_run(state, method, peak_index=1))
    doyle = _ea(_run(state, "ofw", peak_index=1))

    assert accurate == pytest.approx([150.0] * accurate.size, rel=0.01)
    assert np.mean(np.abs(accurate - 150.0)) < np.mean(np.abs(doyle - 150.0))


def test_vyazovkin_interval_is_withheld_and_kas_interval_is_computed():
    state = _state(_tga_curves(), "TGA")
    vyazovkin_rows = _run(state, "vyazovkin", peak_index=1)["record"]["rows"]
    kas_rows = _run(state, "kas", peak_index=1)["record"]["rows"]

    assert {row["ea_ci_status"] for row in vyazovkin_rows} == {"withheld"}
    assert all(row["activation_energy_ci_low_kj_mol"] is None for row in vyazovkin_rows)
    assert {row["ea_ci_status"] for row in kas_rows} == {"computed"}


def test_advanced_vyazovkin_follows_a_changing_activation_energy():
    def second_reaction(temperature, beta):
        _alpha, rate = _reaction(temperature, beta, 180.0, 40.5)
        return beta * rate

    state = _state(_dsc_curves(melt=False, upper=420.0, extra=second_reaction), "DSC")
    window = {"event_t_min": 140.0, "event_t_max": 419.0}
    outcome = _run(state, "vyazovkin", **window)
    vyazovkin = _ea(outcome)
    friedman = _ea(_run(state, "friedman", **window))
    kas = _ea(_run(state, "kas", **window))

    # Friedman (differential) gives the local Ea; the advanced Vyazovkin form
    # integrates only over Delta-alpha and tracks it, while KAS integrates from
    # alpha = 0 and lags behind a rising Ea.
    assert np.mean(np.abs(vyazovkin - friedman)) < 5.0
    assert np.mean(np.abs(kas - friedman)) > 2 * np.mean(np.abs(vyazovkin - friedman))
    assert outcome["record"]["summary"]["ea_alpha_dependence"] == "multi_step_likely"


def test_new_kinetic_records_validate_and_export():
    state = _state(_tga_curves(), "TGA")
    _run(state, "kas", peak_index=1)
    _run(state, "vyazovkin", peak_index=1)

    valid, issues = split_valid_results(state["results"])
    assert issues == []
    assert {record["analysis_type"] for record in valid.values()} == {"Kissinger-Akahira-Sunose", "Vyazovkin"}

    docx_bytes = generate_docx_report(results=state["results"], datasets=state["datasets"])
    text = "\n".join(p.text for p in Document(io.BytesIO(docx_bytes)).paragraphs)
    assert "Vyazovkin" in text
    assert "Kissinger-Akahira-Sunose" in text
