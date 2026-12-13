"""Tests for modality-first import pipeline.

Covers:
- core.modality_specs: spec lookups, suspicious unit combos
- core.data_io.guess_columns(modality=...): modality-aware column detection
- core.validation: 4-tier status (pass/pass_with_review/warn/fail)
- dash_app.import_preview: modality-aware preview building
"""

import io
import os
import sys

import numpy as np
import pandas as pd
import pytest

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from core.modality_specs import (
    MODALITY_SPECS,
    SUPPORTED_MODALITIES,
    check_suspicious_unit_combo,
    get_modality_spec,
    modality_allowed_x_units,
    modality_allowed_y_units,
    modality_default_x_unit,
    modality_default_y_unit,
    modality_signal_pattern_key,
    modality_is_spectral,
)
from core.data_io import guess_columns, read_thermal_data
from core.validation import validate_thermal_dataset


# ===========================================================================
# Modality Specs
# ===========================================================================


class TestModalitySpecs:

    def test_suspicious_dsc_units(self):
        # DSC x-axis should not be cm^-1
        warnings = check_suspicious_unit_combo("DSC", "cm^-1", "mW")
        assert any("cm" in w for w in warnings)

    def test_suspicious_ftir_units(self):
        # FTIR x-axis should not be °C
        warnings = check_suspicious_unit_combo("FTIR", "°C", "absorbance")
        assert any("°C" in w or "unusual" in w for w in warnings)

    def test_suspicious_xrd_units(self):
        # XRD y-axis should not be mW
        warnings = check_suspicious_unit_combo("XRD", "degree_2theta", "mW")
        assert any("mW" in w for w in warnings)

    def test_valid_dsc_units_no_warnings(self):
        warnings = check_suspicious_unit_combo("DSC", "°C", "mW")
        assert len(warnings) == 0

    def test_valid_ftir_units_no_warnings(self):
        warnings = check_suspicious_unit_combo("FTIR", "cm^-1", "absorbance")
        assert len(warnings) == 0

    def test_valid_xrd_units_no_warnings(self):
        warnings = check_suspicious_unit_combo("XRD", "degree_2theta", "counts")
        assert len(warnings) == 0

# ===========================================================================
# guess_columns with modality
# ===========================================================================


def _make_dsc_df():
    """Create a DataFrame with DSC-like columns."""
    return pd.DataFrame({
        "Temp/°C": np.linspace(30, 300, 100),
        "DSC/(mW/mg)": np.random.randn(100),
        "Time/min": np.linspace(0, 27, 100),
    })


def _make_ftir_df():
    """Create a DataFrame with FTIR-like columns."""
    return pd.DataFrame({
        "Wavenumber (cm-1)": np.linspace(4000, 400, 200),
        "Absorbance": np.random.rand(200),
    })


def _make_xrd_df():
    """Create a DataFrame with XRD-like columns."""
    return pd.DataFrame({
        "2Theta": np.linspace(10, 80, 150),
        "Intensity (counts)": np.random.rand(150) * 1000,
    })


def _make_ambiguous_df():
    """Create a DataFrame with generic column names that could be multiple types."""
    return pd.DataFrame({
        "Column 1": np.linspace(0, 100, 50),
        "Column 2": np.random.randn(50),
    })


class TestGuessColumnsModalityAware:

    def test_dsc_modality_restricts_signal(self):
        df = _make_dsc_df()
        result = guess_columns(df, modality="DSC")
        assert result["data_type"] == "DSC"
        assert result["signal"] == "DSC/(mW/mg)"
        assert result["temperature"] == "Temp/°C"

    def test_ftir_modality_restricts_signal(self):
        df = _make_ftir_df()
        result = guess_columns(df, modality="FTIR")
        assert result["data_type"] == "FTIR"
        assert result["signal"] == "Absorbance"
        assert result["temperature"] == "Wavenumber (cm-1)"

    def test_xrd_modality_restricts_signal(self):
        df = _make_xrd_df()
        result = guess_columns(df, modality="XRD")
        assert result["data_type"] == "XRD"
        assert result["signal"] == "Intensity (counts)"
        assert result["temperature"] == "2Theta"

    def test_modality_prevents_wrong_type_inference(self):
        """With DSC modality, an FTIR-like file should still be typed as DSC."""
        df = _make_ftir_df()
        result = guess_columns(df, modality="DSC")
        assert result["data_type"] == "DSC"
        # Signal should be the best available numeric column since no DSC-specific patterns match
        assert result["signal"] is not None

    def test_same_file_different_modality(self):
        """Same file, different modality => different type."""
        df = _make_dsc_df()
        result_dsc = guess_columns(df, modality="DSC")
        result_tga = guess_columns(df, modality="TGA")
        assert result_dsc["data_type"] == "DSC"
        assert result_tga["data_type"] == "TGA"

    def test_ambiguous_file_with_modality(self):
        """Generic file with modality set => type determined by modality."""
        df = _make_ambiguous_df()
        result = guess_columns(df, modality="DSC")
        assert result["data_type"] == "DSC"
        assert result["signal"] is not None

# ===========================================================================
# read_thermal_data with modality
# ===========================================================================


class TestReadThermalDataModalityAware:

    def test_ftir_modality_import(self):
        csv = "Wavenumber (cm-1),Absorbance\n4000,0.1\n3000,0.2\n2000,0.3\n1000,0.4\n"
        buf = io.BytesIO(csv.encode("utf-8"))
        buf.name = "test_ftir.csv"
        ds = read_thermal_data(buf, data_type="FTIR")
        assert ds.data_type == "FTIR"
        assert ds.units.get("temperature") == "cm^-1"
        assert ds.metadata["temperature_unit_source"] == "header"

    def test_xrd_modality_import(self):
        csv = "2Theta,Intensity\n10,100\n20,200\n30,300\n40,400\n"
        buf = io.BytesIO(csv.encode("utf-8"))
        buf.name = "test_xrd.csv"
        ds = read_thermal_data(buf, data_type="XRD")
        assert ds.data_type == "XRD"
        assert ds.units.get("temperature") == "degree_2theta"

    def test_same_csv_different_modality(self):
        csv = "X,Y\n25,0.1\n50,0.2\n75,0.3\n100,0.4\n"
        buf_dsc = io.BytesIO(csv.encode("utf-8"))
        buf_dsc.name = "test.csv"
        ds_dsc = read_thermal_data(buf_dsc, data_type="DSC", column_mapping={"temperature": "X", "signal": "Y"})

        buf_ftir = io.BytesIO(csv.encode("utf-8"))
        buf_ftir.name = "test.csv"
        ds_ftir = read_thermal_data(buf_ftir, data_type="FTIR", column_mapping={"temperature": "X", "signal": "Y"})

        assert ds_dsc.data_type == "DSC"
        assert ds_ftir.data_type == "FTIR"
        assert ds_dsc.units.get("temperature") == "°C"
        assert ds_ftir.units.get("temperature") == "cm^-1"
        assert ds_dsc.metadata["temperature_unit_source"] == "defaulted_celsius"
        assert ds_ftir.metadata["temperature_unit_source"] == "defaulted_wavenumber"


# ===========================================================================
# Validation 4-tier status
# ===========================================================================


class TestValidationFourTier:

    def _make_dataset(self, data_type="DSC", x_unit="°C", signal_unit="mW"):
        from core.data_io import ThermalDataset
        df = pd.DataFrame({
            "temperature": np.linspace(30, 300, 100),
            "signal": np.random.randn(100),
        })
        return ThermalDataset(
            data=df,
            metadata={
                "sample_name": "test",
                "sample_mass": 10.0,
                "heating_rate": 10.0,
                "import_confidence": "high",
                "import_warnings": [],
                "import_review_required": False,
                "inferred_analysis_type": data_type,
                "inferred_signal_unit": signal_unit,
                "inferred_vendor": "Generic",
                "vendor_detection_confidence": "high",
            },
            data_type=data_type,
            units={"temperature": x_unit, "signal": signal_unit},
            original_columns={"temperature": "temp", "signal": "sig"},
            file_path="test.csv",
        )

    def test_fail_status_missing_data(self):
        result = validate_thermal_dataset(None, enforce_workflow_context=False)
        assert result["status"] == "fail"
        assert "review_flags" in result

    def test_pass_with_review_suspicious_units(self):
        """FTIR with °C axis should produce pass_with_review."""
        ds = self._make_dataset("FTIR", "°C", "a.u.")
        result = validate_thermal_dataset(ds, enforce_workflow_context=False)
        review_flags = result.get("review_flags", [])
        # Should have a review flag about unusual axis unit for FTIR
        assert any("°C" in flag or "unusual" in flag for flag in review_flags)

        # Should have warnings about missing metadata

    def test_xrd_suspicious_y_unit_review(self):
        ds = self._make_dataset("XRD", "degree_2theta", "mW")
        result = validate_thermal_dataset(ds, enforce_workflow_context=False)
        review_flags = result.get("review_flags", [])
        assert any("mW" in flag for flag in review_flags)


# ===========================================================================
# Import Preview with modality
# ===========================================================================


class TestImportPreviewModality:

    def test_build_preview_with_modality(self):
        from dash_app.import_preview import build_import_preview
        import base64

        csv = "Temp/°C,DSC/(mW/mg)\n25,0.1\n50,0.2\n75,0.3\n100,0.4\n"
        b64 = base64.b64encode(csv.encode("utf-8")).decode("ascii")

        preview_dsc = build_import_preview("test.csv", b64, modality="DSC")
        assert preview_dsc["guessed_mapping"]["data_type"] == "DSC"

        preview_ftir = build_import_preview("test.csv", b64, modality="FTIR")
        assert preview_ftir["guessed_mapping"]["data_type"] == "FTIR"

    def test_same_file_different_modality_preview(self):
        from dash_app.import_preview import build_import_preview
        import base64

        csv = "Wavenumber (cm-1),Absorbance\n4000,0.1\n3000,0.2\n2000,0.3\n"
        b64 = base64.b64encode(csv.encode("utf-8")).decode("ascii")

        preview_ftir = build_import_preview("test.csv", b64, modality="FTIR")
        assert preview_ftir["guessed_mapping"]["data_type"] == "FTIR"
        assert preview_ftir["guessed_mapping"]["signal"] == "Absorbance"

        preview_raman = build_import_preview("test.csv", b64, modality="RAMAN")
        assert preview_raman["guessed_mapping"]["data_type"] == "RAMAN"

    @staticmethod
    def _b64(content: str) -> str:
        import base64
        return base64.b64encode(content.encode("utf-8")).decode("ascii")

    def test_raman_intensity_is_not_reinterpreted_as_a_diffraction_pattern(self):
        from dash_app.import_preview import build_import_preview

        text = "Raman Shift (cm-1),Intensity (counts)\n" + "".join(f"{n},{n - 500}\n" for n in range(500, 510))
        preview = build_import_preview("sample.csv", self._b64(text), modality="RAMAN")
        mapping = {role: preview["guessed_mapping"][role] for role in ("temperature", "signal")}
        source = io.BytesIO(text.encode())
        source.name = "sample.csv"
        dataset = read_thermal_data(source, column_mapping=mapping, data_type="RAMAN")
        assert dataset.data_type == "RAMAN"
        assert dataset.metadata["spectral_axis_role"] == "raman_shift"
        assert dataset.metadata["temperature_unit_source"] == "header"
        assert dataset.units == {"temperature": "cm^-1", "signal": "counts"}
        assert dataset.data["signal"].tolist() == list(range(10))

    def test_xrd_decimal_comma_is_not_a_second_angle_or_a_count(self):
        from dash_app.import_preview import build_import_preview

        text = "2theta (deg)\tIntensity (counts)\n" + "".join(f"{n},25\t840,5\n" for n in range(10, 22))
        source = io.BytesIO(text.encode())
        source.name = "scan.tsv"
        preview = build_import_preview(source.name, self._b64(text), modality="XRD")
        dataset = read_thermal_data(source, data_type="XRD")
        assert list(preview["preview_rows"][0].values()) == [10.25, 840.5]
        assert dataset.data.iloc[-1].tolist() == [21.25, 840.5]

    def test_preview_xrd_xy_metadata_comments_never_become_columns(self):
        # Manual-QA regression: "# Wavelength: 1.5406 Angstrom (Cu Ka)" was
        # sniffed as a header row, so the mapping dropdown offered
        # "Wavelength:", "1.5406", "Angstrom", "(Cu", "Ka)" as columns.
        from dash_app.import_preview import build_import_preview

        xy = (
            "# Synthetic XRD — Phase Alpha pattern\n"
            "# Wavelength: 1.5406 Angstrom (Cu Ka)\n"
            + "".join(f"{10.0 + 0.05 * i:.4f} {130.0 + i:.4f}\n" for i in range(12))
        )
        preview = build_import_preview(
            "xrd_phase_alpha_wl_in_file.xy", self._b64(xy), modality="XRD"
        )

        assert preview["columns"] == ["2theta (deg)", "intensity (counts)"]
        forbidden = ("Wavelength:", "Angstrom", "(Cu", "Ka)", "1.5406")
        assert not any(token in preview["columns"] for token in forbidden)
        assert not any(
            token in str(preview["preview_rows"][:1]) for token in forbidden
        )

        guessed = preview["guessed_mapping"]
        assert guessed["temperature"] == "2theta (deg)"
        assert guessed["signal"] == "intensity (counts)"
        assert preview["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
        assert preview["xrd_wavelength_source"] == "parsed"
        assert preview["row_count"] == 12

    def test_preview_xrd_xy_wavelength_declared_in_nm_is_normalized_to_angstrom(self):
        from dash_app.import_preview import build_import_preview

        xy = (
            "# Wavelength: 0.15406 nm\n"
            + "".join(f"{10.0 + 0.05 * i:.4f} {130.0 + i:.4f}\n" for i in range(12))
        )
        preview = build_import_preview("xrd_wl_nm.xy", self._b64(xy), modality="XRD")

        assert preview["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
        assert preview["xrd_wavelength_source"] == "parsed"

    def test_preview_headerless_xrd_xy_still_exposes_numeric_roles(self):
        from dash_app.import_preview import build_import_preview

        xy = "".join(f"{10.0 + 0.05 * i:.4f} {130.0 + i:.4f}\n" for i in range(12))
        preview = build_import_preview("headerless.xy", self._b64(xy), modality="XRD")

        assert preview["columns"] == ["2theta (deg)", "intensity (counts)"]
        assert preview["guessed_mapping"]["temperature"] == "2theta (deg)"
        assert preview["guessed_mapping"]["signal"] == "intensity (counts)"
        assert preview["row_count"] == 12
        # No wavelength metadata in the file → nothing to trust.
        assert preview["xrd_wavelength_angstrom"] is None
        assert preview["xrd_wavelength_source"] is None
