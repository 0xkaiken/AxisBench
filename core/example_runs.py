"""Deterministic teaching signals. Neither measurements nor library references."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np


TECHNIQUES = ("DSC", "TGA", "DTA", "FTIR", "RAMAN", "XRD")


@dataclass(frozen=True)
class ExampleRun:
    filename: str
    x_label: str
    y_label: str
    x: np.ndarray
    y: np.ndarray
    csv: bytes


@lru_cache(maxsize=12)
def example_run(technique: str, variant: str = "A") -> ExampleRun:
    """A is the explorer trace. B changes one feature for a paired comparison."""
    if technique not in TECHNIQUES or variant not in ("A", "B"):
        raise ValueError("Unknown example run")
    b = variant == "B"
    x_label = "Temperature (\u00b0C)"

    def step(center, width):
        return 1 / (1 + np.exp((center - x) / width))

    def peak(center, width):
        return np.exp(-0.5 * ((x - center) / width) ** 2)

    def band(center, width):
        return 1 / (1 + ((x - center) / width) ** 2)

    if technique == "DSC":
        x = np.linspace(25, 400, 751)
        y_label = "Heat Flow (mW/mg)"
        y = -0.4 - 0.0022 * (x - 25) - 0.9 * step(82, 4) + 3.1 * peak(132, 9) - 6.4 * peak(246 + 8 * b, 5.5)
    elif technique == "TGA":
        x = np.linspace(25, 800, 1551)
        y_label = "Mass (%)"
        y = 100 - 3.2 * step(118, 7) - 44 * step(332 + 16 * b, 11) - 21 * step(482, 12)
    elif technique == "DTA":
        x = np.linspace(25, 700, 1351)
        y_label = "Delta T (\u00b5V)"
        y = 1.2 + 0.0012 * (x - 25) - 4.2 * peak(112, 9) - 2.6 * peak(288, 12) + 7.8 * peak(452, 14 + 6 * b)
    elif technique == "FTIR":
        x = np.linspace(4000, 400, 1801)
        x_label, y_label = "Wavenumber (cm-1)", "Transmittance (%T)"
        y = 96 - 0.0012 * (4000 - x)
        for center, width, depth in (
            (3330, 160, 38), (2925, 22, 42), (2855, 18, 26), (1728, 16, 70 - 20 * b),
            (1610, 14, 18), (1455, 14, 30), (1372, 12, 22), (1240, 20, 46), (1160, 16, 36),
            (1095, 22, 52), (1020, 14, 24), (842, 12, 18), (722, 10, 16),
        ):
            y -= depth * band(center, width)
    elif technique == "RAMAN":
        x = np.linspace(200, 2000, 1801)
        x_label, y_label = "Raman Shift (cm-1)", "Intensity (a.u.)"
        y = 120 + 0.09 * (x - 200) - 0.00003 * (x - 200) ** 2
        y += 480 * band(521, 6) + 70 * band(302, 10) + 90 * band(960, 24)
        y += (260 + 120 * b) * band(1352, 32) + 420 * band(1585, 20)
    else:
        x = np.linspace(10, 80, 3501)
        x_label, y_label = "2Theta (deg)", "Intensity (counts)"
        y = 38 + 31 * peak(10, 16)
        for center, intensity in (
            (20.86, 22), (26.64 + 0.18 * b, 100), (36.54, 8), (39.47, 8), (42.45, 6),
            (45.79, 4), (50.14, 14), (54.87, 4), (59.96, 9), (68.14, 7), (73.47, 2),
        ):
            y += 9 * intensity * (0.6 * band(center, 0.11) + 0.4 * peak(center, 0.14))

    # Round once so the browser probe, CSV and imported curve agree sample for sample.
    x, y = x.round(4), y.round(6)
    x.flags.writeable = y.flags.writeable = False
    filename = f"synthetic_{technique.lower()}_{variant.lower()}.csv"
    rows = "".join(f"{a:g},{s:.6f}\n" for a, s in zip(x, y))
    return ExampleRun(filename, x_label, y_label, x, y, f"{x_label},{y_label}\n{rows}".encode())
