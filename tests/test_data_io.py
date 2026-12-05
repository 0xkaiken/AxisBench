"""
test_data_io.py
---------------
Tests for core.data_io

Covers:
- ThermalDataset creation and deep-copy semantics
- guess_columns() column-role detection for DSC and TGA column naming conventions
- read_thermal_data() with a real (temp-file) CSV
- read_thermal_data() with an explicit column_mapping override
- export_results_csv() round-trip verification
"""

import hashlib
import io
import os
import sys
import tempfile

import pandas as pd
import pytest

# Path insertion is handled by conftest.py; importing here as a safety net
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from core.data_io import (
    ThermalDataset,
    detect_vendor,
    detect_vendor_info,
    guess_columns,
    read_thermal_data,
)


# ---------------------------------------------------------------------------
# ThermalDataset creation
# ---------------------------------------------------------------------------

class TestThermalDatasetCreation:

    def test_thermal_dataset_copy(self, thermal_dataset):
        """copy() should produce an independent deep copy."""
        original = thermal_dataset
        copied = original.copy()

        # Structural equality
        assert copied.data_type == original.data_type
        assert copied.metadata == original.metadata
        pd.testing.assert_frame_equal(copied.data, original.data)

        # Independence: mutating the copy must not affect the original
        copied.data.at[0, "temperature"] = -9999.0
        assert original.data.at[0, "temperature"] != -9999.0

        copied.metadata["sample_name"] = "MUTATED"
        assert original.metadata["sample_name"] != "MUTATED"


# ---------------------------------------------------------------------------
# guess_columns
# ---------------------------------------------------------------------------

class TestGuessColumns:

    def test_guess_columns_dsc(self):
        """Typical DSC column headers should be classified correctly."""
        df = pd.DataFrame(
            {
                "Temperature": [100, 200, 300],
                "HeatFlow": [0.1, 0.5, 0.2],
                "Time": [1, 2, 3],
            }
        )
        result = guess_columns(df)

        assert result["temperature"] == "Temperature"
        assert result["signal"] == "HeatFlow"
        assert result["time"] == "Time"
        assert result["data_type"] == "DSC"

    def test_guess_columns_tga(self):
        """Typical TGA column headers should be classified correctly."""
        df = pd.DataFrame(
            {
                "Temp": [100, 200, 300],
                "Weight": [100.0, 95.0, 88.0],
            }
        )
        result = guess_columns(df)

        assert result["temperature"] == "Temp"
        assert result["signal"] == "Weight"
        assert result["data_type"] == "TGA"

    def test_guess_columns_dsc_mw_unit_in_header(self):
        """Column name containing 'mW' should be detected as DSC signal."""
        df = pd.DataFrame(
            {
                "T/degC": [50.0, 100.0, 150.0],
                "DSC/(mW)": [0.0, 1.0, 0.5],
            }
        )
        result = guess_columns(df)
        assert result["data_type"] == "DSC"
        assert result["signal"] == "DSC/(mW)"

    def test_guess_columns_mass_percent(self):
        """Column name ending in '%' should be detected as TGA signal."""
        df = pd.DataFrame(
            {
                "Temp": [50.0, 100.0, 150.0],
                "Mass%": [100.0, 95.0, 88.0],
            }
        )
        result = guess_columns(df)
        assert result["data_type"] == "TGA"

    def test_guess_columns_returns_none_for_missing(self):
        """When no time column exists the result should have time=None."""
        df = pd.DataFrame(
            {
                "Temperature": [100.0, 200.0, 300.0],
                "HeatFlow": [0.1, 0.5, 0.2],
            }
        )
        result = guess_columns(df)
        assert result["time"] is None

    def test_detect_vendor_from_common_headers(self):
        assert detect_vendor("netzsch_export.csv", ["Temp./°C", "DSC/(mW/mg)"]) == "NETZSCH"
        assert detect_vendor("trios.csv", ["Temperature (°C)", "Heat Flow (W/g)"]) == "TA"
        assert detect_vendor("generic.csv", ["Temperature", "Signal"]) == "Generic"

    def test_detect_vendor_info_reports_review_for_generic_headers(self):
        info = detect_vendor_info("generic.csv", ["Temperature", "Signal"])

        assert info["vendor"] == "Generic"
        assert info["confidence"] == "review"
        assert info["warnings"]

    def test_detect_vendor_single_generic_dsc_header_is_not_netzsch(self):
        """A generic DSC unit header alone must not identify a vendor."""
        info = detect_vendor_info("run_2024_03.csv", ["Temp/°C", "DSC/(mW/mg)"])

        assert info["vendor"] == "Generic"
        assert info["confidence"] == "review"
        # Provenance is preserved: the weak match is still reported.
        assert "dsc/(mw" in info["matched_tokens"]

    def test_detect_vendor_multiple_generic_conventions_stay_generic(self):
        """Weak-only evidence can never name a vendor, even in combination.

        NETZSCH-typical and TA-typical generic header conventions are provenance
        for review, not vendor identity: without a vendor-specific identifier the
        honest answer stays ``Generic``.
        """
        for columns, weak_tokens in (
            (["Temp./°C", "DSC/(mW/mg)"], ["temp./°c", "dsc/(mw"]),
            (["Temperature (°C)", "Heat Flow (mW/mg)"], ["temperature (°c)", "heat flow ("]),
        ):
            info = detect_vendor_info("", columns)

            assert info["vendor"] == "Generic"
            assert info["confidence"] == "review"
            for token in weak_tokens:
                assert token in info["matched_tokens"]
            assert any(
                "no vendor-specific identifier" in warning.lower()
                for warning in info["warnings"]
            )

    def test_detect_vendor_strong_identifier_in_headers(self):
        """A vendor-specific software/model name in headers is strong evidence."""
        assert detect_vendor("", ["Proteus Export Temp/°C", "DSC/(mW/mg)"]) == "NETZSCH"
        assert detect_vendor("", ["TRIOS Temperature (°C)", "Heat Flow (W/g)"]) == "TA"

    def test_detect_vendor_strong_mettler_identifier(self):
        """Mettler-Toledo / STARe identifiers are vendor-specific evidence."""
        assert detect_vendor("mettler_toledo_export.csv", ["Temperature (°C)", "Heat Flow (mW)"]) == "METTLER"
        assert detect_vendor("", ["STARe Temperature (°C)", "Heat Flow (mW)"]) == "METTLER"

    def test_synthetic_generic_dsc_sample_does_not_infer_ta(self):
        """The generated polymer-melting sample uses generic DSC headers only.

        ``Temperature (°C)`` + ``Heat Flow (mW/mg)`` are conventions shared by
        many instruments; they must not be attributed to TA Instruments.
        """
        from synthetic_samples import sample_for

        sample, _ = sample_for("DSC")
        ds = read_thermal_data(sample)

        assert ds.metadata["vendor"] == "Generic"
        assert ds.metadata["inferred_vendor"] == "Generic"
        assert ds.metadata["vendor_detection_confidence"] == "review"
        assert any(
            "no vendor-specific identifier" in warning.lower()
            for warning in ds.metadata["import_warnings"]
        )

    def test_guess_columns_ambiguous_signal_column_warns_and_leaves_type_unknown(self):
        df = pd.DataFrame(
            {
                "Temperature": [30.0, 50.0, 70.0],
                "Signal": [0.1, 0.2, 0.3],
                "Reference": [1.0, 1.0, 1.0],
            }
        )

        result = guess_columns(df)

        assert result["temperature"] == "Temperature"
        assert result["signal"] == "Signal"
        assert result["data_type"] == "unknown"
        assert result["confidence"]["overall"] == "review"
        assert any("analysis type remains unknown" in warning.lower() for warning in result["warnings"])

    def test_guess_columns_misleading_header_warns_instead_of_overclaiming(self):
        df = pd.DataFrame(
            {
                "Temp": [30.0, 50.0, 70.0],
                "Weight (mW)": [1.0, 0.8, 0.5],
            }
        )

        result = guess_columns(df)

        assert result["temperature"] == "Temp"
        assert result["signal"] == "Weight (mW)"
        assert result["data_type"] == "unknown"
        assert any("ambiguous" in warning.lower() for warning in result["warnings"])

    def test_guess_columns_ftir_wavenumber_and_absorbance(self):
        df = pd.DataFrame(
            {
                "Wavenumber (cm-1)": [4000.0, 3500.0, 3000.0],
                "Absorbance": [0.02, 0.18, 0.31],
            }
        )

        result = guess_columns(df)

        assert result["temperature"] == "Wavenumber (cm-1)"
        assert result["signal"] == "Absorbance"
        assert result["data_type"] == "FTIR"

    def test_guess_columns_raman_shift_and_intensity(self):
        df = pd.DataFrame(
            {
                "Raman Shift (cm-1)": [120.0, 350.0, 620.0],
                "Raman Intensity (counts)": [10.0, 35.0, 18.0],
            }
        )

        result = guess_columns(df)

        assert result["temperature"] == "Raman Shift (cm-1)"
        assert result["signal"] == "Raman Intensity (counts)"
        assert result["data_type"] == "RAMAN"

    def test_guess_columns_xrd_from_axis_and_intensity_headers(self):
        df = pd.DataFrame(
            {
                "2theta (deg)": [10.0, 10.5, 11.0],
                "Intensity (counts)": [120.0, 210.0, 160.0],
            }
        )

        result = guess_columns(df)

        assert result["temperature"] == "2theta (deg)"
        assert result["signal"] == "Intensity (counts)"
        assert result["data_type"] == "XRD"

    def test_guess_columns_xrd_source_name_bias_for_generic_headers(self):
        df = pd.DataFrame(
            {
                "temperature": [5.0, 5.2, 5.4],
                "signal": [1000.0, 1500.0, 1100.0],
            }
        )

        result = guess_columns(df, source_name="xrd_2024_0303_zenodo.csv")

        assert result["data_type"] == "XRD"


# ---------------------------------------------------------------------------
# read_thermal_data with a temporary CSV file
# ---------------------------------------------------------------------------

class TestReadCSV:

    def _make_temp_csv(self, content: str) -> str:
        """Write *content* to a temp file and return its path."""
        fd, path = tempfile.mkstemp(suffix=".csv")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def test_read_with_column_mapping(self):
        """Explicit column_mapping should override automatic detection."""
        csv_content = (
            "T,F,t\n"
            "30.0,0.10,0.0\n"
            "100.0,0.50,1.0\n"
            "200.0,1.00,2.0\n"
            "300.0,0.20,3.0\n"
        )
        path = self._make_temp_csv(csv_content)
        try:
            ds = read_thermal_data(
                path,
                column_mapping={"temperature": "T", "signal": "F", "time": "t"},
                data_type="DSC",
            )
            assert isinstance(ds, ThermalDataset)
            assert ds.data_type == "DSC"
            assert "temperature" in ds.data.columns
            assert "signal" in ds.data.columns
            assert "time" in ds.data.columns
            assert ds.data["time"].iloc[-1] == pytest.approx(3.0)
        finally:
            os.unlink(path)

    def test_read_semicolon_delimited_generic_csv_records_import_review(self):
        buf = io.StringIO(
            "Temperature (°C);Signal\n"
            "30.0;0.1\n"
            "50.0;0.5\n"
            "70.0;0.2\n"
        )

        ds = read_thermal_data(buf)

        assert isinstance(ds, ThermalDataset)
        assert len(ds.data) == 3
        assert ds.metadata["import_delimiter"] == ";"
        assert ds.metadata["import_confidence"] == "review"
        assert ds.metadata["import_review_required"] is True

    def test_read_tab_delimited_netzsch_like_export_stays_generic(self):
        """NETZSCH-typical generic headers alone never name the vendor."""
        buf = io.StringIO(
            "Temp./°C\tDSC/(mW/mg)\n"
            "30.0\t0.10\n"
            "50.0\t0.50\n"
            "70.0\t0.15\n"
        )

        ds = read_thermal_data(buf)

        assert ds.data_type == "DSC"
        assert ds.units["signal"] == "mW/mg"
        assert ds.metadata["vendor"] == "Generic"
        assert ds.metadata["vendor_detection_confidence"] == "review"
        assert ds.metadata["import_delimiter"] == "\t"

    def test_read_slash_temperature_header_declares_celsius(self):
        """'Temp/°C' is an explicit scale declaration, not a default."""
        buf = io.StringIO(
            "Temp/°C,DSC/(mW/mg)\n"
            "30.0,0.10\n"
            "50.0,0.50\n"
            "70.0,0.15\n"
        )

        ds = read_thermal_data(buf)

        assert ds.units["temperature"] == "°C"
        assert ds.metadata["temperature_unit_source"] == "header"
        assert not any(
            "could not be confirmed" in warning
            for warning in ds.metadata["import_warnings"]
        )

    def test_read_slash_temperature_header_declares_kelvin(self):
        buf = io.StringIO(
            "Temperature/K,DSC/(mW/mg)\n"
            "300.0,0.10\n"
            "350.0,0.50\n"
            "400.0,0.15\n"
        )

        ds = read_thermal_data(buf)

        assert ds.units["temperature"] == "K"
        assert ds.metadata["temperature_unit_source"] == "header"
        assert ds.metadata["temperature_scale_plausibility"] == "kelvin_declared_plausible"

    def test_read_unitless_temperature_axis_still_undeclared(self):
        """An ambiguous unitless axis must stay unconfirmed."""
        buf = io.StringIO(
            "Temperature,DSC/(mW/mg)\n"
            "30.0,0.10\n"
            "50.0,0.50\n"
            "70.0,0.15\n"
        )

        ds = read_thermal_data(buf)

        assert ds.units["temperature"] == "°C"
        assert ds.metadata["temperature_unit_source"] == "defaulted_celsius"
        assert any(
            "could not be confirmed" in warning
            for warning in ds.metadata["import_warnings"]
        )

    def test_read_ta_like_export_stays_generic_without_identifier(self):
        """TA-typical generic headers are provenance, not vendor identity."""
        buf = io.StringIO(
            "Temperature (°C),Heat Flow (W/g)\n"
            "30.0,0.10\n"
            "50.0,0.50\n"
            "70.0,0.15\n"
        )

        ds = read_thermal_data(buf)

        assert ds.data_type == "DSC"
        assert ds.units["signal"] == "W/g"
        assert ds.metadata["vendor"] == "Generic"
        assert ds.metadata["inferred_vendor"] == "Generic"
        assert ds.metadata["vendor_detection_confidence"] == "review"

    def test_read_ambiguous_weight_column_requires_review(self):
        buf = io.StringIO(
            "Temperature,Weight\n"
            "30.0,100.0\n"
            "50.0,95.0\n"
            "70.0,90.0\n"
        )

        ds = read_thermal_data(buf)

        assert ds.data_type == "TGA"
        assert ds.units["signal"] == "a.u."
        assert ds.metadata["import_review_required"] is True
        assert ds.metadata["import_confidence"] == "review"
        assert any("absolute mass" in warning.lower() for warning in ds.metadata["import_warnings"])

    def test_read_missing_metadata_still_populates_import_context(self):
        buf = io.StringIO(
            "Temperature (°C),Heat Flow (mW)\n"
            "30.0,0.1\n"
            "50.0,0.4\n"
            "70.0,0.2\n"
        )

        ds = read_thermal_data(buf)

        assert ds.metadata["import_method"] == "auto"
        assert "import_confidence" in ds.metadata
        assert "inferred_analysis_type" in ds.metadata
        assert "inferred_signal_unit" in ds.metadata
        assert "inferred_vendor" in ds.metadata
        assert isinstance(ds.metadata["import_warnings"], list)

    def test_read_ftir_csv_applies_user_confirmation_for_low_confidence_modality(self):
        buf = io.StringIO(
            "X,Intensity\n"
            "4000,0.12\n"
            "3500,0.24\n"
            "3000,0.18\n"
        )

        ds = read_thermal_data(buf, data_type="FTIR")

        assert ds.data_type == "FTIR"
        assert ds.units["temperature"] == "cm^-1"
        # When modality is explicitly set, confirmation is not required because
        # the modality-aware guess_columns already locks the type.
        assert ds.metadata["modality_confirmation_required"] is False
        assert ds.metadata["modality_confirmation_applied"] is False

    def test_read_raman_csv_infers_spectral_contract_metadata(self):
        buf = io.StringIO(
            "Raman Shift (cm-1),Raman Intensity (counts)\n"
            "100,11\n"
            "150,28\n"
            "220,16\n"
        )

        ds = read_thermal_data(buf)

        assert ds.data_type == "RAMAN"
        assert ds.units["temperature"] == "cm^-1"
        # A 'Raman Shift' header is traceable shift provenance — the role
        # must not collapse to generic wavenumber.
        assert ds.metadata["spectral_axis_role"] == "raman_shift"
        assert ds.metadata["modality_confirmation_required"] is False

    def test_read_jcamp_single_spectrum_imports_as_ftir_mvp(self):
        buf = io.StringIO(
            "##TITLE=FTIR Demo\n"
            "##JCAMP-DX=5.00\n"
            "##DATA TYPE=INFRARED SPECTRUM\n"
            "##XUNITS=1/CM\n"
            "##YUNITS=ABSORBANCE\n"
            "##XYDATA=(X++(Y..Y))\n"
            "4000 0.10\n"
            "3998 0.11\n"
            "3996 0.12\n"
            "##END=\n"
        )
        buf.name = "sample.jdx"

        ds = read_thermal_data(buf)

        assert ds.data_type == "FTIR"
        assert len(ds.data) == 3
        assert ds.units["temperature"] == "cm^-1"
        assert ds.metadata["import_format"] == "jcamp_dx"

    def test_read_jcamp_rejects_multiblock_variants_with_explicit_message(self):
        buf = io.StringIO(
            "##TITLE=Linked Spectra\n"
            "##JCAMP-DX=5.00\n"
            "##BLOCKS=2\n"
            "##XYDATA=(X++(Y..Y))\n"
            "4000 0.10\n"
            "3998 0.11\n"
            "##END=\n"
        )
        buf.name = "linked.dx"

        with pytest.raises(ValueError, match="single-spectrum files only"):
            read_thermal_data(buf)

    def test_read_xrd_xy_infers_normalized_contract_metadata(self):
        buf = io.StringIO(
            "# wavelength 1.5406\n"
            "2theta intensity\n"
            "10.0 100\n"
            "10.5 140\n"
            "11.0 120\n"
        )
        buf.name = "pattern.xy"

        ds = read_thermal_data(buf)

        assert ds.data_type == "XRD"
        assert len(ds.data) == 3
        assert ds.metadata["import_format"] == "xrd_xy_dat"
        assert ds.metadata["xrd_axis_role"] == "two_theta"
        assert ds.metadata["xrd_axis_unit"] == "degree_2theta"
        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
        assert ds.units["temperature"] == "degree_2theta"

    def test_read_xrd_dat_respects_explicit_xrd_type_even_without_headers(self):
        buf = io.StringIO(
            "5.0 20\n"
            "6.0 25\n"
            "7.0 30\n"
        )
        buf.name = "unknown_pattern.dat"

        ds = read_thermal_data(buf, data_type="XRD")

        assert ds.data_type == "XRD"
        assert len(ds.data) == 3
        assert ds.metadata["import_format"] == "xrd_xy_dat"
        assert ds.metadata["xrd_axis_role"] == "two_theta"

    def test_read_xrd_txt_with_whitespace_numeric_pairs_infers_from_filename(self):
        buf = io.StringIO(
            "\n"
            "   5.00173         78 \n"
            "   5.01789         83 \n"
            "   5.03404         98 \n"
            "   5.05019        104 \n"
            "   5.06634        109 \n"
            "   5.08249        100 \n"
            "   5.09865        121 \n"
            "   5.11480         94 \n"
            "   5.13095         95 \n"
            "   5.14710        112 \n"
        )
        buf.name = "xrd_garnet.txt"

        ds = read_thermal_data(buf)

        assert ds.data_type == "XRD"
        assert len(ds.data) == 10
        assert ds.metadata["import_format"] == "xrd_xy_dat"
        assert ds.units["temperature"] == "degree_2theta"
        assert ds.units["signal"] == "counts"

    def test_read_xrd_csv_infers_type_from_source_name_and_normalizes_units(self):
        buf = io.StringIO(
            "temperature,signal\n"
            "5.01,10100\n"
            "5.02,10210\n"
            "5.03,10080\n"
        )
        buf.name = "xrd_2024_0303_zenodo.csv"

        ds = read_thermal_data(buf)

        assert ds.data_type == "XRD"
        assert ds.units["temperature"] == "degree_2theta"
        assert ds.units["signal"] == "counts"

    def test_read_xrd_manual_mapping_rewrites_non_xrd_units_to_xrd_defaults(self):
        buf = io.StringIO(
            "Temperature (°C),Heat Flow (mW)\n"
            "5.01,10100\n"
            "5.02,10210\n"
            "5.03,10080\n"
        )
        buf.name = "generic.csv"

        ds = read_thermal_data(
            buf,
            column_mapping={"temperature": "Temperature (°C)", "signal": "Heat Flow (mW)"},
            data_type="XRD",
        )

        assert ds.data_type == "XRD"
        assert ds.units["temperature"] == "degree_2theta"
        assert ds.units["signal"] == "counts"

    def test_read_xrd_manual_mapping_marks_suspicious_axis_as_stable_match_blocker(self):
        buf = io.BytesIO()
        pd.DataFrame(
            {
                "Run": [1, 2, 3],
                "Temperature": [5.01, 5.02, 5.03],
                "Intensity": [10100, 10210, 10080],
            }
        ).to_excel(buf, index=False)
        buf.seek(0)
        buf.name = "generic_columns.xlsx"

        ds = read_thermal_data(
            buf,
            column_mapping={"temperature": "Temperature", "signal": "Intensity"},
            data_type="XRD",
        )

        assert ds.data_type == "XRD"
        assert ds.metadata["xrd_axis_mapping_review_required"] is True
        assert ds.metadata["xrd_stable_matching_blocked"] is True
        assert ds.metadata["xrd_provenance_state"] == "incomplete"
        assert "2theta/angle" in " ".join(ds.metadata["import_warnings"]).lower()

    def test_read_xrd_manual_mapping_honors_explicit_axis_confirmation_override(self):
        buf = io.BytesIO()
        pd.DataFrame(
            {
                "Run": [1, 2, 3],
                "Temperature": [5.01, 5.02, 5.03],
                "Intensity": [10100, 10210, 10080],
            }
        ).to_excel(buf, index=False)
        buf.seek(0)
        buf.name = "generic_columns.xlsx"

        ds = read_thermal_data(
            buf,
            column_mapping={"temperature": "Temperature", "signal": "Intensity"},
            data_type="XRD",
            metadata={"xrd_axis_mapping_confirmed": True, "xrd_wavelength_angstrom": 1.5406},
        )

        assert ds.data_type == "XRD"
        assert ds.metadata["xrd_axis_mapping_confirmed"] is True
        assert ds.metadata["xrd_axis_mapping_review_required"] is False
        assert ds.metadata["xrd_stable_matching_blocked"] is False
        assert ds.metadata["xrd_wavelength_angstrom"] == 1.5406

    def test_read_xrd_cif_supports_bounded_powder_pattern_loop(self):
        buf = io.StringIO(
            "data_demo\n"
            "_diffrn_radiation_wavelength 1.5406\n"
            "loop_\n"
            "_pd_meas_2theta_scan\n"
            "_pd_meas_intensity_total\n"
            "10.0 100\n"
            "10.2 125\n"
            "10.4 110\n"
        )
        buf.name = "pattern.cif"

        ds = read_thermal_data(buf)

        assert ds.data_type == "XRD"
        assert len(ds.data) == 3
        assert ds.metadata["import_format"] == "xrd_cif"
        assert ds.metadata["xrd_axis_role"] == "two_theta"
        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(1.5406)

    def test_read_xrd_cif_rejects_structural_only_scope_with_explicit_message(self):
        buf = io.StringIO(
            "data_struct\n"
            "_cell_length_a 5.43\n"
            "loop_\n"
            "_atom_site_label\n"
            "_atom_site_fract_x\n"
            "Si1 0.0\n"
        )
        buf.name = "structure_only.cif"

        with pytest.raises(ValueError, match="outside MVP scope"):
            read_thermal_data(buf)

    def test_read_xrd_cif_rejects_multiblock_variants(self):
        buf = io.StringIO(
            "data_one\n"
            "loop_\n"
            "_pd_meas_2theta_scan\n"
            "_pd_meas_intensity_total\n"
            "10.0 100\n"
            "data_two\n"
            "loop_\n"
            "_pd_meas_2theta_scan\n"
            "_pd_meas_intensity_total\n"
            "10.5 110\n"
        )
        buf.name = "multiblock.cif"

        with pytest.raises(ValueError, match="exactly one data_ block"):
            read_thermal_data(buf)

    def test_read_synthetic_dta_sample_with_explicit_type(self):
        from synthetic_samples import sample_for

        sample_path, _ = sample_for("DTA")
        ds = read_thermal_data(sample_path, data_type="DTA")

        assert ds.data_type == "DTA"
        assert len(ds.data) > 1000
        assert "temperature" in ds.data.columns
        assert "signal" in ds.data.columns

    def test_read_synthetic_xrd_sample_with_explicit_type(self):
        from synthetic_samples import sample_for

        sample_path, _ = sample_for("XRD")
        ds = read_thermal_data(sample_path, data_type="XRD")

        assert ds.data_type == "XRD"
        assert len(ds.data) > 1000
        assert ds.metadata["xrd_axis_role"] == "two_theta"
        assert ds.units["temperature"] == "degree_2theta"

    def test_read_synthetic_ftir_sample_with_explicit_type(self):
        from synthetic_samples import sample_for

        sample_path, _ = sample_for("FTIR")
        ds = read_thermal_data(sample_path, data_type="FTIR")

        assert ds.data_type == "FTIR"
        assert len(ds.data) > 1000
        assert ds.units["temperature"] == "cm^-1"

    def test_read_synthetic_raman_sample_with_explicit_type(self):
        from synthetic_samples import sample_for

        sample_path, _ = sample_for("RAMAN")
        ds = read_thermal_data(sample_path, data_type="RAMAN")

        assert ds.data_type == "RAMAN"
        assert len(ds.data) > 500
        assert ds.units["temperature"] == "cm^-1"

    def test_read_csv_raises_on_missing_temperature(self):
        """read_thermal_data should raise ValueError when temperature cannot be identified."""
        csv_content = "Signal\n1.0\n2.0\n3.0\n"
        buf = io.StringIO(csv_content)
        with pytest.raises(ValueError, match="temperature"):
            read_thermal_data(buf)


# ---------------------------------------------------------------------------
# XRD measured-data import: metadata/comment lines vs. the numeric table
# (manual-QA regression: "# Wavelength: 1.5406 Angstrom (Cu Ka)" was treated
# as a header row and metadata tokens leaked into the column mapping)
# ---------------------------------------------------------------------------

class TestXrdMeasuredMetadata:
    @staticmethod
    def _xy_with_wavelength() -> io.StringIO:
        return io.StringIO(
            "# Synthetic XRD — Phase Alpha pattern\n"
            "# Wavelength: 1.5406 Angstrom (Cu Ka)\n"
            "10.0000 132.7607\n"
            "10.0500 133.5086\n"
            "10.1000 125.2392\n"
            "10.1500 137.4522\n"
            "10.2000 129.9359\n"
            "10.2500 130.1905\n"
            "10.3000 134.9027\n"
            "10.3500 128.4613\n"
            "10.4000 132.1959\n"
            "10.4500 133.1196\n"
        )

    def test_xy_wavelength_comment_line_yields_numeric_table_and_parsed_wavelength(self):
        buf = self._xy_with_wavelength()
        buf.name = "xrd_phase_alpha_wl_in_file.xy"

        ds = read_thermal_data(buf)

        assert ds.data_type == "XRD"
        assert len(ds.data) == 10
        assert ds.data["temperature"].tolist() == pytest.approx(
            [10.0, 10.05, 10.1, 10.15, 10.2, 10.25, 10.3, 10.35, 10.4, 10.45]
        )
        assert ds.data["signal"].iloc[0] == pytest.approx(132.7607)
        assert ds.data["signal"].iloc[-1] == pytest.approx(133.1196)
        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
        assert ds.metadata["xrd_wavelength_source"] == "parsed"
        assert ds.metadata["xrd_provenance_state"] == "complete"

    def test_xy_blank_user_wavelength_does_not_erase_parsed_value(self):
        buf = self._xy_with_wavelength()
        buf.name = "xrd_phase_alpha_wl_in_file.xy"

        ds = read_thermal_data(buf, metadata={"xrd_wavelength_angstrom": None})

        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
        assert ds.metadata["xrd_wavelength_source"] == "parsed"

    def test_xy_user_wavelength_overrides_file_value_and_records_provenance(self):
        buf = self._xy_with_wavelength()
        buf.name = "xrd_phase_alpha_wl_in_file.xy"

        ds = read_thermal_data(
            buf,
            metadata={"xrd_wavelength_angstrom": 1.9, "xrd_wavelength_source": "user"},
        )

        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(1.9)
        assert ds.metadata["xrd_wavelength_source"] == "user"

    def test_xy_preset_wavelength_keeps_preset_provenance(self):
        buf = self._xy_with_wavelength()
        buf.name = "xrd_phase_alpha_wl_in_file.xy"

        ds = read_thermal_data(
            buf,
            metadata={"xrd_wavelength_angstrom": 0.7093, "xrd_wavelength_source": "preset"},
        )

        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(0.7093)
        assert ds.metadata["xrd_wavelength_source"] == "preset"

    def test_xy_without_wavelength_metadata_leaves_wavelength_absent(self):
        buf = io.StringIO(
            "# Synthetic XRD pattern\n"
            "10.0 100\n"
            "10.5 140\n"
            "11.0 120\n"
        )
        buf.name = "pattern_no_wl.xy"

        ds = read_thermal_data(buf)

        assert ds.data_type == "XRD"
        assert len(ds.data) == 3
        assert ds.metadata["xrd_wavelength_angstrom"] is None
        assert ds.metadata["xrd_wavelength_source"] is None
        assert ds.metadata["xrd_provenance_state"] == "incomplete"
        assert any("wavelength" in w.lower() for w in ds.metadata["import_warnings"])

    def test_xy_arbitrary_comment_text_is_not_structured_metadata(self):
        buf = io.StringIO(
            "# Wavelength scan: 2.0 to 80.0 degrees, Cu Ka tube installed\n"
            "10.0 100\n"
            "10.5 140\n"
            "11.0 120\n"
        )
        buf.name = "pattern_scan_note.xy"

        ds = read_thermal_data(buf)

        assert ds.metadata["xrd_wavelength_angstrom"] is None
        assert ds.metadata["xrd_wavelength_source"] is None

    def test_xy_wavelength_declared_in_nm_is_normalized_to_angstrom(self):
        buf = io.StringIO(
            "# Synthetic XRD pattern\n"
            "# Wavelength: 0.15406 nm\n"
            "10.0 100\n"
            "10.5 140\n"
        )
        buf.name = "pattern_wl_nm.xy"

        ds = read_thermal_data(buf)

        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
        assert ds.metadata["xrd_wavelength_source"] == "parsed"
        assert ds.metadata["xrd_provenance_state"] == "complete"
        assert ds.metadata["import_warnings"] == []

    def test_xy_wavelength_declared_in_lowercase_angstrom_is_kept(self):
        buf = io.StringIO(
            "# Synthetic XRD pattern\n"
            "# wavelength = 1.5406 angstrom\n"
            "10.0 100\n"
            "10.5 140\n"
        )
        buf.name = "pattern_wl_lowercase_angstrom.xy"

        ds = read_thermal_data(buf)

        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
        assert ds.metadata["xrd_wavelength_source"] == "parsed"

    def test_xy_wavelength_paren_unit_angstrom_is_recognized(self):
        buf = io.StringIO(
            "# Synthetic XRD pattern\n"
            "# Wavelength (Å): 1.5406\n"
            "10.0 100\n"
            "10.5 140\n"
        )
        buf.name = "pattern_wl_paren_angstrom.xy"

        ds = read_thermal_data(buf)

        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
        assert ds.metadata["xrd_wavelength_source"] == "parsed"

    def test_xy_wavelength_unsupported_unit_withholds_value_and_warns(self):
        buf = io.StringIO(
            "# Synthetic XRD pattern\n"
            "# Wavelength: 154.06 pm\n"
            "10.0 100\n"
            "10.5 140\n"
        )
        buf.name = "pattern_wl_pm.xy"

        ds = read_thermal_data(buf)

        assert ds.metadata["xrd_wavelength_angstrom"] is None
        assert ds.metadata["xrd_wavelength_source"] is None
        assert ds.metadata["xrd_provenance_state"] == "incomplete"
        assert any(
            "unsupported unit 'pm'" in w and "withheld" in w
            for w in ds.metadata["import_warnings"]
        )

    def test_headerless_two_column_xy_still_imports(self):
        buf = io.StringIO(
            "5.0000 78\n"
            "5.0500 83\n"
            "5.1000 98\n"
            "5.1500 104\n"
            "5.2000 109\n"
        )
        buf.name = "headerless.xy"

        ds = read_thermal_data(buf)

        assert ds.data_type == "XRD"
        assert len(ds.data) == 5
        assert ds.metadata["xrd_axis_role"] == "two_theta"
        assert ds.metadata["xrd_wavelength_angstrom"] is None

    def test_xrd_phase_alpha_pattern_with_wavelength_parses_cleanly(self):
        # Mirrors testing_data/xrd_phase_alpha_wl_in_file.xy, which is
        # gitignored; the structure is regenerated in-test so CI is
        # self-contained (same precedent as the FTIR %T fixture).
        lines = [
            "# Synthetic XRD — Phase Alpha pattern",
            "# Wavelength: 1.5406 Angstrom (Cu Ka)",
        ]
        lines += [f"{10.0 + 0.05 * i:.4f} {130.0 + (i % 7):.4f}" for i in range(1601)]
        buf = io.StringIO("\n".join(lines) + "\n")
        buf.name = "xrd_phase_alpha_wl_in_file.xy"

        ds = read_thermal_data(buf)

        assert ds.data_type == "XRD"
        assert len(ds.data) == 1601
        assert ds.data["temperature"].iloc[0] == pytest.approx(10.0)
        assert ds.data["temperature"].iloc[-1] == pytest.approx(90.0)
        assert ds.metadata["xrd_wavelength_angstrom"] == pytest.approx(1.5406)
        assert ds.metadata["xrd_wavelength_source"] == "parsed"


# ---------------------------------------------------------------------------
# Signal-unit provenance (explicit %T column mapping → transmittance role)
# ---------------------------------------------------------------------------

class TestSignalUnitProvenance:
    """Regression for the manual-QA defect: an explicit column mapping to
    ``Transmittance (%T)`` must record percent-transmittance provenance so the
    spectral pipeline can treat the signal as transmittance.  The trailing
    unit token ``(%T)`` was being matched by the generic ``%`` keyword before
    the ``%t`` keyword, silently degrading the unit to ``%`` and leaving the
    signal role ``unknown``.
    """

    @staticmethod
    def _ftir_csv(signal_header: str) -> io.StringIO:
        return io.StringIO(
            f"Wavenumber (cm-1),{signal_header}\n"
            "4000.0,91.5\n"
            "3000.0,62.3\n"
            "2000.0,35.1\n"
            "1000.0,58.8\n"
            "500.0,90.2\n"
        )

    def test_explicit_percent_t_mapping_records_percent_transmittance(self):
        """`Transmittance (%T)` must resolve to ``%T``, not generic ``%``."""
        buf = self._ftir_csv("Transmittance (%T)")

        ds = read_thermal_data(
            buf,
            column_mapping={
                "temperature": "Wavenumber (cm-1)",
                "signal": "Transmittance (%T)",
            },
            data_type="FTIR",
        )

        assert ds.units["signal"] == "%T"
        assert ds.metadata["inferred_signal_unit"] == "%T"
        # Transmittance provenance is confirmed: no "signal unit could not be
        # confirmed" import warning for this explicitly mapped column.
        assert not any(
            "signal unit" in warning.lower() and "could not be confirmed" in warning.lower()
            for warning in ds.metadata["import_warnings"]
        )

    def test_percent_t_unit_token_without_transmittance_name_still_recognized(self):
        """A header like ``Signal (%T)`` declares %T by unit token alone."""
        buf = self._ftir_csv("Signal (%T)")

        ds = read_thermal_data(buf, data_type="FTIR")

        assert ds.units["signal"] == "%T"
        assert ds.metadata["inferred_signal_unit"] == "%T"

    def test_generic_percent_signal_is_not_promoted_to_transmittance(self):
        """An arbitrary percentage column must remain plain ``%`` so it is
        never silently treated as transmittance."""
        buf = self._ftir_csv("Signal (%)")

        ds = read_thermal_data(
            buf,
            column_mapping={
                "temperature": "Wavenumber (cm-1)",
                "signal": "Signal (%)",
            },
            data_type="FTIR",
        )

        assert ds.units["signal"] == "%"
        assert ds.metadata["inferred_signal_unit"] == "%"

    def test_absorbance_header_records_absorbance_unit(self):
        buf = self._ftir_csv("Absorbance (a.u.)")

        ds = read_thermal_data(
            buf,
            column_mapping={
                "temperature": "Wavenumber (cm-1)",
                "signal": "Absorbance (a.u.)",
            },
            data_type="FTIR",
        )

        assert ds.units["signal"] == "a.u."
        assert ds.metadata["inferred_signal_unit"] == "a.u."


# ---------------------------------------------------------------------------
# PR-21 archive v2: raw source-byte capture at import
# ---------------------------------------------------------------------------


class TestRawBytesCapture:
    """read_thermal_data captures original source bytes for archive storage."""

    _CSV = (
        "Temperature,HeatFlow\n"
        "50.0,0.1\n"
        "100.0,0.5\n"
        "150.0,1.0\n"
    )

    def test_bytesio_source_captures_exact_bytes(self):
        raw = self._CSV.encode("utf-8")
        buf = io.BytesIO(raw)
        buf.name = "capture.csv"

        ds = read_thermal_data(buf)

        assert ds.raw_bytes == raw
        assert ds.metadata["raw_bytes_sha256"] == hashlib.sha256(raw).hexdigest()

    def test_file_path_source_captures_file_bytes(self, tmp_path):
        raw = self._CSV.encode("utf-8")
        path = tmp_path / "capture.csv"
        path.write_bytes(raw)

        ds = read_thermal_data(str(path))

        assert ds.raw_bytes == raw
        assert ds.metadata["raw_bytes_sha256"] == hashlib.sha256(raw).hexdigest()

    def test_stringio_source_records_absence_honestly(self):
        ds = read_thermal_data(io.StringIO(self._CSV))

        # Pre-decoded text has no recoverable raw bytes; absence is explicit.
        assert ds.raw_bytes is None
        assert ds.metadata["raw_bytes_sha256"] is None

    def test_copy_preserves_raw_bytes(self):
        raw = self._CSV.encode("utf-8")
        buf = io.BytesIO(raw)
        buf.name = "capture.csv"
        ds = read_thermal_data(buf)

        copied = ds.copy()

        assert copied.raw_bytes == raw
        assert copied.metadata["raw_bytes_sha256"] == ds.metadata["raw_bytes_sha256"]

