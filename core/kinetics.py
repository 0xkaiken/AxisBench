"""
Kinetic analysis methods for thermal data.

Supports:
- Kissinger method
- Ozawa-Flynn-Wall (OFW) isoconversional method
- Friedman differential isoconversional method
- Conversion computation from DSC/TGA signals
"""

from __future__ import annotations

import math

import numpy as np
from dataclasses import dataclass, field
from typing import Any, Optional
from scipy import integrate, optimize, stats

from core.scientific_sections import (
    build_equation,
    build_fit_quality,
    build_interpretation,
    build_scientific_context,
)
from core.scientific_reasoning import build_scientific_reasoning

GAS_CONSTANT_R = 8.314462  # J/(mol·K)

KINETICS_DEFAULT_CONFIDENCE_LEVEL = 0.95
KINETICS_CI_METHOD = (
    "two-sided Student-t interval on the OLS regression slope "
    "(slope +/- t_{n-2, 1-alpha/2} * stderr), propagated through the "
    "method's linear Ea transform"
)
KINETICS_OLS_ASSUMPTIONS = (
    "The fitted relationship is linear and correctly specified; observations "
    "are independent; residuals have zero mean, constant variance, and are "
    "approximately normal for finite-sample Student-t inference; predictor "
    "values are treated as fixed and measured without material error."
)
KINETICS_CI_SCOPE = (
    "Pointwise regression interval on the fitted Ea transform at each conversion "
    "level (or the single Kissinger fit), covering regression scatter only; it "
    "is not a simultaneous band or an instrument, preprocessing, sampling, or "
    "metrological uncertainty model."
)

# Explicit semantics of the fitted regression intercept per method. The
# intercept is NOT ln(A) on its own in any of these linearizations.
INTERCEPT_SEMANTICS = {
    "kissinger": (
        "regression intercept = ln(A * R / Ea); "
        "ln(A) with A in min^-1 is derived separately as intercept + ln(Ea / R)"
    ),
    "ofw": (
        "regression intercept = C, the Doyle-approximation constant term in "
        "log10(beta) = -0.4567 * Ea / (R * T_alpha) + C; it is not ln(A)"
    ),
    "friedman": (
        "regression intercept = ln(A * f(alpha)) at this conversion alpha; "
        "it is not ln(A) alone"
    ),
    "kas": (
        "regression intercept = ln(A * R / (Ea * g(alpha))) at this conversion "
        "alpha; it is not ln(A)"
    ),
    "vyazovkin": "no regression: Ea minimises Phi(Ea), so there is no intercept",
}


def _coerce_confidence_level(value: Any) -> float:
    """Return a confidence level in (0, 1), rejecting invalid input."""
    try:
        level = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"confidence_level must be a finite number in (0, 1), got {value!r}."
        ) from exc
    if not math.isfinite(level) or not 0.0 < level < 1.0:
        raise ValueError(
            f"confidence_level must be a finite number in (0, 1), got {value!r}."
        )
    return level


def _slope_ea_ci(
    *,
    slope: float,
    slope_stderr: float,
    n_points: int,
    confidence_level: float,
    slope_to_ea_factor: float,
) -> tuple[float | None, float | None, str, str]:
    """Map an OLS slope t-interval onto Ea (kJ/mol).

    ``slope_to_ea_factor`` is the signed factor such that
    ``Ea_kJ = -slope * factor`` (Kissinger/Friedman: R/1000; OFW:
    R/(0.4567*1000)). The sign flip means the slope interval maps onto Ea
    in reversed order.

    Returns ``(low, high, status, withheld_reason)``. The interval is
    withheld when fewer than 3 points were fitted (n-2 < 1 degree of
    freedom) or the slope standard error is non-finite.
    """
    if n_points < 3:
        return None, None, "withheld", "ea_ci_requires_at_least_3_points"
    if not math.isfinite(slope_stderr) or slope_stderr < 0.0:
        return None, None, "withheld", "ea_ci_slope_stderr_not_finite"
    dof = n_points - 2
    t_crit = float(stats.t.ppf(0.5 + confidence_level / 2.0, dof))
    slope_lo = slope - t_crit * slope_stderr
    slope_hi = slope + t_crit * slope_stderr
    ea_low = -slope_hi * slope_to_ea_factor
    ea_high = -slope_lo * slope_to_ea_factor
    low, high = min(ea_low, ea_high), max(ea_low, ea_high)
    if not (math.isfinite(low) and math.isfinite(high)):
        return None, None, "withheld", "ea_ci_not_finite"
    return float(low), float(high), "computed", ""


def _kissinger_ln_a_min_inv(regression_intercept: float | None, ea_kj_per_mol: float | None) -> float | None:
    """Derive ln(A) with A in min^-1 from the Kissinger intercept.

    intercept = ln(A * R / Ea)  =>  ln(A) = intercept + ln(Ea / R),
    with Ea in J/mol and R in J/(mol*K). Returns None when inputs are
    missing or non-positive (Ea <= 0 cannot produce a physical A here).
    """
    if regression_intercept is None or ea_kj_per_mol is None:
        return None
    ea_j = float(ea_kj_per_mol) * 1000.0
    if not math.isfinite(ea_j) or ea_j <= 0.0 or not math.isfinite(float(regression_intercept)):
        return None
    return float(regression_intercept + math.log(ea_j / GAS_CONSTANT_R))


# ---------------------------------------------------------------------------
# Conversion over one thermal event
# ---------------------------------------------------------------------------
# Isoconversional methods assume alpha describes ONE process.  Integrating a
# whole DSC run (or normalising a whole TGA run between its first and last
# point) mixes in every other event — a melt, a moisture loss — and the
# resulting Ea(alpha) is wrong across the board.  The helpers below restrict
# alpha to one event's temperature window.

# An event extends from its extremum to where the signal falls below this
# fraction of the extremum (or below three noise levels, whichever is larger).
EVENT_EDGE_FRACTION = 0.005
# Kinetic "single-step" check: Ea(alpha) spanning more than this fraction of
# its mean over the alpha grid indicates a multi-step process (ICTAC Kinetics
# Committee recommendations, Vyazovkin et al., Thermochim. Acta 520 (2011) 1).
EA_ALPHA_DEPENDENCE_THRESHOLD = 0.20


@dataclass
class EventConversion:
    """Conversion of one event: alpha(T) and dalpha/dT (1/K) inside its window."""

    temperature: np.ndarray
    alpha: np.ndarray
    dalpha_dT: np.ndarray
    window: tuple[float, float]


def _noise_level(signal: np.ndarray) -> float:
    diffs = np.diff(np.asarray(signal, dtype=float))
    if diffs.size == 0:
        return 0.0
    return float(1.4826 * np.median(np.abs(diffs - np.median(diffs))) / np.sqrt(2.0))


def smoothed_event_signal(signal: np.ndarray) -> tuple[np.ndarray, float]:
    """Moving average over 1 % of the samples, and the noise level that remains.

    Event detection and edge finding both use it, so a single-sample noise
    spike never reads as an event of its own.
    """
    raw = np.asarray(signal, dtype=float)
    width = max(3, (raw.size // 100) | 1)
    smoothed = np.convolve(np.pad(raw, width // 2, mode="edge"), np.ones(width) / width, mode="valid")
    return smoothed, _noise_level(raw) / np.sqrt(width)


def event_extent(
    signal: np.ndarray,
    center_index: int,
    *,
    edge_fraction: float = EVENT_EDGE_FRACTION,
) -> tuple[int, int]:
    """Index bounds of the event whose extremum is at ``center_index``.

    Walks outward while the signal keeps the extremum's sign and stays above
    ``edge_fraction`` of it (or three noise levels).  The walk runs on a
    lightly smoothed copy (moving average over 1 % of the samples): on the
    raw signal three noise levels can be several percent of the peak, and
    stopping there cuts off the event's tails, which shifts alpha at both
    ends.  Returns ``(lo, hi)``.
    """
    raw = np.asarray(signal, dtype=float)
    s, smoothed_noise = smoothed_event_signal(raw)
    peak = float(s[center_index])
    sign = 1.0 if peak >= 0.0 else -1.0
    threshold = max(edge_fraction * abs(peak), 3.0 * smoothed_noise)
    lo = int(center_index)
    while lo > 0 and sign * s[lo - 1] > threshold:
        lo -= 1
    hi = int(center_index)
    while hi < s.size - 1 and sign * s[hi + 1] > threshold:
        hi += 1
    return lo, hi


def _window_slice(temperature: np.ndarray, window: tuple[float, float]) -> np.ndarray:
    low, high = sorted((float(window[0]), float(window[1])))
    mask = (temperature >= low) & (temperature <= high)
    if int(mask.sum()) < 5:
        raise ValueError(
            f"Event window {low:g}-{high:g} covers fewer than 5 samples; widen it."
        )
    return mask


def _monotone_alpha(alpha: np.ndarray) -> np.ndarray:
    return np.maximum.accumulate(np.clip(np.asarray(alpha, dtype=float), 0.0, 1.0))


def dsc_event_conversion(
    temperature: np.ndarray,
    corrected_signal: np.ndarray,
    window: tuple[float, float],
) -> EventConversion:
    """alpha and dalpha/dT of one DSC event.

    The signal is the baseline-corrected heat flow, integrated as it is over
    the window: a second straight baseline between the window edges would
    tilt the event whenever an edge is not back on the baseline (a tail cut
    off by the end of the scan).  ``dalpha/dT`` is the signal divided by the
    event area — the rate comes from the measured signal itself, not from
    differentiating alpha.
    """
    temperature = np.asarray(temperature, dtype=float)
    corrected_signal = np.asarray(corrected_signal, dtype=float)
    mask = _window_slice(temperature, window)
    t = temperature[mask]
    s = corrected_signal[mask]
    net = s
    area = float(np.trapezoid(net, t))
    if not np.isfinite(area) or np.isclose(area, 0.0):
        raise ValueError("The DSC event has no area inside its window; check the event window.")
    cumulative = integrate.cumulative_trapezoid(net, t, initial=0.0) / area
    return EventConversion(
        temperature=t,
        alpha=_monotone_alpha(cumulative),
        dalpha_dT=np.clip(net / area, 0.0, None),
        window=(float(t[0]), float(t[-1])),
    )


def tga_event_conversion(
    temperature: np.ndarray,
    mass: np.ndarray,
    dtg: np.ndarray,
    window: tuple[float, float],
) -> EventConversion:
    """alpha and dalpha/dT of one TGA mass-loss step.

    alpha runs from the mass at the window's start to the mass at its end, so
    earlier or later steps do not enter.  ``dalpha/dT`` is -DTG divided by the
    step's mass loss.
    """
    temperature = np.asarray(temperature, dtype=float)
    mask = _window_slice(temperature, window)
    t = temperature[mask]
    m = np.asarray(mass, dtype=float)[mask]
    rate = -np.asarray(dtg, dtype=float)[mask]
    delta = float(m[0] - m[-1])
    if not np.isfinite(delta) or delta <= 0.0:
        raise ValueError("The TGA window shows no mass loss; check the event window.")
    return EventConversion(
        temperature=t,
        alpha=_monotone_alpha((m[0] - m) / delta),
        dalpha_dT=np.clip(rate / delta, 0.0, None),
        window=(float(t[0]), float(t[-1])),
    )


def _temperature_at_alpha(
    temperature: np.ndarray, alpha: np.ndarray, target: float
) -> float | None:
    """Temperature where a (monotone envelope of) alpha first reaches ``target``."""
    envelope = _monotone_alpha(alpha)
    if not envelope.min() < target < envelope.max():
        return None
    unique_alpha, first = np.unique(envelope, return_index=True)
    return float(np.interp(target, unique_alpha, np.asarray(temperature, dtype=float)[first]))


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------

@dataclass
class KineticResult:
    """Container for a single kinetic analysis result."""

    method: str                            # 'kissinger', 'ozawa_flynn_wall', 'friedman'
    activation_energy: float               # kJ/mol
    pre_exponential: Optional[float] = None   # regression intercept (see intercept_semantics)
    r_squared: Optional[float] = None        # Regression quality (0–1)
    plot_data: Optional[dict] = field(default=None)  # Data for plotting
    # PR-20 statistics/provenance fields
    regression_slope: Optional[float] = None
    regression_intercept: Optional[float] = None
    slope_stderr: Optional[float] = None
    intercept_stderr: Optional[float] = None
    n_points: Optional[int] = None
    confidence_level: Optional[float] = None
    ea_ci_low_kj_mol: Optional[float] = None
    ea_ci_high_kj_mol: Optional[float] = None
    ea_ci_status: Optional[str] = None           # 'computed' | 'withheld'
    ea_ci_withheld_reason: Optional[str] = None
    intercept_semantics: Optional[str] = None    # explicit meaning of the intercept
    ln_a_min_inv: Optional[float] = None         # Kissinger only: ln(A), A in min^-1


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def kissinger_analysis(
    heating_rates: list[float],
    peak_temperatures: list[float],
    confidence_level: float = KINETICS_DEFAULT_CONFIDENCE_LEVEL,
) -> KineticResult:
    """
    Kissinger kinetic analysis.

    Parameters
    ----------
    heating_rates : list[float]
        Heating rates β in K/min or °C/min (units cancel in the ratio).
    peak_temperatures : list[float]
        Peak temperatures Tp in °C (converted internally to K).

    Returns
    -------
    KineticResult
        Activation energy (kJ/mol), regression intercept, R², plot data,
        and a confidence interval on Ea at ``confidence_level``.

    Notes
    -----
    The Kissinger equation is:

        ln(β / Tp²) = -Ea / (R · Tp) + ln(A · R / Ea)

    A linear regression of ln(β/Tp²) vs 1/Tp gives:
        slope  = -Ea / R
        intercept = ln(A · R / Ea)

    The intercept is therefore *not* ln(A); it is ln(A·R/Ea). The result
    carries ``ln_a_min_inv = intercept + ln(Ea/R)`` as the derived ln(A)
    with A in min⁻¹, while ``pre_exponential``/``regression_intercept``
    retain the raw fitted intercept for backwards compatibility and for
    reconstructing the regression line.

    The Ea interval is a two-sided Student-t interval on the OLS slope
    (``n - 2`` degrees of freedom) propagated through ``Ea = -slope·R``.
    With fewer than three points the regression has no residual degrees
    of freedom and the interval is withheld. The interval is pointwise and
    covers regression scatter only under the OLS assumptions recorded in
    ``KINETICS_OLS_ASSUMPTIONS``; it is not a metrological uncertainty model.
    """
    beta = np.asarray(heating_rates, dtype=float)
    tp_celsius = np.asarray(peak_temperatures, dtype=float)
    tp_kelvin = tp_celsius + 273.15
    level = _coerce_confidence_level(confidence_level)

    if len(beta) < 2:
        raise ValueError("At least two data points are required for Kissinger analysis.")
    if len(beta) != len(tp_kelvin):
        raise ValueError("heating_rates and peak_temperatures must have the same length.")

    inv_tp = 1.0 / tp_kelvin
    ln_beta_tp2 = np.log(beta / tp_kelvin**2)

    fit = stats.linregress(inv_tp, ln_beta_tp2)
    slope, intercept, r_value = fit.slope, fit.intercept, fit.rvalue

    ea_j_per_mol = -slope * GAS_CONSTANT_R          # J/mol
    ea_kj_per_mol = ea_j_per_mol / 1000.0            # kJ/mol
    # The fitted intercept is ln(A·R/Ea), not ln(A); ln(A) is derived below.
    ln_a = intercept

    r_squared = r_value**2
    ci_low, ci_high, ci_status, ci_reason = _slope_ea_ci(
        slope=slope,
        slope_stderr=float(fit.stderr),
        n_points=len(beta),
        confidence_level=level,
        slope_to_ea_factor=GAS_CONSTANT_R / 1000.0,
    )
    ln_a_min_inv = _kissinger_ln_a_min_inv(intercept, ea_kj_per_mol)

    # Points along the fitted line for plotting
    x_fit = np.linspace(inv_tp.min(), inv_tp.max(), 200)
    y_fit = slope * x_fit + intercept

    plot_data = {
        "inv_tp": inv_tp.tolist(),
        "ln_beta_tp2": ln_beta_tp2.tolist(),
        "x_fit": x_fit.tolist(),
        "y_fit": y_fit.tolist(),
        "xlabel": "1/Tp  (K⁻¹)",
        "ylabel": "ln(β / Tp²)  (K⁻² min⁻¹)",
    }

    return KineticResult(
        method="kissinger",
        activation_energy=ea_kj_per_mol,
        pre_exponential=ln_a,
        r_squared=r_squared,
        plot_data=plot_data,
        regression_slope=float(slope),
        regression_intercept=float(intercept),
        slope_stderr=float(fit.stderr) if math.isfinite(fit.stderr) else None,
        intercept_stderr=float(fit.intercept_stderr) if math.isfinite(fit.intercept_stderr) else None,
        n_points=len(beta),
        confidence_level=level,
        ea_ci_low_kj_mol=ci_low,
        ea_ci_high_kj_mol=ci_high,
        ea_ci_status=ci_status,
        ea_ci_withheld_reason=ci_reason,
        intercept_semantics=INTERCEPT_SEMANTICS["kissinger"],
        ln_a_min_inv=ln_a_min_inv,
    )


def ozawa_flynn_wall_analysis(
    heating_rates: list[float],
    temperature_data: list[np.ndarray],
    conversion_data: list[np.ndarray],
    alpha_values: Optional[list[float]] = None,
    confidence_level: float = KINETICS_DEFAULT_CONFIDENCE_LEVEL,
) -> list[KineticResult]:
    """
    Ozawa-Flynn-Wall (OFW) isoconversional analysis.

    For each conversion level α the method fits:

        log(β) = -0.4567 · Ea / (R · T) + const

    using Doyle's approximation for the temperature integral.

    Parameters
    ----------
    heating_rates : list[float]
        List of heating rates β.
    temperature_data : list[np.ndarray]
        Temperature arrays (°C) – one array per heating rate.
    conversion_data : list[np.ndarray]
        Conversion arrays (0–1) – one array per heating rate, same length as
        the corresponding temperature array.
    alpha_values : list[float], optional
        Conversion levels at which Ea is evaluated.
        Default: np.arange(0.1, 0.95, 0.05).

    Returns
    -------
    list[KineticResult]
        One KineticResult per α value.  Results where fewer than two heating
        rates yield a valid temperature are silently skipped.
    """
    if alpha_values is None:
        alpha_values = np.arange(0.1, 0.95, 0.05).tolist()
    level = _coerce_confidence_level(confidence_level)

    beta = np.asarray(heating_rates, dtype=float)
    log_beta = np.log10(beta)

    if len(beta) != len(temperature_data) or len(beta) != len(conversion_data):
        raise ValueError(
            "heating_rates, temperature_data, and conversion_data must all "
            "have the same number of elements."
        )

    results: list[KineticResult] = []

    for alpha in alpha_values:
        temps_at_alpha: list[float] = []
        valid_log_beta: list[float] = []

        for i, (T_arr, alpha_arr) in enumerate(zip(temperature_data, conversion_data)):
            T_arr = np.asarray(T_arr, dtype=float)
            alpha_arr = np.asarray(alpha_arr, dtype=float)

            # Temperature where conversion first reaches α; None when the
            # curve does not span α.  A noisy, non-monotone α is replaced by
            # its running maximum so the interpolation is single-valued.
            t_at_alpha = _temperature_at_alpha(T_arr, alpha_arr, float(alpha))
            if t_at_alpha is None:
                continue

            temps_at_alpha.append(t_at_alpha + 273.15)  # convert to K
            valid_log_beta.append(log_beta[i])

        if len(temps_at_alpha) < 2:
            continue

        inv_t = np.array([1.0 / t for t in temps_at_alpha])
        log_b = np.array(valid_log_beta)

        fit = stats.linregress(inv_t, log_b)
        slope, intercept, r_value = fit.slope, fit.intercept, fit.rvalue

        # Doyle approximation: slope = -0.4567 * Ea / R
        ea_j_per_mol = -slope * GAS_CONSTANT_R / 0.4567
        ea_kj_per_mol = ea_j_per_mol / 1000.0
        ci_low, ci_high, ci_status, ci_reason = _slope_ea_ci(
            slope=slope,
            slope_stderr=float(fit.stderr),
            n_points=len(inv_t),
            confidence_level=level,
            slope_to_ea_factor=GAS_CONSTANT_R / (0.4567 * 1000.0),
        )

        x_fit = np.linspace(inv_t.min(), inv_t.max(), 200)
        y_fit = slope * x_fit + intercept

        plot_data = {
            "alpha": float(alpha),
            "inv_t": inv_t.tolist(),
            "log_beta": log_b.tolist(),
            "x_fit": x_fit.tolist(),
            "y_fit": y_fit.tolist(),
            "xlabel": "1/T  (K⁻¹)",
            "ylabel": "log(β)  (log K·min⁻¹)",
        }

        results.append(
            KineticResult(
                method="ozawa_flynn_wall",
                activation_energy=ea_kj_per_mol,
                pre_exponential=None,
                r_squared=r_value**2,
                plot_data=plot_data,
                regression_slope=float(slope),
                regression_intercept=float(intercept),
                slope_stderr=float(fit.stderr) if math.isfinite(fit.stderr) else None,
                intercept_stderr=float(fit.intercept_stderr) if math.isfinite(fit.intercept_stderr) else None,
                n_points=len(inv_t),
                confidence_level=level,
                ea_ci_low_kj_mol=ci_low,
                ea_ci_high_kj_mol=ci_high,
                ea_ci_status=ci_status,
                ea_ci_withheld_reason=ci_reason,
                intercept_semantics=INTERCEPT_SEMANTICS["ofw"],
            )
        )

    return results


def friedman_analysis(
    heating_rates: list[float],
    temperature_data: list[np.ndarray],
    conversion_data: list[np.ndarray],
    dalpha_dt_data: list[np.ndarray],
    alpha_values: Optional[list[float]] = None,
    confidence_level: float = KINETICS_DEFAULT_CONFIDENCE_LEVEL,
) -> list[KineticResult]:
    """
    Friedman differential isoconversional analysis.

    At each conversion α the method fits:

        ln(dα/dt) = -Ea / (R · T) + ln[A · f(α)]

    Parameters
    ----------
    heating_rates : list[float]
        List of heating rates β (used for labelling only in this method).
    temperature_data : list[np.ndarray]
        Temperature arrays (°C) – one per heating rate.
    conversion_data : list[np.ndarray]
        Conversion arrays (0–1) – one per heating rate.
    dalpha_dt_data : list[np.ndarray]
        Conversion-rate arrays dα/dt (s⁻¹ or min⁻¹) – one per heating rate,
        same length as the corresponding temperature and conversion arrays.
    alpha_values : list[float], optional
        Conversion levels at which Ea is evaluated.
        Default: np.arange(0.1, 0.95, 0.05).

    Returns
    -------
    list[KineticResult]
        One KineticResult per α value.
    """
    if alpha_values is None:
        alpha_values = np.arange(0.1, 0.95, 0.05).tolist()
    level = _coerce_confidence_level(confidence_level)

    n = len(heating_rates)
    if len(temperature_data) != n or len(conversion_data) != n or len(dalpha_dt_data) != n:
        raise ValueError(
            "heating_rates, temperature_data, conversion_data, and "
            "dalpha_dt_data must all have the same number of elements."
        )

    results: list[KineticResult] = []

    for alpha in alpha_values:
        inv_t_vals: list[float] = []
        ln_dalpha_dt_vals: list[float] = []

        for T_arr, alpha_arr, dalpha_arr in zip(
            temperature_data, conversion_data, dalpha_dt_data
        ):
            T_arr = np.asarray(T_arr, dtype=float)
            alpha_arr = np.asarray(alpha_arr, dtype=float)
            dalpha_arr = np.asarray(dalpha_arr, dtype=float)

            t_celsius = _temperature_at_alpha(T_arr, alpha_arr, float(alpha))
            if t_celsius is None:
                continue
            # The rate is read at that temperature, so a non-monotone α
            # cannot pair it with the wrong branch of the curve.
            da_at_alpha = float(np.interp(t_celsius, T_arr, dalpha_arr))
            t_at_alpha = t_celsius + 273.15  # K

            if da_at_alpha <= 0:
                continue

            inv_t_vals.append(1.0 / t_at_alpha)
            ln_dalpha_dt_vals.append(np.log(da_at_alpha))

        if len(inv_t_vals) < 2:
            continue

        inv_t = np.array(inv_t_vals)
        ln_da = np.array(ln_dalpha_dt_vals)

        fit = stats.linregress(inv_t, ln_da)
        slope, intercept, r_value = fit.slope, fit.intercept, fit.rvalue

        ea_j_per_mol = -slope * GAS_CONSTANT_R
        ea_kj_per_mol = ea_j_per_mol / 1000.0
        ci_low, ci_high, ci_status, ci_reason = _slope_ea_ci(
            slope=slope,
            slope_stderr=float(fit.stderr),
            n_points=len(inv_t),
            confidence_level=level,
            slope_to_ea_factor=GAS_CONSTANT_R / 1000.0,
        )

        x_fit = np.linspace(inv_t.min(), inv_t.max(), 200)
        y_fit = slope * x_fit + intercept

        plot_data = {
            "alpha": float(alpha),
            "inv_t": inv_t.tolist(),
            "ln_dalpha_dt": ln_da.tolist(),
            "x_fit": x_fit.tolist(),
            "y_fit": y_fit.tolist(),
            "xlabel": "1/T  (K⁻¹)",
            "ylabel": "ln(dα/dt)  (ln min⁻¹)",
        }

        results.append(
            KineticResult(
                method="friedman",
                activation_energy=ea_kj_per_mol,
                pre_exponential=intercept,   # ln[A·f(α)] — see intercept_semantics
                r_squared=r_value**2,
                plot_data=plot_data,
                regression_slope=float(slope),
                regression_intercept=float(intercept),
                slope_stderr=float(fit.stderr) if math.isfinite(fit.stderr) else None,
                intercept_stderr=float(fit.intercept_stderr) if math.isfinite(fit.intercept_stderr) else None,
                n_points=len(inv_t),
                confidence_level=level,
                ea_ci_low_kj_mol=ci_low,
                ea_ci_high_kj_mol=ci_high,
                ea_ci_status=ci_status,
                ea_ci_withheld_reason=ci_reason,
                intercept_semantics=INTERCEPT_SEMANTICS["friedman"],
            )
        )

    return results


def kas_analysis(
    heating_rates: list[float],
    temperature_data: list[np.ndarray],
    conversion_data: list[np.ndarray],
    alpha_values: Optional[list[float]] = None,
    confidence_level: float = KINETICS_DEFAULT_CONFIDENCE_LEVEL,
) -> list[KineticResult]:
    """
    Kissinger-Akahira-Sunose (KAS) integral isoconversional analysis.

    At each conversion α the method fits

        ln(β / T_α²) = -Ea / (R · T_α) + ln[A · R / (Ea · g(α))]

    It rests on the Murray-White approximation of the temperature integral,
    which is about ten times more accurate than Doyle's (used by OFW) over the
    usual Ea/RT range of 20-60.  The Ea interval is the same Student-t slope
    interval as OFW/Friedman, propagated through Ea = -slope · R.
    """
    if alpha_values is None:
        alpha_values = np.arange(0.1, 0.95, 0.05).tolist()
    level = _coerce_confidence_level(confidence_level)
    beta = np.asarray(heating_rates, dtype=float)
    if len(beta) != len(temperature_data) or len(beta) != len(conversion_data):
        raise ValueError(
            "heating_rates, temperature_data, and conversion_data must all "
            "have the same number of elements."
        )

    results: list[KineticResult] = []
    for alpha in alpha_values:
        inv_t: list[float] = []
        ln_beta_t2: list[float] = []
        for b, t_arr, a_arr in zip(beta, temperature_data, conversion_data):
            t_celsius = _temperature_at_alpha(np.asarray(t_arr, dtype=float), np.asarray(a_arr, dtype=float), float(alpha))
            if t_celsius is None:
                continue
            t_kelvin = t_celsius + 273.15
            inv_t.append(1.0 / t_kelvin)
            ln_beta_t2.append(float(np.log(b / t_kelvin**2)))
        if len(inv_t) < 2:
            continue

        x = np.asarray(inv_t)
        y = np.asarray(ln_beta_t2)
        fit = stats.linregress(x, y)
        slope, intercept = fit.slope, fit.intercept
        ci_low, ci_high, ci_status, ci_reason = _slope_ea_ci(
            slope=slope,
            slope_stderr=float(fit.stderr),
            n_points=len(x),
            confidence_level=level,
            slope_to_ea_factor=GAS_CONSTANT_R / 1000.0,
        )
        x_fit = np.linspace(x.min(), x.max(), 200)
        results.append(
            KineticResult(
                method="kas",
                activation_energy=float(-slope * GAS_CONSTANT_R / 1000.0),
                pre_exponential=None,
                r_squared=float(fit.rvalue**2),
                plot_data={
                    "alpha": float(alpha),
                    "inv_t": x.tolist(),
                    "ln_beta_t2": y.tolist(),
                    "x_fit": x_fit.tolist(),
                    "y_fit": (slope * x_fit + intercept).tolist(),
                    "xlabel": "1/T  (K⁻¹)",
                    "ylabel": "ln(β / T²)  (K⁻² min⁻¹)",
                },
                regression_slope=float(slope),
                regression_intercept=float(intercept),
                slope_stderr=float(fit.stderr) if math.isfinite(fit.stderr) else None,
                intercept_stderr=float(fit.intercept_stderr) if math.isfinite(fit.intercept_stderr) else None,
                n_points=len(x),
                confidence_level=level,
                ea_ci_low_kj_mol=ci_low,
                ea_ci_high_kj_mol=ci_high,
                ea_ci_status=ci_status,
                ea_ci_withheld_reason=ci_reason,
                intercept_semantics=INTERCEPT_SEMANTICS["kas"],
            )
        )
    return results


# Vyazovkin: Ea is searched in this range (kJ/mol).
VYAZOVKIN_EA_BOUNDS_KJ = (5.0, 800.0)
# No interval is reported for Vyazovkin: the Phi-ratio F-test is degenerate
# when Phi_min is close to its floor n(n-1) (consistent data) — the ratio then
# stays below the F quantile across the whole low-Ea range, so one bound never
# exists.  KAS and Friedman give regression intervals at the same alpha.
VYAZOVKIN_CI_METHOD = (
    "not computed for the Vyazovkin minimisation; use the KAS or Friedman "
    "regression interval at the same conversion"
)


def _log_p_senum_yang(x: np.ndarray) -> np.ndarray:
    """log of the temperature-integral function p(x), Senum-Yang 4th-degree rational form.

    p(x) = exp(-x)/x * (x^3+18x^2+88x+96)/(x^4+20x^3+120x^2+240x+120); the
    relative error is below 1e-5 for x > 20.  Returned in log form so a large
    Ea/RT never underflows.
    """
    x = np.asarray(x, dtype=float)
    numerator = x**3 + 18.0 * x**2 + 88.0 * x + 96.0
    denominator = x**4 + 20.0 * x**3 + 120.0 * x**2 + 240.0 * x + 120.0
    return -x - np.log(x) + np.log(numerator) - np.log(denominator)


def _log_temperature_integral(ea_j: float, t_low_k: np.ndarray, t_high_k: np.ndarray) -> np.ndarray:
    """log of J = integral of exp(-Ea/RT) dT from t_low to t_high (t_low <= 0 means from 0 K)."""
    t_high_k = np.asarray(t_high_k, dtype=float)
    t_low_k = np.asarray(t_low_k, dtype=float)
    log_high = _log_p_senum_yang(ea_j / (GAS_CONSTANT_R * t_high_k))
    with np.errstate(divide="ignore", invalid="ignore"):
        log_low = np.where(
            t_low_k > 0.0,
            _log_p_senum_yang(ea_j / (GAS_CONSTANT_R * np.where(t_low_k > 0.0, t_low_k, 1.0))),
            -np.inf,
        )
    # p(x_high) - p(x_low) with x_high < x_low, computed as p_high * (1 - p_low/p_high).
    return np.log(ea_j / GAS_CONSTANT_R) + log_high + np.log1p(-np.exp(log_low - log_high))


def _vyazovkin_phi(ea_kj: float, beta: np.ndarray, t_low_k: np.ndarray, t_high_k: np.ndarray) -> float:
    """Phi(Ea) = sum over i != j of J_i beta_j / (J_j beta_i); its minimum is n(n-1)."""
    log_j = _log_temperature_integral(ea_kj * 1000.0, t_low_k, t_high_k)
    log_ratio = (log_j[:, None] - log_j[None, :]) + (np.log(beta)[None, :] - np.log(beta)[:, None])
    off_diagonal = ~np.eye(beta.size, dtype=bool)
    return float(np.sum(np.exp(log_ratio[off_diagonal])))


def vyazovkin_analysis(
    heating_rates: list[float],
    temperature_data: list[np.ndarray],
    conversion_data: list[np.ndarray],
    alpha_values: Optional[list[float]] = None,
    confidence_level: float = KINETICS_DEFAULT_CONFIDENCE_LEVEL,
    delta_alpha: Optional[float] = None,
) -> list[KineticResult]:
    """
    Advanced Vyazovkin integral isoconversional analysis.

    At each conversion α, Ea minimises

        Phi(Ea) = sum_i sum_{j != i} J(Ea, T_i,α) β_j / [J(Ea, T_j,α) β_i]

    where J is the temperature integral of exp(-Ea/RT) from the temperature
    at α - Δα to the temperature at α (ICTAC Kinetics Committee recommended
    form: it does not assume Ea is constant from α = 0, unlike OFW/KAS and the
    original Vyazovkin method).  J uses the Senum-Yang approximation, which
    is accurate to 1e-5 for Ea/RT > 20, so no linearisation error remains.

    ``delta_alpha`` defaults to the spacing of ``alpha_values`` (0.05 for a
    single level).  No Ea interval is reported (see ``VYAZOVKIN_CI_METHOD``).
    There is no regression, so ``r_squared``, slope and intercept are ``None``.
    """
    if alpha_values is None:
        alpha_values = np.arange(0.1, 0.95, 0.05).tolist()
    level = _coerce_confidence_level(confidence_level)
    beta = np.asarray(heating_rates, dtype=float)
    if len(beta) != len(temperature_data) or len(beta) != len(conversion_data):
        raise ValueError(
            "heating_rates, temperature_data, and conversion_data must all "
            "have the same number of elements."
        )
    if delta_alpha is None:
        spacing = np.diff(np.sort(np.asarray(alpha_values, dtype=float)))
        spacing = spacing[spacing > 0]
        delta_alpha = float(spacing.min()) if spacing.size else 0.05
    low_kj, high_kj = VYAZOVKIN_EA_BOUNDS_KJ
    grid = np.geomspace(low_kj, high_kj, 400)

    results: list[KineticResult] = []
    for alpha in alpha_values:
        rates: list[float] = []
        t_high: list[float] = []
        t_low: list[float] = []
        lower_alpha = float(alpha) - float(delta_alpha)
        for b, t_arr, a_arr in zip(beta, temperature_data, conversion_data):
            t_arr = np.asarray(t_arr, dtype=float)
            a_arr = np.asarray(a_arr, dtype=float)
            t_alpha = _temperature_at_alpha(t_arr, a_arr, float(alpha))
            if t_alpha is None:
                continue
            t_previous = _temperature_at_alpha(t_arr, a_arr, lower_alpha) if lower_alpha > 0.0 else None
            if lower_alpha > 0.0 and t_previous is None:
                continue
            rates.append(float(b))
            t_high.append(t_alpha + 273.15)
            t_low.append(t_previous + 273.15 if t_previous is not None else 0.0)
        if len(rates) < 2:
            continue

        b_arr = np.asarray(rates)
        hi_arr = np.asarray(t_high)
        lo_arr = np.asarray(t_low)
        phi = np.array([_vyazovkin_phi(ea, b_arr, lo_arr, hi_arr) for ea in grid])
        best = int(np.argmin(phi))
        lo_bracket = grid[max(best - 1, 0)]
        hi_bracket = grid[min(best + 1, grid.size - 1)]
        refined = optimize.minimize_scalar(
            lambda ea: _vyazovkin_phi(ea, b_arr, lo_arr, hi_arr),
            bounds=(lo_bracket, hi_bracket),
            method="bounded",
            options={"xatol": 1e-6},
        )
        ea_min = float(refined.x)
        phi_min = float(refined.fun)

        n = len(rates)
        ci_low = ci_high = None
        ci_status, ci_reason = "withheld", "ea_ci_not_defined_for_vyazovkin_minimisation"

        window = (grid >= ea_min / 1.6) & (grid <= ea_min * 1.6)
        results.append(
            KineticResult(
                method="vyazovkin",
                activation_energy=ea_min,
                pre_exponential=None,
                r_squared=None,
                plot_data={
                    "alpha": float(alpha),
                    "x_obs": [ea_min],
                    "y_obs": [1.0],
                    "x_fit": grid[window].tolist(),
                    "y_fit": (phi[window] / phi_min).tolist(),
                    "xlabel": "Ea  (kJ/mol)",
                    "ylabel": "Φ(Ea) / Φmin",
                    "delta_alpha": float(delta_alpha),
                },
                n_points=n,
                confidence_level=level,
                ea_ci_low_kj_mol=ci_low,
                ea_ci_high_kj_mol=ci_high,
                ea_ci_status=ci_status,
                ea_ci_withheld_reason=ci_reason,
                intercept_semantics=INTERCEPT_SEMANTICS["vyazovkin"],
            )
        )
    return results


def compute_conversion(
    temperature: np.ndarray,
    signal: np.ndarray,
    baseline: Optional[np.ndarray] = None,
    mode: str = "dsc",
) -> np.ndarray:
    """
    Convert a DSC or TGA signal to fractional conversion α (0–1).

    Parameters
    ----------
    temperature : np.ndarray
        Temperature axis (°C or K – only used as the integration variable).
    signal : np.ndarray
        For DSC: heat-flow signal (mW or mW/mg).
        For TGA: sample mass (mg or %).
    baseline : np.ndarray, optional
        Baseline signal to subtract before integration (DSC only).
        For TGA this parameter is ignored.
    mode : {'dsc', 'tga'}
        'dsc' uses cumulative integration of (signal − baseline).
        'tga' uses (m0 − m) / (m0 − mf).

    Returns
    -------
    np.ndarray
        Conversion array of the same length as *signal*, values in [0, 1].

    Raises
    ------
    ValueError
        If the total area/mass change is zero (degenerate signal).
    """
    temperature = np.asarray(temperature, dtype=float)
    signal = np.asarray(signal, dtype=float)

    if mode.lower() == "tga":
        m0 = signal[0]
        mf = signal[-1]
        delta = m0 - mf
        if np.isclose(delta, 0.0):
            raise ValueError(
                "TGA signal shows no mass change; cannot compute conversion."
            )
        alpha = (m0 - signal) / delta
        return np.clip(alpha, 0.0, 1.0)

    # DSC mode ----------------------------------------------------------------
    if baseline is None:
        # Linear baseline between first and last point
        baseline = np.linspace(signal[0], signal[-1], len(signal))
    else:
        baseline = np.asarray(baseline, dtype=float)

    corrected = signal - baseline

    # Cumulative trapezoid integration with respect to temperature
    cumulative = integrate.cumulative_trapezoid(corrected, temperature, initial=0.0)
    total_area = cumulative[-1]

    if np.isclose(total_area, 0.0):
        raise ValueError(
            "DSC signal area is zero after baseline subtraction; "
            "cannot compute conversion."
        )

    alpha = cumulative / total_area
    return np.clip(alpha, 0.0, 1.0)


def _resolve_kinetic_method(method: str) -> tuple[str, str]:
    token = str(method or "").strip().lower().replace("_", " ").replace("-", " ")
    if token in {"kissinger"}:
        return "kissinger", "Kissinger"
    if token in {"ofw", "ozawa flynn wall", "ozawa flynnwall"}:
        return "ofw", "Ozawa-Flynn-Wall"
    if token in {"friedman"}:
        return "friedman", "Friedman"
    if token in {"kas", "kissinger akahira sunose"}:
        return "kas", "Kissinger-Akahira-Sunose"
    if token in {"vyazovkin", "advanced vyazovkin"}:
        return "vyazovkin", "Vyazovkin"
    raise ValueError(f"Unsupported kinetic method: {method}")


def _kinetics_rows(method_id: str, results: list[KineticResult]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in results:
        row: dict[str, Any] = {
            "activation_energy_kj_mol": float(item.activation_energy),
            "r_squared": float(item.r_squared) if item.r_squared is not None else None,
        }
        if item.pre_exponential is not None:
            row["pre_exponential"] = float(item.pre_exponential)
        alpha = (item.plot_data or {}).get("alpha")
        if alpha is not None:
            row["alpha"] = float(alpha)
        row["regression_intercept"] = (
            float(item.regression_intercept) if item.regression_intercept is not None else None
        )
        row["intercept_semantics"] = item.intercept_semantics
        row["n_points"] = int(item.n_points) if item.n_points is not None else None
        row["confidence_level"] = (
            float(item.confidence_level) if item.confidence_level is not None else None
        )
        row["ea_ci_method"] = _ci_method(method_id)
        row["ea_ci_status"] = item.ea_ci_status
        row["activation_energy_ci_low_kj_mol"] = (
            float(item.ea_ci_low_kj_mol) if item.ea_ci_low_kj_mol is not None else None
        )
        row["activation_energy_ci_high_kj_mol"] = (
            float(item.ea_ci_high_kj_mol) if item.ea_ci_high_kj_mol is not None else None
        )
        if item.ea_ci_withheld_reason:
            row["ea_ci_withheld_reason"] = item.ea_ci_withheld_reason
        if method_id == "kissinger":
            row["regression_axis_x"] = "1/Tp"
            row["regression_axis_y"] = "ln(beta/Tp^2)"
            row["ln_a_min_inv"] = (
                float(item.ln_a_min_inv) if item.ln_a_min_inv is not None else None
            )
        rows.append(row)
    return rows


def ea_alpha_dependence(activation_energies: list[float]) -> dict[str, Any]:
    """How strongly Ea varies over the alpha grid, and whether that signals several steps.

    The spread is (max - min) / mean.  Above ``EA_ALPHA_DEPENDENCE_THRESHOLD``
    the process is treated as multi-step: a single Ea, and single-step
    methods such as Kissinger, do not describe it.
    """
    values = [float(v) for v in activation_energies if v is not None and np.isfinite(v)]
    if len(values) < 2 or not np.mean(values) > 0.0:
        return {
            "activation_energy_relative_spread": None,
            "ea_alpha_dependence": "not_assessed",
            "ea_alpha_dependence_threshold": EA_ALPHA_DEPENDENCE_THRESHOLD,
        }
    spread = (max(values) - min(values)) / float(np.mean(values))
    return {
        "activation_energy_relative_spread": float(spread),
        "ea_alpha_dependence": "multi_step_likely" if spread > EA_ALPHA_DEPENDENCE_THRESHOLD else "single_step_consistent",
        "ea_alpha_dependence_threshold": EA_ALPHA_DEPENDENCE_THRESHOLD,
    }


def _ci_method(method_id: str) -> str:
    return VYAZOVKIN_CI_METHOD if method_id == "vyazovkin" else KINETICS_CI_METHOD


def _kinetics_summary(method_id: str, results: list[KineticResult]) -> dict[str, Any]:
    if method_id == "kissinger":
        result = results[0]
        return {
            "activation_energy_kj_mol": float(result.activation_energy),
            "pre_exponential": float(result.pre_exponential) if result.pre_exponential is not None else None,
            "r_squared": float(result.r_squared) if result.r_squared is not None else None,
            "regression_intercept": float(result.regression_intercept) if result.regression_intercept is not None else None,
            "intercept_semantics": result.intercept_semantics,
            "ln_a_min_inv": float(result.ln_a_min_inv) if result.ln_a_min_inv is not None else None,
            "n_points": int(result.n_points) if result.n_points is not None else None,
            "confidence_level": float(result.confidence_level) if result.confidence_level is not None else None,
            "ea_ci_method": KINETICS_CI_METHOD,
            "ea_ci_ols_assumptions": KINETICS_OLS_ASSUMPTIONS,
            "ea_ci_scope": KINETICS_CI_SCOPE,
            "ea_ci_status": result.ea_ci_status,
            "ea_ci_withheld_reason": result.ea_ci_withheld_reason or "",
            "activation_energy_ci_low_kj_mol": float(result.ea_ci_low_kj_mol) if result.ea_ci_low_kj_mol is not None else None,
            "activation_energy_ci_high_kj_mol": float(result.ea_ci_high_kj_mol) if result.ea_ci_high_kj_mol is not None else None,
        }

    ea = [float(item.activation_energy) for item in results]
    r2 = [float(item.r_squared) for item in results if item.r_squared is not None]
    ci_lows = [float(item.ea_ci_low_kj_mol) for item in results if item.ea_ci_low_kj_mol is not None]
    ci_highs = [float(item.ea_ci_high_kj_mol) for item in results if item.ea_ci_high_kj_mol is not None]
    levels = {float(item.confidence_level) for item in results if item.confidence_level is not None}
    dependence = ea_alpha_dependence(ea)
    return {
        "conversion_point_count": len(results),
        "activation_energy_min_kj_mol": min(ea) if ea else None,
        "activation_energy_max_kj_mol": max(ea) if ea else None,
        "activation_energy_mean_kj_mol": float(np.mean(ea)) if ea else None,
        **dependence,
        "mean_r_squared": float(np.mean(r2)) if r2 else None,
        "confidence_level": levels.pop() if len(levels) == 1 else None,
        "ea_ci_method": _ci_method(method_id),
        "ea_ci_ols_assumptions": KINETICS_OLS_ASSUMPTIONS if method_id != "vyazovkin" else None,
        "ea_ci_scope": KINETICS_CI_SCOPE,
        "ea_ci_computed_count": sum(1 for item in results if item.ea_ci_status == "computed"),
        "ea_ci_withheld_count": sum(1 for item in results if item.ea_ci_status == "withheld"),
        "activation_energy_ci_low_min_kj_mol": min(ci_lows) if ci_lows else None,
        "activation_energy_ci_high_max_kj_mol": max(ci_highs) if ci_highs else None,
    }


def _kinetics_scientific_context(method_id: str, label: str, results: list[KineticResult]) -> dict[str, Any]:
    equations: list[dict[str, Any]]
    if method_id == "kissinger":
        equations = [
            build_equation(
                "Kissinger Linearization",
                "ln(beta / Tp^2) = -Ea / (R * Tp) + ln(A * R / Ea)",
            )
        ]
    elif method_id == "ofw":
        equations = [
            build_equation(
                "OFW Approximation",
                "log(beta) = -0.4567 * Ea / (R * T_alpha) + C",
            )
        ]
    elif method_id == "kas":
        equations = [
            build_equation(
                "KAS Linearization",
                "ln(beta / T_alpha^2) = -Ea / (R * T_alpha) + ln(A * R / (Ea * g(alpha)))",
            )
        ]
    elif method_id == "vyazovkin":
        equations = [
            build_equation(
                "Advanced Vyazovkin",
                "min over Ea of sum_i sum_{j!=i} J(Ea, T_i) beta_j / (J(Ea, T_j) beta_i), "
                "J = integral of exp(-Ea/RT) dT from T(alpha - d_alpha) to T(alpha)",
            )
        ]
    else:
        equations = [
            build_equation(
                "Friedman Differential Form",
                "ln(dalpha/dt) = -Ea / (R * T_alpha) + ln(A * f(alpha))",
            )
        ]

    interpretations = [
        build_interpretation(
            "Kinetic analysis finished successfully.",
            metric="result_count",
            value=len(results),
            unit="result rows",
        )
    ]
    if results:
        interpretations.append(
            build_interpretation(
                "Representative activation energy result.",
                metric="activation_energy_kj_mol",
                value=float(results[0].activation_energy),
                unit="kJ/mol",
            )
        )
        first = results[0]
        if first.ea_ci_status == "computed" and first.ea_ci_low_kj_mol is not None:
            interpretations.append(
                build_interpretation(
                    f"Ea {first.confidence_level:.0%} confidence interval "
                    f"[{first.ea_ci_low_kj_mol:.2f}, {first.ea_ci_high_kj_mol:.2f}] kJ/mol "
                    f"({_ci_method(method_id)}).",
                    metric="activation_energy_ci",
                    value={"low": float(first.ea_ci_low_kj_mol), "high": float(first.ea_ci_high_kj_mol)},
                    unit="kJ/mol",
                )
            )
        elif first.ea_ci_status == "withheld":
            interpretations.append(
                build_interpretation(
                    f"Ea confidence interval withheld: {first.ea_ci_withheld_reason}.",
                    metric="activation_energy_ci",
                    value=None,
                    unit="kJ/mol",
                )
            )

    if method_id != "kissinger" and results:
        dependence = ea_alpha_dependence([item.activation_energy for item in results])
        if dependence["ea_alpha_dependence"] == "multi_step_likely":
            interpretations.append(
                build_interpretation(
                    f"Ea varies by {dependence['activation_energy_relative_spread']:.0%} of its mean across "
                    "conversion; a multi-step process is likely, so a single Ea or a single-step "
                    "method such as Kissinger does not describe it.",
                    metric="activation_energy_relative_spread",
                    value=dependence["activation_energy_relative_spread"],
                    unit="fraction of mean",
                )
            )
    r2 = [float(item.r_squared) for item in results if item.r_squared is not None]
    fit_quality = build_fit_quality(
        {
            "evaluated_rows": len(results),
            "mean_r_squared": float(np.mean(r2)) if r2 else None,
            "min_r_squared": min(r2) if r2 else None,
            "max_r_squared": max(r2) if r2 else None,
        }
    )
    base_context = build_scientific_context(
        methodology={
            "analysis_family": "Kinetic Analysis",
            "method": label,
            "temperature_scale": "kelvin",
            "ea_ci_method": _ci_method(method_id),
            "ea_ci_ols_assumptions": KINETICS_OLS_ASSUMPTIONS if method_id != "vyazovkin" else None,
            "ea_ci_scope": KINETICS_CI_SCOPE,
            "confidence_level": float(results[0].confidence_level) if results and results[0].confidence_level is not None else None,
            "intercept_semantics": INTERCEPT_SEMANTICS.get(method_id),
        },
        equations=equations,
        numerical_interpretation=interpretations,
        fit_quality=fit_quality,
        limitations=[
            "Interpretation quality depends on heating-rate spread and conversion interpolation quality.",
            KINETICS_OLS_ASSUMPTIONS,
            KINETICS_CI_SCOPE,
            "The regression intercept is not ln(A) on its own; see intercept_semantics for the method-specific meaning.",
        ],
    )
    reasoning = build_scientific_reasoning(
        analysis_type=label,
        summary=_kinetics_summary(method_id, results),
        rows=_kinetics_rows(method_id, results),
        metadata={},
        fit_quality=fit_quality,
        validation={},
    )
    merged = dict(base_context)
    merged.update(reasoning)
    return merged


def run_kinetic_analysis(
    method: str,
    *,
    heating_rates: list[float],
    peak_temperatures: list[float] | None = None,
    temperature_data: list[np.ndarray] | None = None,
    conversion_data: list[np.ndarray] | None = None,
    dalpha_dt_data: list[np.ndarray] | None = None,
    alpha_values: Optional[list[float]] = None,
    confidence_level: float = KINETICS_DEFAULT_CONFIDENCE_LEVEL,
) -> dict[str, Any]:
    """
    Unified kinetics runner with report-ready payloads.

    Returns a dict containing method metadata, raw KineticResult rows, summary,
    and scientific_context for normalized report serialization.
    """
    method_id, method_label = _resolve_kinetic_method(method)

    if method_id == "kissinger":
        if peak_temperatures is None:
            raise ValueError("peak_temperatures is required for Kissinger analysis.")
        result = kissinger_analysis(heating_rates, peak_temperatures, confidence_level=confidence_level)
        results = [result]
    elif method_id in {"kas", "vyazovkin"}:
        if temperature_data is None or conversion_data is None:
            raise ValueError(f"temperature_data and conversion_data are required for {method_label} analysis.")
        analysis = kas_analysis if method_id == "kas" else vyazovkin_analysis
        results = analysis(
            heating_rates,
            temperature_data,
            conversion_data,
            alpha_values=alpha_values,
            confidence_level=confidence_level,
        )
    elif method_id == "ofw":
        if temperature_data is None or conversion_data is None:
            raise ValueError("temperature_data and conversion_data are required for OFW analysis.")
        results = ozawa_flynn_wall_analysis(
            heating_rates,
            temperature_data,
            conversion_data,
            alpha_values=alpha_values,
            confidence_level=confidence_level,
        )
    else:
        if temperature_data is None or conversion_data is None or dalpha_dt_data is None:
            raise ValueError(
                "temperature_data, conversion_data, and dalpha_dt_data are required for Friedman analysis."
            )
        results = friedman_analysis(
            heating_rates,
            temperature_data,
            conversion_data,
            dalpha_dt_data,
            alpha_values=alpha_values,
            confidence_level=confidence_level,
        )

    rows = _kinetics_rows(method_id, results)
    summary = _kinetics_summary(method_id, results)
    scientific_context = _kinetics_scientific_context(method_id, method_label, results)

    return {
        "method_id": method_id,
        "method_label": method_label,
        "results": results,
        "rows": rows,
        "summary": summary,
        "scientific_context": scientific_context,
    }
