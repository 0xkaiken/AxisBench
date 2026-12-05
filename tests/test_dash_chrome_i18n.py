"""Dash chrome: i18n helpers and root layout wiring."""

from __future__ import annotations

from dash_app.i18n import normalize_locale


def test_normalize_locale_accepts_bcp47_prefix():
    assert normalize_locale("tr-TR") == "tr"
    assert normalize_locale("EN") == "en"
    assert normalize_locale("xx") == "en"


def test_sidebar_lists_preview_modules_under_analysis_without_flag(monkeypatch):
    """Kinetics and deconvolution sit under XRD in Analysis, flagged by a Preview badge."""
    import json

    monkeypatch.delenv("MATERIALSCOPE_ENABLE_PREVIEW_MODULES", raising=False)
    from dash_app.layout import build_sidebar_inner

    markup = json.dumps(build_sidebar_inner("en", "light").to_plotly_json(), default=str)

    analysis_idx = markup.index("Analysis")
    management_idx = markup.index("Management", analysis_idx)
    xrd_idx = markup.index("/xrd")
    kinetics_idx = markup.index("/kinetics")
    deconv_idx = markup.index("/deconvolution")

    assert analysis_idx < xrd_idx < kinetics_idx < deconv_idx < management_idx
    assert markup.count("sidebar-nav-badge") == 2
    # No separate Advanced / Preview section.
    assert "Advanced / Preview" not in markup


