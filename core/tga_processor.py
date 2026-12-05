"""
tga_processor.py
----------------
Thermogravimetric Analysis (TGA) processing pipeline.

TGA measures the change in mass of a sample as a function of temperature
(or time) under a controlled atmosphere.  The primary outputs are:

  - TGA curve         : mass (%) vs. temperature
  - DTG curve         : derivative of mass with respect to temperature
                        (dm/dT, %/degC).  Peaks in -DTG correspond to mass
                        loss events.
  - Mass-loss steps   : onset, endset, midpoint temperatures and the
                        percentage of mass lost in each decomposition step.

Pipeline
--------
    raw data
        -> smooth()         : noise reduction (Savitzky-Golay by default);
                              PR-17 windows may be declared in degC and are
                              converted to points via the median sample spacing
        -> compute_dtg()    : numerical differentiation to obtain DTG
        -> measure_residual_mass() : PR-17 optional residual mass at declared
                              target temperatures (interpolated; out-of-range
                              targets withheld, never extrapolated)
        -> detect_steps()   : locate decomposition steps via DTG peak finding
        -> compute_dtg_per_min()   : PR-17 optional DTG in %/min — emitted only
                              with a traceable heating rate (resolve_beta
                              provenance gate), otherwise withheld
        -> TGAResult        : structured output dataclass

Usage example
-------------
    import numpy as np
    from core.tga_processor import TGAProcessor

    temperature = np.linspace(30, 800, 2000)
    mass_percent = ...   # experimental data

    result = TGAProcessor(temperature, mass_percent).process()
    for step in result.steps:
        print(step.onset_temperature, step.mass_loss_percent)
"""

from __future__ import annotations

import numpy as np
from dataclasses import dataclass, field
from typing import List, Optional

from core.preprocessing import smooth_signal, compute_derivative
from core.baseline import correct_baseline
from core.peak_analysis import find_thermal_peaks, ThermalPeak
from core.units_dimensional import resolve_beta


TGA_UNIT_AUTO_THRESHOLD = 105.0
# Default Savitzky-Golay window for the mass curve and the DTG, in degC.
# A point count means a different physical window at every acquisition step:
# 11 points is 0.55 degC at 0.05 degC spacing (noise survives into the DTG
# and splits steps) and 22 degC at 2 degC spacing.
TGA_DEFAULT_SMOOTHING_WINDOW_C = 12.0
TGA_UNIT_MODES = {"auto", "percent", "absolute_mass"}
_PERCENT_SIGNAL_UNITS = {"%", "percent", "mass_percent", "mass %", "wt%", "wt %"}
_ABSOLUTE_SIGNAL_UNITS = {"mg", "milligram", "milligrams", "g", "gram", "grams"}


def normalize_tga_unit_mode(unit_mode: str | None) -> str:
    """Return a stable TGA unit-mode identifier."""
    token = str(unit_mode or "auto").strip().lower()
    if token in {"mass_percent", "percent"}:
        return "percent"
    if token in {"absolute_mass", "mass", "mg", "g"}:
        return "absolute_mass"
    return "auto"


def resolve_tga_unit_interpretation(
    mass_signal,
    *,
    unit_mode: str | None = "auto",
    signal_unit: str | None = None,
    initial_mass_mg: float | None = None,
) -> dict[str, object]:
    """
    Resolve how a TGA mass signal should be interpreted and converted to percent.

    The returned context is additive workflow metadata. It makes any auto-mode
    inference explicit without changing the normalized result contract.
    """
    raw_mass = np.asarray(mass_signal, dtype=float)
    declared_mode = normalize_tga_unit_mode(unit_mode)
    signal_unit_token = str(signal_unit or "").strip().lower()
    signal_max = float(np.nanmax(raw_mass)) if raw_mass.size else float("nan")

    resolved_mode = declared_mode
    auto_inference_used = declared_mode == "auto"
    interpretation_status = "accepted"
    inference_basis = f"declared_{declared_mode}"
    review_reason = ""

    if declared_mode == "auto":
        if signal_unit_token in _PERCENT_SIGNAL_UNITS:
            resolved_mode = "percent"
            inference_basis = "signal_unit_percent"
        elif signal_unit_token in _ABSOLUTE_SIGNAL_UNITS:
            resolved_mode = "absolute_mass"
            inference_basis = "signal_unit_absolute_mass"
        elif raw_mass.size and signal_max > TGA_UNIT_AUTO_THRESHOLD:
            resolved_mode = "absolute_mass"
            inference_basis = "signal_max_gt_105"
        else:
            resolved_mode = "percent"
            inference_basis = "signal_max_le_105_default_percent"
            interpretation_status = "review"
            review_reason = (
                "Auto mode defaulted to percent because the signal range stayed at or below 105; "
                "explicit unit mode is recommended for low-range TGA inputs."
            )

    reference_source = "not_required"
    reference_value = None
    if resolved_mode == "absolute_mass":
        reference_value = initial_mass_mg if initial_mass_mg is not None else (float(raw_mass[0]) if raw_mass.size else None)
        reference_source = "initial_mass_mg" if initial_mass_mg is not None else "first_signal_value"
        if reference_value is None or reference_value <= 0:
            raise ValueError(
                "Cannot convert mass signal to percent: reference mass is zero or negative. "
                "Supply a positive initial_mass_mg."
            )
        mass_percent = raw_mass / float(reference_value) * 100.0
    else:
        mass_percent = raw_mass

    return {
        "mass_percent": mass_percent,
        "declared_unit_mode": declared_mode,
        "resolved_unit_mode": resolved_mode,
        "auto_inference_used": auto_inference_used,
        "unit_interpretation_status": interpretation_status,
        "unit_inference_basis": inference_basis,
        "unit_review_reason": review_reason,
        "unit_reference_source": reference_source,
        "unit_reference_value": reference_value,
        "signal_unit": signal_unit or "",
        "signal_max": signal_max,
    }


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class MassLossStep:
    """
    Represents a single decomposition / mass-loss step in a TGA experiment.

    Temperatures are in the same unit supplied to TGAProcessor (typically
    degrees Celsius).  Mass values are expressed as percentages of the
    initial sample mass.

    Attributes
    ----------
    onset_temperature : float
        Temperature at which significant mass loss begins, determined by the
        tangent intersection method on the TGA curve.
    endset_temperature : float
        Temperature at which the mass-loss step is essentially complete,
        determined by the tangent intersection method on the TGA curve.
    midpoint_temperature : float
        Midpoint of the step, taken as the temperature of the corresponding
        DTG peak (maximum rate of mass loss).
    mass_loss_percent : float
        Percentage of the *initial* sample mass lost during this step.
    mass_loss_mg : float or None
        Absolute mass lost in milligrams.  Populated only when
        ``initial_mass_mg`` is provided to TGAProcessor.
    residual_percent : float or None
        Remaining mass (as % of initial mass) immediately after the step
        ends, i.e., at ``endset_temperature``.
    dtg_peak_temperature : float or None
        Temperature of the DTG peak (same as ``midpoint_temperature`` unless
        overridden).  Stored separately for clarity.
    """

    onset_temperature: float
    endset_temperature: float
    midpoint_temperature: float
    mass_loss_percent: float
    mass_loss_mg: Optional[float] = None
    residual_percent: Optional[float] = None
    dtg_peak_temperature: Optional[float] = None


@dataclass
class ResidualMassPoint:
    """
    Residual mass evaluated at a declared target temperature (PR-17).

    The value is interpolated on the *smoothed* mass-% curve.  Targets
    outside the measured range are withheld with an explicit reason rather
    than extrapolated.

    Attributes
    ----------
    target_temperature : float
        The requested temperature (same unit as the measurement axis).
    residual_mass_percent : float or None
        Interpolated remaining mass in % of initial mass.  None when
        withheld.
    residual_mass_mg : float or None
        Remaining mass in mg — only when ``initial_mass_mg`` is known.
    withheld_reason : str or None
        Why the value was withheld (e.g. ``target_outside_measured_range``,
        ``target_not_finite``).
    """

    target_temperature: float
    residual_mass_percent: Optional[float] = None
    residual_mass_mg: Optional[float] = None
    withheld_reason: Optional[str] = None


@dataclass
class TGAResult:
    """
    Full results of a TGA processing run.

    Attributes
    ----------
    steps : list of MassLossStep
        Detected decomposition steps, ordered by onset temperature.
    dtg_peaks : list of ThermalPeak
        Peak objects from the DTG curve as returned by
        :func:`~core.peak_analysis.find_thermal_peaks`.
    dtg_signal : np.ndarray
        Computed DTG curve (dm/dT) in units of %/degC (or %/K), same length
        as the temperature array.
    smoothed_signal : np.ndarray
        TGA mass-% signal after smoothing.
    total_mass_loss_percent : float
        Net mass loss from the first to the last data point, expressed as a
        percentage of the initial mass.
    residue_percent : float
        Mass remaining at the end of the experiment as a percentage of the
        initial mass.
    metadata : dict
        Arbitrary key-value pairs (e.g., sample name, heating rate, units)
        passed through from the processor.
    """

    steps: List[MassLossStep]
    dtg_peaks: List[ThermalPeak]
    dtg_signal: np.ndarray
    smoothed_signal: np.ndarray
    total_mass_loss_percent: float
    residue_percent: float
    metadata: dict = field(default_factory=dict)
    # --- PR-17 depth fields ------------------------------------------------
    # Residual-mass evaluations at declared target temperatures.
    residual_mass_points: List[ResidualMassPoint] = field(default_factory=list)
    # DTG expressed in %/min: dtg_per_min = dtg (%/degC) * beta (K/min).
    # Emitted ONLY when the heating rate is present and traceable
    # ('user'/'parsed' provenance); otherwise withheld with a reason and
    # this stays None — no %/min is ever synthesised from an index
    # derivative or a fabricated default rate.
    dtg_per_min: Optional[np.ndarray] = None
    dtg_per_min_basis: str = "not_computed"   # 'beta_traceable' | 'withheld' | 'not_computed'
    dtg_per_min_withheld_reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Helper: step evaluation (ISO 11358-style plateau construction)
# ---------------------------------------------------------------------------

# A step's extent is where -DTG stays above this fraction of its peak value.
# The plateau lines are fitted just outside that extent.  2% keeps the
# plateau windows clear of the step's own tails (which would tilt the lines
# and shrink the measured loss) without wandering into the noise.
STEP_EDGE_DTG_FRACTION = 0.02
# Auto plateau window: as wide as the step itself, never narrower than this.
MIN_AUTO_PLATEAU_WINDOW_C = 5.0


def _plateau_line(
    temperature: np.ndarray,
    mass: np.ndarray,
    lo: int,
    hi: int,
    fallback_index: int,
) -> np.ndarray:
    """Least-squares line ``[slope, intercept]`` through ``mass[lo:hi+1]``.

    A window too short to fit becomes a horizontal line at the mass of
    ``fallback_index`` — the boundary point of the step, which for steps
    that overlap without a plateau between them is the DTG minimum that
    separates them.
    """
    t = temperature[lo:hi + 1]
    if t.size >= 3 and float(np.ptp(t)) > 0.0:
        return np.polyfit(t, mass[lo:hi + 1], 1)
    return np.array([0.0, float(mass[fallback_index])])


def _evaluate_step(
    temperature: np.ndarray,
    mass: np.ndarray,
    neg_dtg: np.ndarray,
    peak_index: int,
    left_bound: int,
    right_bound: int,
    plateau_window_celsius: Optional[float],
) -> tuple[float, float, float, float]:
    """Onset, endset, mass loss and residual for one DTG peak.

    ``left_bound``/``right_bound`` are the DTG minima separating this step
    from its neighbours (or the ends of the curve).  The mass loss is the
    vertical distance between the pre- and post-step plateau lines at the
    DTG peak, so it does not depend on where onset/endset land, nor on the
    sampling density.  Onset and endset are where the inflection tangent
    (slope = DTG at the peak) crosses those plateau lines.

    Returns ``(onset, endset, mass_loss_percent, residual_percent)``.
    """
    threshold = STEP_EDGE_DTG_FRACTION * float(neg_dtg[peak_index])
    start = peak_index
    while start > left_bound and neg_dtg[start] > threshold:
        start -= 1
    end = peak_index
    while end < right_bound and neg_dtg[end] > threshold:
        end += 1

    window = plateau_window_celsius
    if window is None or not window > 0:
        window = max(float(temperature[end] - temperature[start]), MIN_AUTO_PLATEAU_WINDOW_C)
    pre_lo = int(np.searchsorted(temperature, max(temperature[left_bound], temperature[start] - window)))
    post_hi = int(np.searchsorted(temperature, min(temperature[right_bound], temperature[end] + window), side="right")) - 1
    pre = _plateau_line(temperature, mass, pre_lo, start, start)
    post = _plateau_line(temperature, mass, end, post_hi, end)

    t_peak = float(temperature[peak_index])
    mass_loss = float(np.polyval(pre, t_peak) - np.polyval(post, t_peak))

    slope = -float(neg_dtg[peak_index])
    intercept = float(mass[peak_index]) - slope * t_peak

    def _crossing(line: np.ndarray, low: float, high: float) -> float:
        denom = float(line[0]) - slope
        if abs(denom) < 1e-12:
            return t_peak
        return float(np.clip((intercept - float(line[1])) / denom, low, high))

    onset = _crossing(pre, float(temperature[left_bound]), t_peak)
    endset = _crossing(post, t_peak, float(temperature[right_bound]))
    residual = float(np.polyval(post, endset))
    return onset, endset, mass_loss, residual


def _celsius_to_points(temperature: np.ndarray, width_celsius: float) -> int:
    """Convert a temperature-domain width (degC) to a sample count (PR-17).

    Uses the median sample spacing so the window has the same physical
    width regardless of acquisition rate.  The result is at least 3 and
    is clamped to the data length.
    """
    t = np.asarray(temperature, dtype=float)
    n = len(t)
    if n < 2:
        return 3
    d_t = float(np.median(np.abs(np.diff(t))))
    if not np.isfinite(d_t) or d_t <= 0:
        raise ValueError(
            "Cannot express a degC smoothing window on a non-increasing or "
            "degenerate temperature axis."
        )
    points = int(round(float(width_celsius) / d_t))
    return max(3, min(points, n if n % 2 else n - 1))


# ---------------------------------------------------------------------------
# TGAProcessor
# ---------------------------------------------------------------------------

class TGAProcessor:
    """
    Fluent-interface processing pipeline for TGA data.

    Each method returns ``self`` so calls can be chained:

        result = TGAProcessor(T, mass).smooth().compute_dtg().detect_steps().get_result()

    Or use the convenience :meth:`process` method which runs the full
    pipeline in one call.

    Parameters
    ----------
    temperature : array-like
        Temperature array in degrees Celsius (or Kelvin).  Must be
        monotonically increasing and match the length of ``mass_signal``.
    mass_signal : array-like
        TGA mass signal.  Accepted formats:

        - Percentage (0–100 %) – used as-is.
        - Absolute mass in milligrams – automatically converted to % when
          ``initial_mass_mg`` is provided, otherwise the first value is
          used as the 100 % reference.

    initial_mass_mg : float, optional
        Initial sample mass in milligrams.  Required to compute
        ``mass_loss_mg`` in each :class:`MassLossStep`.  If ``mass_signal``
        is in mg this value is also used for the % conversion.
    metadata : dict, optional
        Arbitrary metadata (sample name, atmosphere, heating rate, …)
        forwarded into :class:`TGAResult`.
    """

    def __init__(
        self,
        temperature,
        mass_signal,
        initial_mass_mg: Optional[float] = None,
        metadata: Optional[dict] = None,
        unit_mode: str = "auto",
        signal_unit: str | None = None,
    ):
        self._temperature = np.asarray(temperature, dtype=float)
        raw_mass = np.asarray(mass_signal, dtype=float)

        self._initial_mass_mg = initial_mass_mg
        self._metadata = metadata or {}
        self._unit_context = resolve_tga_unit_interpretation(
            raw_mass,
            unit_mode=unit_mode,
            signal_unit=signal_unit,
            initial_mass_mg=initial_mass_mg,
        )
        self._mass_percent = np.asarray(self._unit_context["mass_percent"], dtype=float)

        # Internal state populated by each pipeline stage
        self._smoothed: Optional[np.ndarray] = None
        self._dtg: Optional[np.ndarray] = None
        self._dtg_peaks: Optional[List[ThermalPeak]] = None
        self._steps: Optional[List[MassLossStep]] = None
        self._result: Optional[TGAResult] = None
        # PR-17 depth state
        self._residual_mass_points: List[ResidualMassPoint] = []
        self._dtg_per_min: Optional[np.ndarray] = None
        self._dtg_per_min_basis: str = "not_computed"
        self._dtg_per_min_withheld_reason: Optional[str] = None
        # Pipeline-step records live here (NOT inside the caller's metadata
        # dict — that object is shared with the dataset) and are merged
        # into the result's metadata copy in get_result().
        self._pipeline_steps: List[dict] = []

    # ------------------------------------------------------------------
    # Pipeline stages
    # ------------------------------------------------------------------

    def get_unit_context(self) -> dict[str, object]:
        """Return the resolved unit-interpretation context for this run."""
        return dict(self._unit_context)

    def smooth(
        self,
        method: str = "savgol",
        *,
        window_celsius: Optional[float] = None,
        sigma_celsius: Optional[float] = None,
        **kwargs,
    ) -> "TGAProcessor":
        """
        Smooth the TGA mass-% signal.

        Parameters
        ----------
        method : str, default 'savgol'
            Smoothing algorithm forwarded to
            :func:`~core.preprocessing.smooth_signal`.
            Options: ``'savgol'``, ``'moving_average'``, ``'gaussian'``.
        window_celsius : float, optional
            PR-17: smoothing window expressed in degrees Celsius rather
            than points (savgol / moving_average only).  Converted to a
            sample count via the median temperature spacing and forced odd;
            takes precedence over ``window_length`` when given.  With
            neither given it defaults to ``TGA_DEFAULT_SMOOTHING_WINDOW_C``.
        sigma_celsius : float, optional
            PR-17: Gaussian sigma expressed in degrees Celsius
            (``method='gaussian'`` only); converted to samples the same way.
        **kwargs
            Additional keyword arguments forwarded to the smoothing function
            (e.g., ``window_length``, ``polyorder`` for Savitzky-Golay).

        Returns
        -------
        TGAProcessor
            ``self`` for method chaining.
        """
        record = {"step": "smooth", "method": method}
        if (
            window_celsius is None
            and method in {"savgol", "moving_average"}
            and "window_length" not in kwargs
            and "window" not in kwargs
        ):
            window_celsius = TGA_DEFAULT_SMOOTHING_WINDOW_C
        if window_celsius is not None:
            if method == "gaussian":
                raise ValueError(
                    "window_celsius applies to windowed smoothing methods "
                    "(savgol, moving_average); use sigma_celsius for gaussian."
                )
            points = _celsius_to_points(self._temperature, float(window_celsius))
            if points % 2 == 0:
                points += 1
            kwargs["window_length"] = points
            record["window_celsius"] = float(window_celsius)
            record["window_length_effective"] = points
        if method == "moving_average" and "window_length" in kwargs:
            # smooth_signal's moving average reads ``window``; without this the
            # requested width (in points or degC) was silently ignored.
            kwargs["window"] = kwargs.pop("window_length")
        if sigma_celsius is not None:
            if method != "gaussian":
                raise ValueError(
                    "sigma_celsius applies to gaussian smoothing only; use "
                    "window_celsius for windowed methods."
                )
            d_t = float(np.median(np.abs(np.diff(self._temperature))))
            kwargs["sigma"] = float(sigma_celsius) / d_t
            record["sigma_celsius"] = float(sigma_celsius)
            record["sigma_effective"] = kwargs["sigma"]
        self._smoothed = smooth_signal(self._mass_percent, method=method, **kwargs)
        self._pipeline_steps.append(record)
        return self

    def compute_dtg(
        self,
        smooth_dtg: bool = True,
        *,
        window_celsius: Optional[float] = None,
        **kwargs,
    ) -> "TGAProcessor":
        """
        Compute the DTG curve (dm/dT) by numerical differentiation.

        The DTG is the first derivative of mass with respect to temperature.
        Peaks in the *negative* DTG correspond to mass-loss events.

        Parameters
        ----------
        smooth_dtg : bool, default True
            Apply an additional Savitzky-Golay pass to the DTG curve to
            suppress differentiation-induced noise.
        window_celsius : float, optional
            PR-17: the DTG smoothing window in degrees Celsius (converted
            to points via the median temperature spacing); takes precedence
            over ``window_length``.  With neither given it defaults to
            ``TGA_DEFAULT_SMOOTHING_WINDOW_C``.
        **kwargs
            Keyword arguments forwarded to :func:`~core.preprocessing.smooth_signal`
            when ``smooth_dtg=True`` (e.g., ``window_length``, ``polyorder``).

        Returns
        -------
        TGAProcessor
            ``self`` for method chaining.

        Raises
        ------
        RuntimeError
            If :meth:`smooth` has not been called before this method.
        """
        if self._smoothed is None:
            raise RuntimeError(
                "Call smooth() before compute_dtg(), or use process() for the full pipeline."
            )

        # Use compute_derivative with smooth_first=False because the signal
        # has already been smoothed.
        dtg = compute_derivative(
            self._temperature,
            self._smoothed,
            order=1,
            smooth_first=False,
        )

        if smooth_dtg:
            if window_celsius is None and "window_length" not in kwargs:
                window_celsius = TGA_DEFAULT_SMOOTHING_WINDOW_C
            if window_celsius is not None:
                window_length = _celsius_to_points(self._temperature, float(window_celsius))
                if window_length % 2 == 0:
                    window_length += 1
            else:
                window_length = kwargs.get("window_length", 11)
            polyorder = kwargs.get("polyorder", 3)
            dtg = smooth_signal(dtg, method="savgol", window_length=window_length, polyorder=polyorder)

        self._dtg = dtg
        return self

    def measure_residual_mass(self, temperatures) -> "TGAProcessor":
        """
        Evaluate the residual mass at declared target temperatures (PR-17).

        For each target, the residual mass is interpolated on the smoothed
        mass-% curve.  Targets outside the measured range — or non-finite
        values — are withheld with an explicit reason rather than
        extrapolated or dropped silently.

        Parameters
        ----------
        temperatures : iterable of float
            Target temperatures in the measurement axis unit.

        Returns
        -------
        TGAProcessor
            ``self`` for method chaining.

        Raises
        ------
        RuntimeError
            If :meth:`smooth` has not been called before this method.
        """
        if self._smoothed is None:
            raise RuntimeError(
                "Call smooth() before measure_residual_mass(), or use "
                "process() for the full pipeline."
            )

        t_min = float(self._temperature[0])
        t_max = float(self._temperature[-1])
        points: List[ResidualMassPoint] = []
        for raw in temperatures or []:
            try:
                target = float(raw)
            except (TypeError, ValueError):
                points.append(
                    ResidualMassPoint(
                        target_temperature=float("nan"),
                        withheld_reason="target_not_finite",
                    )
                )
                continue
            if not np.isfinite(target):
                points.append(
                    ResidualMassPoint(
                        target_temperature=target,
                        withheld_reason="target_not_finite",
                    )
                )
                continue
            if target < t_min or target > t_max:
                points.append(
                    ResidualMassPoint(
                        target_temperature=target,
                        withheld_reason="target_outside_measured_range",
                    )
                )
                continue
            pct = float(np.interp(target, self._temperature, self._smoothed))
            mg = (
                pct / 100.0 * self._initial_mass_mg
                if self._initial_mass_mg is not None
                else None
            )
            points.append(
                ResidualMassPoint(
                    target_temperature=target,
                    residual_mass_percent=pct,
                    residual_mass_mg=mg,
                )
            )

        self._residual_mass_points = points
        self._pipeline_steps.append(
            {
                "step": "measure_residual_mass",
                "targets": [p.target_temperature for p in points],
                "evaluated": sum(1 for p in points if p.withheld_reason is None),
                "withheld": sum(1 for p in points if p.withheld_reason is not None),
            }
        )
        return self

    def compute_dtg_per_min(self) -> "TGAProcessor":
        """
        Express the DTG curve in %/min (PR-17).

        ``%/min = (%/degC) * beta`` where beta is the heating rate in
        K/min (equivalently degC/min).  The conversion is emitted ONLY when
        the heating rate is present and traceable — ``resolve_beta``
        applies the same 'user'/'parsed' provenance gate used for DSC
        beta-correction.  When the gate fails the array stays ``None`` and
        ``dtg_per_min_withheld_reason`` carries the explicit reason; no
        %/min is ever derived from sample-index spacing or a fabricated
        default rate.

        Returns
        -------
        TGAProcessor
            ``self`` for method chaining.

        Raises
        ------
        RuntimeError
            If :meth:`compute_dtg` has not been called before this method.
        """
        if self._dtg is None:
            raise RuntimeError(
                "Call compute_dtg() before compute_dtg_per_min(), or use "
                "process() for the full pipeline."
            )

        beta, reason = resolve_beta(
            self._metadata.get("heating_rate"),
            self._metadata.get("heating_rate_source"),
        )
        if beta is None:
            self._dtg_per_min = None
            self._dtg_per_min_basis = "withheld"
            self._dtg_per_min_withheld_reason = reason
        else:
            self._dtg_per_min = self._dtg * float(beta)
            self._dtg_per_min_basis = "beta_traceable"
            self._dtg_per_min_withheld_reason = None
        self._pipeline_steps.append(
            {
                "step": "compute_dtg_per_min",
                "basis": self._dtg_per_min_basis,
                "withheld_reason": self._dtg_per_min_withheld_reason,
                "heating_rate_k_min": (
                    float(beta) if beta is not None else None
                ),
            }
        )
        return self

    def detect_steps(
        self,
        prominence: Optional[float] = None,
        min_mass_loss: float = 0.5,
        plateau_window_celsius: Optional[float] = None,
        **kwargs,
    ) -> "TGAProcessor":
        """
        Detect mass-loss steps by finding peaks in the negative DTG signal.

        Algorithm
        ---------
        1. Invert the DTG (multiply by -1) so mass-loss events appear as
           positive peaks, and locate them with
           :func:`~core.peak_analysis.find_thermal_peaks`.
        2. Neighbouring steps are separated at the DTG minimum between their
           peaks; each step extends from its peak to where -DTG falls below
           ``STEP_EDGE_DTG_FRACTION`` of the peak value.
        3. Straight lines are fitted to the plateaus just before and after
           the step (ISO 11358-style construction).  ``mass_loss_percent``
           is the vertical distance between those lines at the DTG peak;
           onset and endset are where the inflection tangent crosses them.

        Every window is defined in temperature, so the result does not
        depend on how densely the curve was sampled.

        Parameters
        ----------
        prominence : float, optional
            Minimum peak prominence in %/degC.  If ``None``, it is five times
            the robust noise level of -DTG (1.4826 x MAD), and at least 1 % of
            the largest -DTG value.
        min_mass_loss : float, default 0.5
            Steps with a computed mass loss below this value (in %) are
            discarded as noise artefacts.
        plateau_window_celsius : float, optional
            Width of each plateau fit window in degC.  ``None`` uses the
            step's own width (at least ``MIN_AUTO_PLATEAU_WINDOW_C``).  A
            window never crosses into a neighbouring step.
        **kwargs
            Additional keyword arguments forwarded to
            :func:`~core.peak_analysis.find_thermal_peaks`.
            Supported keys are ``height``, ``distance``, ``width``, and
            ``direction``. Other keys (including the retired, sample-count
            ``search_half_width``) are ignored in this stage.

        Returns
        -------
        TGAProcessor
            ``self`` for method chaining.

        Raises
        ------
        RuntimeError
            If :meth:`compute_dtg` has not been called before this method.
        """
        if self._dtg is None:
            raise RuntimeError(
                "Call compute_dtg() before detect_steps(), or use process() for the full pipeline."
            )

        # Invert DTG: mass-loss events are negative in dm/dT but we want
        # positive peaks for find_thermal_peaks.
        neg_dtg = -self._dtg

        prominence_source = "declared"
        if prominence is None:
            noise = 1.4826 * float(np.median(np.abs(neg_dtg - np.median(neg_dtg))))
            prominence = max(5.0 * noise, 0.01 * float(neg_dtg.max()), 1e-12)
            prominence_source = "auto_noise"

        # Only forward peak-finder-specific kwargs. This prevents smoothing
        # kwargs (e.g., window_length/polyorder) from leaking into
        # find_thermal_peaks via process(..., **kwargs).
        peak_finder_kwargs = {
            key: value
            for key, value in kwargs.items()
            if key in {"height", "distance", "width", "direction"}
        }
        # Mass loss only, and no sample-count spacing rule: the shared
        # detector's default (n // 20 samples) merges steps closer than 5 %
        # of the scan; the noise-scaled prominence already rejects noise.
        peak_finder_kwargs.setdefault("direction", "up")
        peak_finder_kwargs.setdefault("distance", 1)

        dtg_peaks: List[ThermalPeak] = find_thermal_peaks(
            self._temperature,
            neg_dtg,
            prominence=prominence,
            **peak_finder_kwargs,
        )

        # PR-8 canon: TGA's signal axis is mass, not heat flow.  A DTG
        # peak marks a mass-change step event and must not inherit a
        # thermal endotherm/exotherm label from the shared detector.
        for peak in dtg_peaks:
            peak.peak_type = "step"

        self._dtg_peaks = dtg_peaks

        loss_indices = sorted(
            int(peak.peak_index) for peak in dtg_peaks if neg_dtg[int(peak.peak_index)] > 0
        )
        last = len(self._temperature) - 1
        steps: List[MassLossStep] = []
        for k, peak_idx in enumerate(loss_indices):
            left_bound = 0
            if k > 0:
                prev = loss_indices[k - 1]
                left_bound = prev + int(np.argmin(neg_dtg[prev:peak_idx + 1]))
            right_bound = last
            if k + 1 < len(loss_indices):
                nxt = loss_indices[k + 1]
                right_bound = peak_idx + int(np.argmin(neg_dtg[peak_idx:nxt + 1]))

            onset_temp, endset_temp, mass_loss_pct, residual_pct = _evaluate_step(
                self._temperature,
                self._smoothed,
                neg_dtg,
                peak_idx,
                left_bound,
                right_bound,
                plateau_window_celsius,
            )
            if mass_loss_pct < min_mass_loss:
                continue

            mass_loss_mg: Optional[float] = None
            if self._initial_mass_mg is not None:
                mass_loss_mg = mass_loss_pct / 100.0 * self._initial_mass_mg

            peak_temperature = float(self._temperature[peak_idx])
            steps.append(
                MassLossStep(
                    onset_temperature=onset_temp,
                    endset_temperature=endset_temp,
                    midpoint_temperature=peak_temperature,
                    mass_loss_percent=mass_loss_pct,
                    mass_loss_mg=mass_loss_mg,
                    residual_percent=residual_pct,
                    dtg_peak_temperature=peak_temperature,
                )
            )

        # Sort steps by onset temperature (ascending)
        steps.sort(key=lambda s: s.onset_temperature)
        self._steps = steps
        self._pipeline_steps.append(
            {
                "step": "detect_steps",
                "method": "dtg_peaks_plateau_tangents",
                "prominence": float(prominence),
                "prominence_source": prominence_source,
                "min_mass_loss": float(min_mass_loss),
                "plateau_window_celsius": (
                    float(plateau_window_celsius) if plateau_window_celsius else None
                ),
                "step_edge_dtg_fraction": STEP_EDGE_DTG_FRACTION,
                "step_count": len(steps),
            }
        )
        return self

    def process(
        self,
        smooth_method: str = "savgol",
        smooth_dtg: bool = True,
        prominence: Optional[float] = None,
        min_mass_loss: float = 0.5,
        residual_mass_targets=None,
        dtg_per_min: bool = False,
        **kwargs,
    ) -> TGAResult:
        """
        Run the complete TGA processing pipeline in a single call.

        Equivalent to calling :meth:`smooth`, :meth:`compute_dtg`, and
        :meth:`detect_steps` in sequence.

        Parameters
        ----------
        smooth_method : str, default 'savgol'
            Smoothing method forwarded to :meth:`smooth`.
        smooth_dtg : bool, default True
            Whether to additionally smooth the DTG curve.
        prominence : float, optional
            DTG peak prominence threshold forwarded to :meth:`detect_steps`.
        min_mass_loss : float, default 0.5
            Minimum mass-loss filter forwarded to :meth:`detect_steps`.
        residual_mass_targets : iterable of float, optional
            PR-17: when given, evaluate residual mass at these target
            temperatures via :meth:`measure_residual_mass`.
        dtg_per_min : bool, default False
            PR-17: when True, attempt the DTG %/min conversion via
            :meth:`compute_dtg_per_min` (withheld unless the heating rate
            is traceable).
        **kwargs
            Additional keyword arguments forwarded to :meth:`smooth` and
            :meth:`detect_steps`.

        Returns
        -------
        TGAResult
            Fully populated result dataclass.
        """
        self.smooth(method=smooth_method, **kwargs)
        self.compute_dtg(smooth_dtg=smooth_dtg, **kwargs)
        if residual_mass_targets:
            self.measure_residual_mass(residual_mass_targets)
        self.detect_steps(prominence=prominence, min_mass_loss=min_mass_loss, **kwargs)
        if dtg_per_min:
            self.compute_dtg_per_min()
        return self.get_result()

    def get_result(self) -> TGAResult:
        """
        Assemble and return the :class:`TGAResult` from the current pipeline state.

        Returns
        -------
        TGAResult

        Raises
        ------
        RuntimeError
            If the pipeline has not been run (at minimum :meth:`smooth` and
            :meth:`compute_dtg` must have been called).
        """
        if self._smoothed is None or self._dtg is None:
            raise RuntimeError(
                "Pipeline has not been executed.  Call process() or the individual "
                "stage methods (smooth -> compute_dtg -> detect_steps) first."
            )

        smoothed = self._smoothed
        total_mass_loss = float(smoothed[0] - smoothed[-1])
        residue = float(smoothed[-1])

        result_metadata = dict(self._metadata)
        if self._pipeline_steps:
            result_metadata["steps"] = list(self._pipeline_steps)

        self._result = TGAResult(
            steps=self._steps or [],
            dtg_peaks=self._dtg_peaks or [],
            dtg_signal=self._dtg,
            smoothed_signal=smoothed,
            total_mass_loss_percent=total_mass_loss,
            residue_percent=residue,
            metadata=result_metadata,
            residual_mass_points=list(self._residual_mass_points),
            dtg_per_min=(
                self._dtg_per_min.copy() if self._dtg_per_min is not None else None
            ),
            dtg_per_min_basis=self._dtg_per_min_basis,
            dtg_per_min_withheld_reason=self._dtg_per_min_withheld_reason,
        )
        return self._result
