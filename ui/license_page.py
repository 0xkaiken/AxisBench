"""License info and report branding page (legacy Streamlit interface)."""

from __future__ import annotations

import streamlit as st

from ui.components.chrome import render_page_header
from utils.i18n import t
from utils.license_manager import APP_VERSION


def render():
    render_page_header(t("license.title"), t("license.caption"), badge=t("license.hero_badge"))
    lang = st.session_state.get("ui_language", "tr")

    c1, c2 = st.columns(2)
    c1.metric("Lisans" if lang == "tr" else "License", "MIT Open Source")
    c2.metric("Sürüm" if lang == "tr" else "Version", APP_VERSION)

    st.info(
        "AxisBench, MIT Lisansı altında tamamen açık kaynaklıdır. Tüm içe aktarma, analiz, raporlama ve proje kaydetme özellikleri sınırsız açıktır."
        if lang == "tr"
        else "AxisBench is open source under the MIT License. All import, analysis, reporting, and project-save features are unlocked."
    )

    branding = st.session_state.setdefault("branding", {})
    with st.form("branding_form", clear_on_submit=False):
        report_title = st.text_input(
            "Rapor başlığı" if lang == "tr" else "Report title",
            value=branding.get("report_title", "AxisBench Scientific Report"),
        )
        company_name = st.text_input(
            "Kurum / Şirket" if lang == "tr" else "Institution / Company",
            value=branding.get("company_name", ""),
        )
        lab_name = st.text_input("Laboratuvar" if lang == "tr" else "Laboratory", value=branding.get("lab_name", ""))
        analyst_name = st.text_input("Analist" if lang == "tr" else "Analyst", value=branding.get("analyst_name", ""))
        report_notes = st.text_area(
            "Varsayılan rapor notları" if lang == "tr" else "Default report notes",
            value=branding.get("report_notes", ""),
            height=140,
            placeholder="Kalite notları, kabul kriterleri veya özet yorumlar."
            if lang == "tr"
            else "Quality notes, acceptance criteria, or summary remarks.",
        )
        logo_file = st.file_uploader(
            "Kurum / laboratuvar logosu (PNG/JPG)" if lang == "tr" else "Institution / lab logo (PNG/JPG)",
            type=["png", "jpg", "jpeg"],
            key="branding_logo_uploader",
        )
        saved = st.form_submit_button("Markayı Kaydet" if lang == "tr" else "Save Branding")

    if saved:
        branding["report_title"] = report_title
        branding["company_name"] = company_name
        branding["lab_name"] = lab_name
        branding["analyst_name"] = analyst_name
        branding["report_notes"] = report_notes
        if logo_file is not None:
            branding["logo_bytes"] = logo_file.getvalue()
            branding["logo_name"] = logo_file.name
        st.success(
            "Marka ayarları güncellendi."
            if lang == "tr"
            else "Branding updated for the current project/session."
        )

    if branding.get("logo_bytes"):
        st.image(branding["logo_bytes"], width=220)
        if branding.get("logo_name"):
            st.caption(
                f"Mevcut logo: {branding['logo_name']}"
                if lang == "tr"
                else f"Current logo: {branding['logo_name']}"
            )
