"""Minimal UI translation helpers for AxisBench."""

from __future__ import annotations

import streamlit as st


SUPPORTED_LANGUAGES = {
    "tr": "TR",
    "en": "EN",
}

TRANSLATIONS = {
    "app.brand": {
        "tr": "AxisBench",
        "en": "AxisBench",
    },
    "app.tagline": {
        "tr": "Çok modlu DSC/TGA/DTA/FTIR/RAMAN/XRD karakterizasyon çalışma alanı",
        "en": "Multimodal DSC/TGA/DTA/FTIR/RAMAN/XRD characterization workbench",
    },
    "app.language": {
        "tr": "Dil",
        "en": "Language",
    },
    "app.license.development": {
        "tr": "MIT Açık Kaynak",
        "en": "MIT Open Source",
    },
    "app.license.trial": {
        "tr": "Deneme",
        "en": "Trial",
    },
    "app.license.activated": {
        "tr": "Aktif",
        "en": "Activated",
    },
    "app.license.read_only": {
        "tr": "Salt Okunur",
        "en": "Read Only",
    },
    "app.license.unlicensed": {
        "tr": "Lisanssız",
        "en": "Unlicensed",
    },
    "nav.import": {
        "tr": "Veri Al",
        "en": "Import Runs",
    },
    "nav.primary": {
        "tr": "Ana Akış",
        "en": "Primary Flow",
    },
    "nav.analyses": {
        "tr": "Analizler",
        "en": "Analyses",
    },
    "nav.management": {
        "tr": "Yönetim",
        "en": "Management",
    },
    "nav.compare": {
        "tr": "Karşılaştırma",
        "en": "Compare Workspace",
    },
    "nav.dsc": {
        "tr": "DSC Analizi",
        "en": "DSC Analysis",
    },
    "nav.tga": {
        "tr": "TGA Analizi",
        "en": "TGA Analysis",
    },
    "nav.ftir": {
        "tr": "FTIR Analizi",
        "en": "FTIR Analysis",
    },
    "nav.raman": {
        "tr": "Raman Analizi",
        "en": "Raman Analysis",
    },
    "nav.xrd": {
        "tr": "XRD Analizi",
        "en": "XRD Analysis",
    },
    "nav.report": {
        "tr": "Rapor Merkezi",
        "en": "Report Center",
    },
    "nav.project": {
        "tr": "Proje Alanı",
        "en": "Project Workspace",
    },
    "nav.license": {
        "tr": "Lisans ve Marka",
        "en": "License & Branding",
    },
    "nav.about": {
        "tr": "Hakkında",
        "en": "About",
    },
    "nav.settings": {
        "tr": "Ayarlar",
        "en": "Settings",
    },
    "settings.page_title": {
        "tr": "Hesap ve Ayarlar",
        "en": "Account & Settings",
    },
    "settings.page_caption": {
        "tr": "Hesap kimliğiniz ve kayıtlı kişisel tercihleriniz",
        "en": "Your verified account identity and saved personal preferences",
    },
    "settings.account_title": {
        "tr": "Hesap",
        "en": "Account",
    },
    "settings.identity_note": {
        "tr": "Kimlik bilgileri kimlik sağlayıcınız tarafından yönetilir; AxisBench bunları düzenleyemez.",
        "en": "Identity fields are managed by your identity provider; AxisBench cannot edit them.",
    },
    "settings.account_unknown": {
        "tr": "Bilinmeyen kullanıcı",
        "en": "Unknown user",
    },
    "settings.account_provider_google": {
        "tr": "Google ile giriş yapıldı",
        "en": "Signed in with Google",
    },
    "settings.account_provider_local": {
        "tr": "Yerel kullanıcı",
        "en": "Local user",
    },
    "settings.prefs_title": {
        "tr": "Kişisel Tercihler",
        "en": "Personal Preferences",
    },
    "settings.prefs_note": {
        "tr": "Bu tercihler hesabınıza kaydedilir ve oturumlar arasında korunur.",
        "en": "These preferences are saved to your account and persist across sessions.",
    },
    "settings.logout": {
        "tr": "Çıkış yap",
        "en": "Sign out",
    },
    "settings.session_title": {
        "tr": "Oturum",
        "en": "Session",
    },
    "settings.session_note": {
        "tr": "Bu tarayıcıdaki oturumu kapatır. Projelerin ve tercihlerin hesabında kalır; tekrar giriş yaptığında kaldığın yerden devam edersin.",
        "en": "Signs you out on this browser. Your projects and preferences stay with your account; sign in again to pick up where you left off.",
    },
    "settings.saved": {
        "tr": "Tercih kaydedildi.",
        "en": "Preference saved.",
    },
    "settings.save_failed": {
        "tr": "Tercih kaydedilemedi; bu oturumda uygulandı.",
        "en": "Preference could not be saved; applied for this session.",
    },
    "settings.openalex_title": {
        "tr": "Literatür araması: kendi OpenAlex anahtarın",
        "en": "Literature search: your own OpenAlex key",
    },
    "settings.openalex_note": {
        "tr": "Literatür aramaları varsayılan olarak AxisBench'in paylaşımlı OpenAlex bütçesini kullanır. "
        "Kendi ücretsiz anahtarını eklersen aramaların kendi günlük bütçenden yapılır ve paylaşımlı bütçe dolduğunda etkilenmezsin. "
        "Anahtar şifreli saklanır, sadece senin aramalarında kullanılır ve bir daha gösterilmez.",
        "en": "Literature searches use AxisBench's shared OpenAlex budget by default. "
        "Add your own free key and your searches run on your own daily budget, unaffected when the shared one runs out. "
        "The key is stored encrypted, used only for your searches, and never shown again.",
    },
    "settings.openalex_get_key": {
        "tr": "Ücretsiz anahtar al (openalex.org)",
        "en": "Get a free key (openalex.org)",
    },
    "settings.openalex_placeholder": {
        "tr": "OpenAlex API anahtarı",
        "en": "OpenAlex API key",
    },
    "settings.openalex_save": {
        "tr": "Doğrula ve kaydet",
        "en": "Verify and save",
    },
    "settings.openalex_remove": {
        "tr": "Anahtarı kaldır",
        "en": "Remove key",
    },
    "settings.openalex_status_none": {
        "tr": "Kayıtlı anahtar yok — paylaşımlı bütçe kullanılıyor.",
        "en": "No key saved — searches use the shared budget.",
    },
    "settings.openalex_status_saved": {
        "tr": "Anahtarın kayıtlı (…{hint}). Literatür aramaların bu anahtarla yapılıyor.",
        "en": "Your key is saved (…{hint}). Your literature searches run on it.",
    },
    "settings.openalex_saved_budget": {
        "tr": "Anahtar doğrulandı ve kaydedildi (…{hint}). Günlük bütçe: ${budget}.",
        "en": "Key verified and saved (…{hint}). Daily budget: ${budget}.",
    },
    "settings.openalex_removed": {
        "tr": "Anahtar kaldırıldı — aramalar yeniden paylaşımlı bütçeyi kullanıyor.",
        "en": "Key removed — searches use the shared budget again.",
    },
    "settings.openalex_empty": {
        "tr": "Önce bir anahtar yapıştır.",
        "en": "Paste a key first.",
    },
    "settings.openalex_invalid": {
        "tr": "OpenAlex bu anahtarı kabul etmedi. Kopyalarken eksik kalmadığından emin ol.",
        "en": "OpenAlex rejected this key. Check that it was copied in full.",
    },
    "settings.openalex_unreachable": {
        "tr": "OpenAlex'e ulaşılamadı, anahtar doğrulanamadı. Birazdan tekrar dene.",
        "en": "OpenAlex could not be reached to verify the key. Try again shortly.",
    },
    "settings.openalex_unavailable": {
        "tr": "Bu kurulumda kişisel anahtar saklama kapalı; sunucunun anahtarı kullanılıyor.",
        "en": "Personal keys can't be stored in this installation; the server key is used.",
    },
    "settings.openalex_failed": {
        "tr": "İşlem tamamlanamadı. Birazdan tekrar dene.",
        "en": "That didn't go through. Try again shortly.",
    },
    "literature.reason.quota_exhausted.server": {
        "tr": "Paylaşımlı OpenAlex günlük bütçesi bugün için doldu; 00:00 UTC'de yenilenir. "
        "Beklemeden devam etmek için MATERIALSCOPE_OPENALEX_API_KEY ile kendi ücretsiz OpenAlex anahtarını ayarlayabilirsin.",
        "en": "The shared OpenAlex daily budget is used up for today; it resets at 00:00 UTC. "
        "To keep searching now, set your own free OpenAlex key in MATERIALSCOPE_OPENALEX_API_KEY.",
    },
    "literature.reason.quota_exhausted.user": {
        "tr": "OpenAlex anahtarının günlük bütçesi bugün için doldu; 00:00 UTC'de yenilenir.",
        "en": "Your OpenAlex key's daily budget is used up for today; it resets at 00:00 UTC.",
    },
    "literature.reason.invalid_api_key.user": {
        "tr": "OpenAlex anahtarın reddedildi; güncelle ya da kaldır.",
        "en": "OpenAlex rejected your key; update or remove it.",
    },
    "literature.reason.invalid_api_key.server": {
        "tr": "Sunucunun OpenAlex anahtarı reddedildi; yöneticiye haber ver.",
        "en": "The server's OpenAlex key was rejected; let the administrator know.",
    },
    "sidebar.account_label": {
        "tr": "Hesap",
        "en": "Account",
    },
    "sidebar.account_local": {
        "tr": "Yerel Kullanıcı",
        "en": "Local User",
    },
    "nav.preview": {
        "tr": "Laboratuvar Önizlemesi",
        "en": "Lab Preview",
    },
    "nav.section_primary": {
        "tr": "Ana",
        "en": "Primary",
    },
    "nav.section_analysis": {
        "tr": "Analiz",
        "en": "Analysis",
    },
    "nav.section_management": {
        "tr": "Yönetim",
        "en": "Management",
    },
    "nav.skip": {"tr": "İçeriğe geç", "en": "Skip to content"},
    "nav.menu": {"tr": "Menü", "en": "Menu"},
    "nav.close": {"tr": "Kapat", "en": "Close"},
    "nav.find_page": {"tr": "Sayfa bul", "en": "Find a page"},
    "nav.search_hint": {"tr": "Sayfa veya teknik ara", "en": "Search pages or techniques"},
    "nav.no_match": {"tr": "Eşleşen sayfa yok.", "en": "No matching pages."},
    "nav.find_keys": {
        "tr": "Ok tuşlarıyla seçin, Enter ile açın.",
        "en": "Select with the arrow keys. Press Enter to open.",
    },
    "nav.dta": {
        "tr": "DTA Analizi",
        "en": "DTA Analysis",
    },
    "dash.sidebar.tagline": {
        "tr": "Çok modlu malzeme karakterizasyon çalışma alanı",
        "en": "Multimodal materials characterization workbench",
    },
    "sidebar.history_title": {
        "tr": "Son Geçmiş",
        "en": "Recent History",
    },
    "sidebar.history_empty": {
        "tr": "Henüz geçmiş yok.",
        "en": "No history yet.",
    },
    "ui.theme_hint": {
        "tr": "Renk teması",
        "en": "Color theme",
    },
    "ui.theme_use_light": {
        "tr": "Açık temayı kullan",
        "en": "Use light theme",
    },
    "ui.theme_use_dark": {
        "tr": "Koyu temayı kullan",
        "en": "Use dark theme",
    },
    "ui.theme_current_light": {
        "tr": "Açık",
        "en": "Light",
    },
    "ui.theme_current_dark": {
        "tr": "Koyu",
        "en": "Dark",
    },
    "ui.language": {
        "tr": "Dil",
        "en": "Language",
    },
    "dash.guidance.typical_workflow_title": {
        "tr": "Tipik iş akışı",
        "en": "Typical workflow",
    },
    "dash.guidance.next_step_title": {
        "tr": "Önerilen sonraki adım",
        "en": "Next recommended step",
    },
    "dash.guidance.prereq_title": {
        "tr": "Önce yapılacaklar",
        "en": "What to do first",
    },
    # --- Dash Compare workspace ---
    "dash.compare.title": {"tr": "Karşılaştırma Alanı", "en": "Compare Workspace"},
    "dash.compare.caption": {
        "tr": "Ölçümleri üst üste görün, referanstan farkı ölçün veya tekrarların dağılımını inceleyin.",
        "en": "Overlay runs, measure the difference from a reference or inspect the spread of replicates.",
    },
    "dash.compare.badge": {"tr": "Karşılaştır", "en": "Compare"},
    "dash.compare.guidance_what_title": {"tr": "Bu sayfa ne yapar?", "en": "What this page does"},
    "dash.compare.guidance_what_body": {
        "tr": (
            "Analiz türünü ve koşuları seçerek yeniden kullanılabilir bir karşılaştırma alanı oluşturun; ardından "
            "eğrileri en iyi sürüm veya ham modda üst üste yerleştirin."
        ),
        "en": (
            "Build a reusable compare workspace by selecting analysis type and runs, then overlaying curves in "
            "best-available or raw mode."
        ),
    },
    "dash.compare.workflow_step1": {
        "tr": "İçe aktardığınız koşularla uyumlu bir analiz türü seçin.",
        "en": "Choose an analysis type compatible with your imported runs.",
    },
    "dash.compare.workflow_step2": {
        "tr": "Koşuları seçin ve üst üste bindirmeyi gözden geçirin (karşılaştırma için 2+ koşu önerilir).",
        "en": "Select runs and review the overlay (2+ runs recommended for comparison).",
    },
    "dash.compare.workflow_step3": {
        "tr": "Karşılaştırma alanını kaydedin; ardından raporda bağlam için Rapor Merkezi'ni açın.",
        "en": "Save compare workspace, then open Report Center to include compare context.",
    },
    "dash.compare.usage_title": {"tr": "Kullanım notları", "en": "Usage notes"},
    "dash.compare.usage_bullet1": {
        "tr": "Üst üste karşılaştırma için en az iki seçili koşu gerekir.",
        "en": "Overlay comparison requires at least two selected runs.",
    },
    "dash.compare.usage_bullet2": {
        "tr": "Toplu çalıştırma bir veya daha fazla seçili koşu ile yapılabilir.",
        "en": "Batch execution can run with one or more selected runs.",
    },
    "dash.compare.next_step_body": {
        "tr": "Rapor çıktıları üretmeden önce Karşılaştırma Alanını kaydedin.",
        "en": "Save Compare Workspace before generating report outputs.",
    },
    "dash.compare.label_analysis_type": {"tr": "Analiz türü", "en": "Analysis Type"},
    "dash.compare.label_selected_runs": {"tr": "Seçili koşular", "en": "Selected Runs"},
    "dash.compare.label_overlay_signal": {"tr": "Bindirme sinyali", "en": "Overlay signal"},
    "dash.compare.label_workspace_notes": {"tr": "Çalışma alanı notları", "en": "Workspace Notes"},
    "dash.compare.overlay_best": {"tr": "En iyi mevcut sinyal", "en": "Best available"},
    "dash.compare.overlay_raw": {"tr": "Ham veri", "en": "Raw import"},
    "dash.compare.all": {"tr": "Tümünü seç", "en": "Select all"},
    "dash.compare.reference": {"tr": "Referans koşusu", "en": "Reference run"},
    "dash.compare.lower": {"tr": "Alt sınır", "en": "From"},
    "dash.compare.upper": {"tr": "Üst sınır", "en": "To"},
    "dash.compare.reset": {"tr": "Tam aralık", "en": "Full range"},
    "dash.compare.view": {"tr": "Grafik görünümü", "en": "Plot view"},
    "dash.compare.overlay": {"tr": "Üst üste", "en": "Overlay"},
    "dash.compare.difference": {"tr": "Fark", "en": "Difference"},
    "dash.compare.band": {"tr": "Ortalama ± SS", "en": "Mean ± SD"},
    "dash.compare.download": {"tr": "Hizalı CSV indir", "en": "Download aligned CSV"},
    "dash.compare.choose": {"tr": "Koşuları seçin", "en": "Choose runs"},
    "dash.compare.demo": {
        "tr": "Sentetik A ve B koşuları. Projenize veri eklenmez.",
        "en": "Synthetic runs A and B. Nothing is added to your project.",
    },
    "dash.compare.back": {"tr": "Ölçümlerime dön", "en": "Back to my runs"},
    "dash.compare.native_axis": {"tr": "Kaynak eksenleri", "en": "Native axes"},
    "dash.compare.native_signal": {"tr": "Kaynak sinyalleri", "en": "Native signals"},
    "dash.compare.sd": {"tr": "±1 örnek standart sapması", "en": "±1 sample SD"},
    "dash.compare.mean": {"tr": "Ortalama ({n} koşu)", "en": "Mean of {n} runs"},
    "dash.compare.diff_axis": {"tr": "Koşu − referans ({unit})", "en": "Run − reference ({unit})"},
    "dash.compare.basis.raw": {"tr": "Ham", "en": "Raw"},
    "dash.compare.basis.smoothed": {"tr": "Yumuşatılmış", "en": "Smoothed"},
    "dash.compare.basis.corrected": {"tr": "Düzeltilmiş", "en": "Corrected"},
    "dash.compare.metric.bias": {"tr": "Ort. fark", "en": "Mean Δ"},
    "dash.compare.metric.mae": {"tr": "MAE", "en": "MAE"},
    "dash.compare.metric.rmse": {"tr": "RMSE", "en": "RMSE"},
    "dash.compare.metric.max_abs": {"tr": "Maks. |Δ|", "en": "Max |Δ|"},
    "dash.compare.metric.at": {"tr": "Konum ({unit})", "en": "At ({unit})"},
    "dash.compare.metric.r": {"tr": "Pearson r", "en": "Pearson r"},
    "dash.compare.run": {"tr": "Koşu", "en": "Run"},
    "dash.compare.sample_name": {"tr": "Numune", "en": "Sample"},
    "dash.compare.vendor": {"tr": "Üretici", "en": "Vendor"},
    "dash.compare.heating_rate": {"tr": "Isıtma hızı (K/dk)", "en": "Heating rate (K/min)"},
    "dash.compare.points": {"tr": "Nokta", "en": "Points"},
    "dash.compare.saved_result": {"tr": "Kayıtlı sonuç", "en": "Saved result"},
    "dash.compare.id": {"tr": "Sonuç", "en": "Result"},
    "dash.compare.dataset_key": {"tr": "Ölçüm", "en": "Measurement"},
    "dash.compare.status": {"tr": "Durum", "en": "Status"},
    "dash.compare.saved_at_utc": {"tr": "Kayıt zamanı (UTC)", "en": "Saved at (UTC)"},
    "dash.compare.largest": {
        "tr": "En büyük mutlak fark: {x} {axis} konumunda {distance} {unit}.",
        "en": "Largest absolute difference: {distance} {unit} at {x} {axis}.",
    },
    "dash.compare.distances": {"tr": "Referanstan farklar ({unit})", "en": "Differences from reference ({unit})"},
    "dash.compare.method_title": {"tr": "Hesaplama yöntemi", "en": "How these values are calculated"},
    "dash.compare.method": {
        "tr": "Ortak aralıktaki her referans noktasına eşit ağırlık verilir. Diğer eğriler doğrusal ara değerleme ile hizalanır. Δ = koşu − referans. MAE ortalama mutlak fark, RMSE ise farkların karelerinin ortalamasının kareköküdür ({unit}).",
        "en": "Each measured reference point in the shared interval has equal weight. Other runs are linearly interpolated there, never extrapolated. Δ = run − reference. MAE is the mean absolute difference and RMSE the root mean square difference ({unit}).",
    },
    "dash.compare.spread_note": {
        "tr": "Bant, referans dahil tüm koşuların noktasal ortalaması ± örnek standart sapmasıdır (n−1). Güven aralığı değildir. Koşuların eşdeğer koşullarda ölçüldüğünü ve aynı şekilde işlendiğini doğrulayın.",
        "en": "The band is the pointwise mean ± one sample standard deviation (n−1) across all runs, including the reference. It is not a confidence interval. Check that acquisition and processing settings match before interpreting runs as replicates.",
    },
    "dash.compare.pp_note": {
        "tr": "pp yüzde puanı anlamına gelir, bağıl yüzde değişim değildir.",
        "en": "pp means percentage points, not relative percent change.",
    },
    "dash.compare.no_r": {
        "tr": "Sabit sinyalde veya üçten az noktada Pearson r gösterilmez.",
        "en": "Pearson r is withheld for a constant signal or fewer than three positions.",
    },
    "dash.compare.relative_to": {"tr": "Referans: {reference}", "en": "Reference: {reference}"},
    "dash.compare.grid": {"tr": "{n} ortak nokta", "en": "{n} aligned points"},
    "dash.compare.withheld": {
        "tr": "Yalnızca kaynak eğrileri gösteriliyor.",
        "en": "Showing native curves only.",
    },
    "dash.compare.issue.selection": {"tr": "Farklı koşular ve bir referans seçin.", "en": "Choose distinct runs and a reference."},
    "dash.compare.issue.technique": {"tr": "Aynı tekniğe ait koşular seçin.", "en": "Choose runs from the same declared technique."},
    "dash.compare.issue.basis": {
        "tr": "İşleme aşamaları farklı. Ham veriyi seçin veya aynı şablonu tüm koşulara uygulayın.",
        "en": "Processing stages differ. Choose Raw import or run the same template on every selection.",
    },
    "dash.compare.issue.role": {
        "tr": "Eksen veya sinyal türü farklı ya da belirsiz. Sütun eşlemelerini kontrol edin.",
        "en": "Axis or signal roles differ or are unresolved. Check the column mappings.",
    },
    "dash.compare.issue.unit": {
        "tr": "Birimler farklı veya eksik. Eksen ve sinyal birimleri aynı olmalıdır.",
        "en": "Units differ or are missing. Select matching axis and signal units.",
    },
    "dash.compare.issue.scale": {
        "tr": "Sıcaklık birimini başlıkta belirtin veya içe aktarırken doğrulayın.",
        "en": "Declare the temperature scale in the header or verify it at import.",
    },
    "dash.compare.issue.polarity": {
        "tr": "İçe aktarırken sinyal yönünü doğrulayın. Ekzo/endo yönü belirsiz veya eşleşmiyor.",
        "en": "Signal polarities are unknown or incompatible. Confirm exo/endo direction at import.",
    },
    "dash.compare.issue.wavelength": {
        "tr": "2θ karşılaştırması için aynı X-ışını dalga boyunu doğrulayın.",
        "en": "Comparing 2θ scans requires the same recorded X-ray wavelength.",
    },
    "dash.compare.issue.samples": {
        "tr": "Eksik veya geçersiz ölçüm noktaları var. Kaynak veriyi kontrol edin.",
        "en": "Missing or non-finite samples prevent alignment. Check the input data.",
    },
    "dash.compare.issue.axis": {
        "tr": "Eksen yineleniyor veya yön değiştiriyor. Her taramayı ayrı içe aktarın.",
        "en": "An axis repeats or changes direction. Import separate scans rather than combining passes.",
    },
    "dash.compare.issue.range": {"tr": "Alt sınır üst sınırdan küçük olmalıdır.", "en": "From must be less than To."},
    "dash.compare.issue.overlap": {
        "tr": "Ortak aralıkta iki referans noktası yok. Aralığı genişletin veya referansı değiştirin.",
        "en": "Fewer than two reference points overlap. Widen the range or change the reference.",
    },
    "dash.compare.stale": {
        "tr": "Ölçüm değişti. İndirmeden önce koşuları tekrar seçin.",
        "en": "The comparison changed. Reselect the runs before downloading.",
    },
    "dash.compare.btn_save_workspace": {"tr": "Karşılaştırma alanını kaydet", "en": "Save Compare Workspace"},
    "dash.compare.batch_title": {"tr": "Toplu şablon", "en": "Batch template"},
    "dash.compare.batch_label_template": {"tr": "İş akışı şablonu", "en": "Workflow template"},
    "dash.compare.batch_run_btn": {"tr": "Seçili koşularda toplu çalıştır", "en": "Run batch on selected runs"},
    "dash.compare.save_ok": {"tr": "Karşılaştırma alanı kaydedildi.", "en": "Compare workspace saved."},
    "dash.compare.save_fail": {"tr": "Kaydetme başarısız: {error}", "en": "Compare workspace save failed: {error}"},
    "dash.compare.batch_need_selection": {
        "tr": "Toplu çalıştırma için en az bir veri seti seçin.",
        "en": "Select at least one dataset for batch run.",
    },
    "dash.compare.batch_fail": {"tr": "Toplu çalıştırma başarısız: {error}", "en": "Batch run failed: {error}"},
    "dash.compare.batch_complete": {
        "tr": "Toplu işlem tamamlandı: kaydedilen={saved}, engellenen={blocked}, başarısız={failed}.",
        "en": "Batch complete: saved={saved}, blocked={blocked}, failed={failed}.",
    },
    "dash.compare.recipe_diff_title": {"tr": "Tarif farkı (run-diff)", "en": "Recipe run-diff"},
    "dash.compare.recipe_diff_left": {"tr": "Sol sonuç", "en": "Left result"},
    "dash.compare.recipe_diff_right": {"tr": "Sağ sonuç", "en": "Right result"},
    "dash.compare.recipe_diff_btn": {"tr": "Kayıtlı tarifleri karşılaştır", "en": "Compare recorded recipes"},
    "dash.compare.recipe_diff_pick_two": {
        "tr": "Fark için iki kayıtlı sonuç seçin.",
        "en": "Pick two saved results to diff.",
    },
    "dash.compare.recipe_diff_same": {
        "tr": "İki farklı sonuç seçin; aynı sonucun tarifi kendisiyle aynıdır.",
        "en": "Pick two different results; a recipe is identical to itself.",
    },
    "dash.compare.recipe_diff_fail": {
        "tr": "Tarif farkı başarısız: {error}",
        "en": "Recipe diff failed: {error}",
    },
    "dash.compare.recipe_diff_identity": {
        "tr": "{label}: {template} v{version} · uygulama {app} · veri karması {digest}",
        "en": "{label}: {template} v{version} · app {app} · dataset hash {digest}",
    },
    "dash.compare.recipe_diff_dataset_match": {
        "tr": "Veri seti kimliği: aynı kayıtlı veri.",
        "en": "Dataset content identity: same recorded dataset.",
    },
    "dash.compare.recipe_diff_dataset_mismatch": {
        "tr": "Veri seti kimliği: farklı veri karmaları — farklar farklı verileri de yansıtabilir.",
        "en": "Dataset content identity: different hashes — differences may also reflect different data.",
    },
    "dash.compare.recipe_diff_identical": {
        "tr": "Kayıtlı parametreler aynı.",
        "en": "Recorded parameters are identical.",
    },
    "dash.compare.recipe_diff_count": {
        "tr": "{count} parametre farkı:",
        "en": "{count} parameter difference(s):",
    },
    "dash.compare.prereq_workspace_body": {
        "tr": "Karşılaştırmayı kullanmadan önce veri setlerini içe aktarın ve analiz sonuçlarını kaydedin.",
        "en": "No active workspace. Import datasets and save analysis results before using Compare.",
    },
    "dash.compare.prereq_workspace_title": {"tr": "Çalışma alanı gerekli", "en": "Workspace required"},
    "dash.compare.prereq_datasets_body": {
        "tr": "Önce koşuları içe aktarın, ardından karşılaştırma bindirmelerini oluşturmak için buraya dönün.",
        "en": "No datasets loaded. Import runs first, then return to build compare overlays.",
    },
    "dash.compare.prereq_datasets_title": {"tr": "Veri seti gerekli", "en": "Datasets required"},
    "dash.compare.prereq_no_eligible_body": {
        "tr": "Veri setleri yüklü ancak kararlı karşılaştırma türleri için uygun değil. Veri türlerini İçe Aktar/Proje üzerinden kontrol edin.",
        "en": "Datasets are loaded but none are eligible for stable compare analysis types. Check dataset data types in Import/Project.",
    },
    "dash.compare.prereq_no_eligible_title": {"tr": "Uygun analiz türü yok", "en": "No eligible analysis type"},
    "dash.compare.prereq_need_analysis_body": {
        "tr": "Uygun koşuları yüklemek ve karşılaştırma alanını kurmak için bir analiz türü seçin.",
        "en": "Select an analysis type to load eligible runs and build the compare workspace.",
    },
    "dash.compare.prereq_need_analysis_title": {"tr": "Analiz türü gerekli", "en": "Analysis type required"},
    "dash.compare.prereq_overlay_runs_body": {
        "tr": "Bindirme için en az iki koşu seçin. Toplu çalıştırma tek seçili koşu ile de çalışabilir.",
        "en": "Select at least two runs to build an overlay. Batch execution can still run with one selected run.",
    },
    "dash.compare.prereq_overlay_runs_title": {"tr": "Bindirme için daha fazla koşu", "en": "More runs needed for overlay"},
    "dash.compare.overlay_build_fail": {
        "tr": "Mevcut seçim için bindirme oluşturulamadı (eksik veri sütunları veya boş analiz durumu).",
        "en": "Could not build an overlay for the current selection (missing data columns or empty analysis state).",
    },
    "dash.compare.figure_caption_best": {"tr": "En iyi kullanılabilir (analiz durumu)", "en": "Best available (analysis state)"},
    "dash.compare.figure_caption_raw": {"tr": "Ham içe aktarım verisi", "en": "Raw import data"},
    "dash.compare.figure_title": {"tr": "{analysis} karşılaştırma — {mode}", "en": "{analysis} Compare — {mode}"},
    "dash.compare.trace_raw_fallback": {"tr": "{label} (ham yedek)", "en": "{label} (raw fallback)"},
    "dash.compare.trace_raw": {"tr": "{label} (ham)", "en": "{label} (raw)"},
    "dash.compare.summary_title": {"tr": "Çalışma alanı özeti", "en": "Workspace Summary"},
    "dash.compare.no_runs_selected": {"tr": "Henüz koşu seçilmedi.", "en": "No runs selected yet."},
    "dash.compare.saved_preview_title": {"tr": "Kayıtlı sonuç önizlemesi", "en": "Saved Result Preview"},
    "dash.compare.no_saved_for_runs": {
        "tr": "Seçili koşular için henüz kayıtlı sonuç yok.",
        "en": "No saved results for the selected runs yet.",
    },
    "dash.compare.batch_panel_title": {"tr": "Son toplu işlem", "en": "Last batch"},
    "dash.compare.batch_outcomes": {
        "tr": "Sonuçlar: kaydedilen={saved}, engellenen={blocked}, başarısız={failed}.",
        "en": "Outcomes: saved={saved}, blocked={blocked}, failed={failed}.",
    },
    "dash.compare.batch_template_line": {"tr": "Şablon: {name}", "en": "Template: {name}"},
    "dash.compare.batch_no_record": {
        "tr": "Bu çalışma alanı için henüz toplu çalıştırma kaydı yok.",
        "en": "No batch run recorded yet for this workspace.",
    },
    "dash.compare.summary_yes": {"tr": "Evet", "en": "Yes"},
    "dash.compare.summary_no": {"tr": "Hayır", "en": "No"},
    # --- Dash Export / Report center ---
    "dash.export.title": {"tr": "Rapor Merkezi", "en": "Report Center"},
    "dash.export.caption": {
        "tr": "Sonuçlarınızı Word/PDF rapor ya da Excel/CSV tablo olarak indirin.",
        "en": "Download your results as a Word/PDF report or an Excel/CSV table.",
    },
    "dash.export.badge": {"tr": "Dışa aktar", "en": "Export"},
    "dash.export.guidance_what_title": {"tr": "Bu sayfa ne yapar?", "en": "What this page does"},
    "dash.export.guidance_what_body": {
        "tr": (
            "Etkin çalışma alanından dışa aktarma çıktıları hazırlayın: ham veri tabloları, normalize sonuçlar ve "
            "markalı DOCX/PDF raporları."
        ),
        "en": (
            "Prepare export artifacts from the active workspace: raw data tables, normalized results, and branded "
            "DOCX/PDF reports."
        ),
    },
    "dash.export.workflow_step1": {
        "tr": "Proje sayfasında çalışma alanı hazır olduğunu doğrulayın (veri setleri/sonuçlar mevcut).",
        "en": "Verify workspace readiness in Project (datasets/results available).",
    },
    "dash.export.workflow_step2": {
        "tr": "Marka alanlarını ayarlayın ve dışa aktarma seçimlerini onaylayın.",
        "en": "Set branding fields and confirm export selections.",
    },
    "dash.export.workflow_step3": {
        "tr": "Veri/sonuçları dışa aktarın veya rapor paketini oluşturun.",
        "en": "Export data/results or generate the report package.",
    },
    "dash.export.next_step_body": {
        "tr": "Dışa aktarmalar eksikse önce eksik analiz sonuçlarını kaydedin ve bu sayfaya dönün.",
        "en": "If exports are incomplete, save missing analysis results first and return to this page.",
    },
    "dash.export.tab_export_data": {"tr": "Veriyi dışa aktar", "en": "Export Data"},
    "dash.export.tab_export_results": {"tr": "Sonuçları dışa aktar", "en": "Export Results"},
    "dash.export.tab_generate_report": {"tr": "Rapor oluştur", "en": "Generate Report"},
    "dash.export.section_raw_data": {"tr": "Ham / içe aktarılan veriyi dışa aktar", "en": "Export Raw / Imported Data"},
    "dash.export.section_results": {"tr": "Normalize sonuçları dışa aktar", "en": "Export Normalized Results"},
    "dash.export.section_report": {"tr": "Markalı rapor oluştur", "en": "Generate Branded Report"},
    "dash.export.label_csv": {"tr": "CSV", "en": "CSV"},
    "dash.export.label_xlsx": {"tr": "Excel (XLSX)", "en": "Excel (XLSX)"},
    "dash.export.label_docx": {"tr": "DOCX", "en": "DOCX"},
    "dash.export.label_pdf": {"tr": "PDF", "en": "PDF"},
    "dash.export.label_select_datasets": {"tr": "Veri setlerini seçin", "en": "Select datasets"},
    "dash.export.label_select_results": {"tr": "Sonuç kayıtlarını seçin", "en": "Select result records"},
    "dash.export.btn_prepare_data": {"tr": "Veri dışa aktarmayı hazırla", "en": "Prepare Data Export"},
    "dash.export.btn_prepare_results": {"tr": "Sonuç dışa aktarmayı hazırla", "en": "Prepare Result Export"},
    "dash.export.btn_prepare_report": {"tr": "Raporu hazırla", "en": "Prepare Report"},
    "dash.export.label_include_figures": {"tr": "Görselleri dahil et", "en": "Include figures"},
    "dash.export.label_include_methods": {
        "tr": "Methods bölümünü ekle (makaleye yapıştırılabilir yöntem metni)",
        "en": "Include a Methods section (paste-ready text for your paper)",
    },
    "dash.export.methods_title": {"tr": "Yöntem metni (Materials and Methods)", "en": "Methods text"},
    "dash.export.methods_caption": {
        "tr": (
            "Seçili sonuçların kayıtlı işleme adımlarından ve kütüphane kaynaklarından kurulur; "
            "yapay zekâ kullanılmaz. Kaydedilmemiş bir değer metne hiç girmez. Makalenize "
            "yapıştırmadan önce kendi ölçüm koşullarınızı ekleyin."
        ),
        "en": (
            "Built from the selected results' recorded processing steps and library sources; "
            "no AI is involved. A value that was not recorded never appears. Add your own "
            "measurement conditions before pasting it into your paper."
        ),
    },
    "dash.export.methods_copy": {"tr": "Metni kopyala", "en": "Copy Methods text"},
    "dash.export.methods_empty": {
        "tr": "Yöntem metni için rapor sekmesinde en az bir DSC, TGA, DTA, FTIR, Raman veya XRD sonucu seçin.",
        "en": "Select at least one DSC, TGA, DTA, FTIR, Raman or XRD result in the report tab to build the Methods text.",
    },
    "dash.export.methods_error": {"tr": "Yöntem metni oluşturulamadı: {error}", "en": "Could not build the Methods text: {error}"},
    "dash.export.label_date_format": {"tr": "Tarih biçimi", "en": "Date format"},
    "dash.export.date_format_dmy": {"tr": "Gün.Ay.Yıl ({example})", "en": "Day.Month.Year ({example})"},
    "dash.export.date_format_mdy": {"tr": "Ay/Gün/Yıl ({example}), ABD", "en": "Month/Day/Year ({example}), US"},
    "dash.export.date_format_iso": {"tr": "Yıl-Ay-Gün ({example}), ISO", "en": "Year-Month-Day ({example}), ISO"},
    "dash.export.label_figure_theme": {"tr": "Rapordaki görsel teması", "en": "Figure theme in the report"},
    "dash.export.figure_theme_light": {"tr": "Açık (beyaz arka plan)", "en": "Light (white background)"},
    "dash.export.figure_theme_dark": {"tr": "Koyu", "en": "Dark"},
    "dash.export.figure_theme_fallback": {
        "tr": (
            "{count} görsel seçilen temada kayıtlı değil, kaydedildiği haliyle eklendi. "
            "Yenilemek için sonucu analiz sayfasında açıp “Rapor grafiği” düğmesine basın."
        ),
        "en": (
            "{count} figure(s) are not stored in the chosen theme and were added as captured. "
            "To refresh one, open the result on its analysis page and press “Report figure”."
        ),
    },
    "dash.export.branding_report_title_placeholder": {
        "tr": "Varsayılan başlık için boş bırakın",
        "en": "Leave empty for the default title",
    },
    "dash.export.branding_title": {"tr": "Marka", "en": "Branding"},
    "dash.export.branding_report_title": {"tr": "Rapor başlığı", "en": "Report Title"},
    "dash.export.branding_company": {"tr": "Şirket", "en": "Company"},
    "dash.export.branding_lab": {"tr": "Laboratuvar", "en": "Laboratory"},
    "dash.export.branding_analyst": {"tr": "Analist", "en": "Analyst"},
    "dash.export.branding_notes": {"tr": "Varsayılan rapor notları", "en": "Default Report Notes"},
    "dash.export.branding_logo": {"tr": "Logo (PNG/JPG)", "en": "Logo (PNG/JPG)"},
    "dash.export.branding_upload_logo": {"tr": "Logo yükle", "en": "Upload logo"},
    "dash.export.btn_save_branding": {"tr": "Markayı kaydet", "en": "Save Branding"},
    "dash.export.prereq_workspace_body": {
        "tr": "Dışa aktarmaları hazırlamadan önce veri içe aktarın ve sonuçları kaydedin.",
        "en": "No active workspace. Import data and save results before preparing exports.",
    },
    "dash.export.prereq_workspace_title": {"tr": "Çalışma alanı gerekli", "en": "Workspace required"},
    "dash.export.error_prefix": {"tr": "Hata:", "en": "Error:"},
    "dash.export.metric_datasets": {"tr": "Veri setleri", "en": "Datasets"},
    "dash.export.metric_stable": {"tr": "Kararlı analizler", "en": "Stable Analyses"},
    "dash.export.metric_preview": {"tr": "Önizleme analizleri", "en": "Preview Analyses"},
    "dash.export.metric_outputs": {"tr": "Desteklenen çıktılar", "en": "Supported Outputs"},
    "dash.export.preview_branding": {"tr": "Marka önizlemesi", "en": "Branding Preview"},
    "dash.export.preview_compare": {"tr": "Karşılaştırma alanı önizlemesi", "en": "Compare Workspace Preview"},
    "dash.export.preview_report_pkg": {"tr": "Rapor paketi", "en": "Report Package"},
    "dash.export.preview_li_report_title": {"tr": "Rapor başlığı: {value}", "en": "Report Title: {value}"},
    "dash.export.preview_li_company": {"tr": "Şirket: {value}", "en": "Company: {value}"},
    "dash.export.preview_li_lab": {"tr": "Laboratuvar: {value}", "en": "Laboratory: {value}"},
    "dash.export.preview_li_analyst": {"tr": "Analist: {value}", "en": "Analyst: {value}"},
    "dash.export.not_set": {"tr": "Ayarlanmadı", "en": "Not set"},
    "dash.export.analysis_type": {"tr": "Analiz türü: {value}", "en": "Analysis Type: {value}"},
    "dash.export.selected_runs": {"tr": "Seçili koşular: {value}", "en": "Selected Runs: {value}"},
    "dash.export.no_compare_notes": {"tr": "Henüz karşılaştırma notu yok.", "en": "No compare notes yet."},
    "dash.export.none": {"tr": "Yok", "en": "None"},
    "dash.export.na": {"tr": "Yok", "en": "N/A"},
    "dash.export.preview_default_title": {"tr": "Varsayılan", "en": "Default"},
    "dash.export.prereq_results_body": {
        "tr": "Sonuç tabloları veya raporları dışa aktarmadan önce analizleri çalıştırıp sonuçları kaydedin.",
        "en": "No normalized result records are saved yet. Run analyses and save results before exporting result tables or reports.",
    },
    "dash.export.prereq_results_title": {
        "tr": "Rapor çıktıları için sonuç gerekli",
        "en": "Results required for report outputs",
    },
    "dash.export.records_incomplete": {
        "tr": "Bazı kayıtlar eksik ve atlanacak.",
        "en": "Some saved records are incomplete and will be skipped.",
    },
    "dash.export.branding_save_fail": {"tr": "Marka kaydı başarısız: {error}", "en": "Branding save failed: {error}"},
    "dash.export.branding_save_ok": {
        "tr": "Marka güncel çalışma alanı için kaydedildi.",
        "en": "Branding updated for the current workspace.",
    },
    "dash.export.logo_current": {"tr": "Mevcut logo: {name}", "en": "Current logo: {name}"},
    "dash.export.prereq_workspace_data": {
        "tr": "Ham/içe aktarılan veriyi dışa aktarmadan önce veri setlerini yükleyin.",
        "en": "No active workspace. Load datasets before exporting raw/imported data.",
    },
    "dash.export.prereq_title_select_datasets": {
        "tr": "Veri seti seçimi gerekli",
        "en": "Dataset selection required",
    },
    "dash.export.prereq_title_select_results": {
        "tr": "Sonuç seçimi gerekli",
        "en": "Result selection required",
    },
    "dash.export.prereq_select_datasets": {
        "tr": "Ham/içe aktarılan veri dışa aktarımı için en az bir veri seti seçin.",
        "en": "Select at least one dataset for raw/imported data export.",
    },
    "dash.export.prereq_workspace_results": {
        "tr": "Sonuç tablolarını dışa aktarmadan önce analiz sonuçlarını kaydedin.",
        "en": "No active workspace. Save analysis results before exporting result tables.",
    },
    "dash.export.prereq_select_results": {
        "tr": "Sonuç dışa aktarımı için en az bir kayıtlı sonuç seçin.",
        "en": "Select at least one saved result record for result export.",
    },
    "dash.export.prereq_workspace_report": {
        "tr": "Rapor oluşturmadan önce analiz sonuçlarını kaydedin.",
        "en": "No active workspace. Save analysis results before generating reports.",
    },
    "dash.export.prereq_select_report_results": {
        "tr": "Rapor oluşturmak için en az bir kayıtlı sonuç kaydı seçin.",
        "en": "Select at least one saved result record to generate a report.",
    },
    "dash.export.data_export_fail": {"tr": "Veri dışa aktarma başarısız: {error}", "en": "Data export failed: {error}"},
    "dash.export.data_csv_ready": {"tr": "CSV hazır: {key}", "en": "CSV ready: {key}"},
    "dash.export.data_zip_ready": {"tr": "{count} CSV dosyası ZIP olarak hazırlandı.", "en": "Prepared {count} CSV files as ZIP."},
    "dash.export.data_xlsx_ready": {"tr": "Çalışma kitabı hazır: {count} veri seti.", "en": "Workbook ready: {count} dataset(s)."},
    "dash.export.result_export_fail": {"tr": "Sonuç dışa aktarma başarısız: {error}", "en": "Result export failed: {error}"},
    "dash.export.result_ready": {
        "tr": "{otype} hazır: {count} sonuç.",
        "en": "{otype} ready: {count} results.",
    },
    "dash.export.report_export_fail": {"tr": "Rapor dışa aktarma başarısız: {error}", "en": "Report export failed: {error}"},
    "dash.export.read_only_warning": {
        "tr": (
            "Bu sürüm salt okunur modda. Geçerli lisans veya deneme kurulana kadar dışa aktarma, rapor ve "
            "marka kaydı kapalıdır."
        ),
        "en": (
            "This build is currently read-only. Export, report, and branding save actions are disabled until a "
            "valid license or trial is installed."
        ),
    },
    "dash.export.read_only_action_blocked": {
        "tr": "Salt okunur modda bu işlem kullanılamaz.",
        "en": "This action is not available in read-only mode.",
    },
    "dash.export.pdf_requires_reportlab": {
        "tr": "PDF dışa aktarma için `reportlab` gerekir. Yükleyerek PDF çıktısını etkinleştirin.",
        "en": "PDF export requires `reportlab`. Install it to enable PDF output.",
    },
    "dash.export.preview_batch_summary": {"tr": "Toplu çalıştırma özeti", "en": "Batch Summary"},
    "dash.export.batch_metric_total": {"tr": "Toplam", "en": "Total"},
    "dash.export.batch_metric_saved": {"tr": "Kaydedilen", "en": "Saved"},
    "dash.export.batch_metric_blocked": {"tr": "Bloklanan", "en": "Blocked"},
    "dash.export.batch_metric_failed": {"tr": "Başarısız", "en": "Failed"},
    "dash.export.batch_filter_label": {"tr": "Toplu çalıştırma filtresi", "en": "Batch filter"},
    "dash.export.batch_filter_all": {"tr": "Tümü", "en": "All"},
    "dash.export.batch_filter_saved": {"tr": "Kaydedilen", "en": "Saved"},
    "dash.export.batch_filter_blocked": {"tr": "Bloklanan", "en": "Blocked"},
    "dash.export.batch_filter_failed": {"tr": "Başarısız", "en": "Failed"},
    "dash.export.batch_col_run": {"tr": "Koşu", "en": "Run"},
    "dash.export.batch_col_sample": {"tr": "Numune", "en": "Sample"},
    "dash.export.batch_col_template": {"tr": "Şablon", "en": "Template"},
    "dash.export.batch_col_execution": {"tr": "Çalıştırma", "en": "Execution"},
    "dash.export.batch_col_validation": {"tr": "Doğrulama", "en": "Validation"},
    "dash.export.batch_col_result_id": {"tr": "Sonuç ID", "en": "Result ID"},
    "dash.export.batch_col_error_id": {"tr": "Hata ID", "en": "Error ID"},
    "dash.export.batch_col_reason": {"tr": "Neden", "en": "Reason"},
    "dash.export.support_diagnostics_title": {"tr": "Destek tanı paketi", "en": "Support Diagnostics"},
    "dash.export.support_diagnostics_caption": {
        "tr": (
            "Bu JSON anlık görüntü hata bildirimi ve destek talepleri için son olayları, günlük yolunu ve "
            "çalışma alanı özetini içerir."
        ),
        "en": (
            "This JSON snapshot includes recent events, the diagnostics log path, and a workspace summary for bug "
            "reports and support requests."
        ),
    },
    "dash.export.btn_prepare_support_snapshot": {"tr": "Destek anlık görüntüsü hazırla", "en": "Prepare Support Snapshot"},
    "dash.export.btn_download_support_snapshot": {"tr": "Destek anlık görüntüsünü indir", "en": "Download Support Snapshot"},
    "dash.export.support_snapshot_ready": {
        "tr": "Anlık görüntü hazır. İndirmek için düğmeyi kullanın.",
        "en": "Snapshot prepared. Use the download button to save it.",
    },
    "dash.export.support_snapshot_fail": {
        "tr": "Destek anlık görüntüsü oluşturulamadı: {error}",
        "en": "Support snapshot generation failed: {error}",
    },
    # --- Dash Import (home) ---
    "dash.home.title": {"tr": "Veri içe aktarma", "en": "Data Import"},
    "dash.home.caption": {
        "tr": "Cihaz dosyanızı yükleyin, tablo yapıştırın veya bir örnekle başlayın.",
        "en": "Upload an instrument file, paste a table or start with a sample.",
    },
    "nav.explore": {"tr": "Sinyal Gezgini", "en": "Trace Explorer"},
    "dash.explore.hint": {
        "tr": "Bir eğriye veya işaretli noktaya tıklayarak A koşusunu inceleyin. Bu işlem projenizi değiştirmez.",
        "en": "Select a trace or a marked point to measure run A. Exploring samples leaves your project unchanged.",
    },
    "dash.explore.inspect": {"tr": "{name} eğrisini incele", "en": "Inspect {name}"},
    "dash.explore.title": {"tr": "{name} örneği", "en": "{name} sample"},
    "dash.explore.techniques": {"tr": "Teknikler", "en": "Techniques"},
    "dash.explore.measure": {"tr": "Bu örneği ölç", "en": "Measure this sample"},
    "dash.explore.open": {"tr": "İçe aktarımda aç", "en": "Open in Import"},
    "dash.explore.marker": {"tr": "İşaretçi {id}", "en": "Marker {id}"},
    "dash.explore.delta": {"tr": "Değişim (B − A)", "en": "Change (B − A)"},
    "dash.explore.note": {
        "tr": "İki işaretçi de aynı eğri üzerindedir. Sürükleyin veya ok tuşlarıyla birer nokta ilerleyin.",
        "en": "Both markers are on the same curve. Drag them or use the arrow keys to step through samples.",
    },
    "dash.explore.points": {"tr": "nokta", "en": "points"},
    "dash.explore.loading": {"tr": "Örnek yükleniyor…", "en": "Loading sample…"},
    "dash.explore.retry": {"tr": "Tekrar dene", "en": "Retry"},
    "dash.explore.unavailable": {
        "tr": "Örnek yüklenemedi. Tekrar denemek için eğriyi yeniden seçin.",
        "en": "Sample unavailable. Select the trace again to retry.",
    },
    "dash.explore.percent": {"tr": "pp = yüzde puan", "en": "pp = percentage points"},
    "dash.examples.title": {"tr": "Örnek veriler", "en": "Try a sample"},
    "dash.examples.axis.temperature": {"tr": "Sıcaklık (°C)", "en": "Temperature (°C)"},
    "dash.examples.axis.wavenumber": {"tr": "Dalga sayısı (cm⁻¹)", "en": "Wavenumber (cm⁻¹)"},
    "dash.examples.axis.shift": {"tr": "Raman kayması (cm⁻¹)", "en": "Raman shift (cm⁻¹)"},
    "dash.examples.axis.angle": {"tr": "2θ (°)", "en": "2θ (°)"},
    "dash.examples.signal.dsc": {"tr": "Isı akışı (mW/mg)", "en": "Heat Flow (mW/mg)"},
    "dash.examples.signal.tga": {"tr": "Kütle (%)", "en": "Mass (%)"},
    "dash.examples.signal.dta": {"tr": "ΔT (µV)", "en": "ΔT (µV)"},
    "dash.examples.signal.ftir": {"tr": "Geçirgenlik (%T)", "en": "Transmittance (%T)"},
    "dash.examples.signal.raman": {"tr": "Şiddet (a.u.)", "en": "Intensity (a.u.)"},
    "dash.examples.signal.xrd": {"tr": "Şiddet (sayım)", "en": "Intensity (counts)"},
    "dash.examples.jump": {"tr": "Örnekler", "en": "Samples"},
    "dash.examples.synthetic": {"tr": "Sentetik veri", "en": "Synthetic data"},
    "dash.examples.run": {"tr": "Koşu {run}", "en": "Run {run}"},
    "dash.examples.add": {"tr": "Projeye ekle", "en": "Add to project"},
    "dash.examples.download": {"tr": "CSV indir", "en": "Download CSV"},
    "dash.examples.compare": {"tr": "A ve B'yi karşılaştır", "en": "Compare A and B"},
    "dash.examples.dotted": {"tr": "Kesikli çizgi A koşusudur.", "en": "The dotted line shows A."},
    "dash.examples.empty": {"tr": "Bu projede henüz ölçüm yok.", "en": "No measurements in this project yet."},
    "dash.examples.dsc": {
        "tr": "A koşusunda erime piki 246 °C'de, B koşusunda 254 °C'de. Ekzotermik yön yukarıdır.",
        "en": "The melting peak shifts from 246 °C in A to 254 °C in B. Exotherms point up.",
    },
    "dash.examples.tga": {
        "tr": "B koşusunda ikinci kütle kaybı 16 °C daha geç gerçekleşir. Her iki kalıntı da %31,8'dir.",
        "en": "The second mass loss shifts 16 °C higher in B. Both runs leave 31.8% residue.",
    },
    "dash.examples.dta": {
        "tr": "452 °C'deki ekzotermik pik B koşusunda genişler. Ekzotermik yön yukarıdır.",
        "en": "The exotherm at 452 °C broadens in B. Exotherms point up.",
    },
    "dash.examples.ftir": {
        "tr": "B koşusunda 1728 cm⁻¹ bandı daha sığdır. Geçirgenlik yüzde olarak verilmiştir.",
        "en": "The band at 1728 cm⁻¹ is shallower in B. The signal is percent transmittance.",
    },
    "dash.examples.raman": {
        "tr": "B koşusunda 1352 cm⁻¹ bandının şiddeti artar, 1585 cm⁻¹ bandı değişmez.",
        "en": "The 1352 cm⁻¹ band grows in B while the 1585 cm⁻¹ band stays fixed.",
    },
    "dash.examples.xrd": {
        "tr": "En güçlü yansıma 26,64°'den 26,82°'ye kayar (2θ). Cu Kα1 ön ayarı: 1,5406 Å.",
        "en": "The strongest reflection moves from 26.64° to 26.82° 2θ. Cu Kα1 preset: 1.5406 Å.",
    },
    "dash.home.badge": {"tr": "İçe aktar", "en": "Import"},
    "dash.home.guidance_title": {"tr": "Modalite öncelikli içe aktarma", "en": "Modality-first import"},
    "dash.home.guidance_body": {
        "tr": (
            "Veriyi yüklemeden önce ölçüm tekniğini seçin. Ayrıştırıcının sütun algılama, birim doğrulama ve "
            "bilimsel tutarlılık kontrolleri için tekniğe özel kurallar kullanmasını sağlar."
        ),
        "en": (
            "Select a measurement technique before uploading data. This ensures the parser uses technique-specific "
            "rules for column detection, unit validation, and scientific credibility checks."
        ),
    },
    "dash.home.mapping_none": {"tr": "-- Yok --", "en": "-- None --"},
    "dash.home.metric_loaded_runs": {"tr": "Yüklenen koşular", "en": "Loaded Runs"},
    "dash.home.metric_type_breakdown": {"tr": "D / T / DTA / F / R / X", "en": "D / T / DTA / F / R / X"},
    "dash.home.metric_vendors": {"tr": "Üreticiler", "en": "Vendors"},
    "dash.home.step1_title": {"tr": "Teknik seçin", "en": "Choose a technique"},
    "dash.home.step1_intro": {
        "tr": "Seçiminiz, hangi sütun ve birimleri arayacağımızı belirler.",
        "en": "Your choice sets the columns and units to look for.",
    },
    "dash.home.step2_title": {"tr": "Veri yükleyin veya yapıştırın", "en": "Upload or paste data"},
    "dash.paste.title": {"tr": "Tablodan yapıştır", "en": "Paste from a spreadsheet"},
    "dash.paste.help": {
        "tr": "Sekme, virgül veya noktalı virgülle ayrılmış en az iki veri satırı yapıştırın. Birimleri başlıklara yazın. En fazla 1 MB.",
        "en": "Paste at least two rows, separated by tabs, commas or semicolons. Include units in the column headers. Up to 1 MB.",
    },
    "dash.paste.queue": {"tr": "Tabloyu kullan", "en": "Use this table"},
    "dash.paste.clear": {"tr": "Temizle", "en": "Clear"},
    "dash.paste.pending": {"tr": "Önizlenecek dosya", "en": "File to preview"},
    "dash.paste.size": {"tr": "1 MB'den büyük tabloları dosya olarak yükleyin.", "en": "Upload tables larger than 1 MB as a file."},
    "dash.paste.ragged": {
        "tr": "{line}. satırda {n} sütun olmalı. Eksik veya fazla hücreleri kontrol edin.",
        "en": "Row {line} should have {n} columns. Check for missing or extra cells.",
    },
    "dash.paste.invalid": {
        "tr": "İki sayısal sütun ve en az iki veri satırı seçin. Varsa başlıkları yalnızca ilk satıra yazın.",
        "en": "Select at least two numeric columns and two data rows. Put any headers on the first line only.",
    },
    "dash.paste.duplicate": {
        "tr": "Her sütuna farklı bir ad verin.", "en": "Give each column a distinct, nonempty name.",
    },
    "dash.mapping.pairs": {"tr": "{n} geçerli nokta", "en": "{n} valid points"},
    "dash.mapping.rising": {"tr": "Eksen artıyor.", "en": "Ascending axis."},
    "dash.mapping.falling": {"tr": "Eksen azalıyor.", "en": "Descending axis."},
    "dash.mapping.mixed": {
        "tr": "Eksen tekrarlanıyor veya yön değiştiriyor. Taramayı kontrol edin.",
        "en": "The axis repeats or changes direction. Check the scan before analysis.",
    },
    "dash.mapping.reduced": {"tr": "Yalnızca grafik seyrekleştirildi.", "en": "Only the drawing is downsampled."},
    "dash.mapping.skipped": {"tr": "{n} satır kullanılamıyor.", "en": "{n} rows cannot be used."},
    "dash.mapping.distinct": {
        "tr": "Eksen, sinyal ve zaman için farklı sütunlar seçin.", "en": "Choose separate columns for axis, signal and time.",
    },
    "dash.mapping.numeric": {
        "tr": "İki sütunda da sayı bulunan en az iki satır gerekli.", "en": "At least two rows need numbers in both selected columns.",
    },
    "dash.mapping.fixed": {
        "tr": "Bu desenin açı ve şiddet sütunları sabittir.", "en": "The angle and intensity columns are fixed for this pattern.",
    },
    "dash.mapping.tube": {"tr": "X-ışını tüpü", "en": "X-ray tube"},
    "dash.mapping.polarity": {"tr": "Sinyal yönü (DSC / DTA)", "en": "Signal polarity (DSC / DTA)"},
    "dash.mapping.exo_up": {"tr": "Ekzo yukarı: pozitif = ekzotermik", "en": "Exo up: positive = exothermic"},
    "dash.mapping.endo_up": {"tr": "Endo yukarı: pozitif = endotermik", "en": "Endo up: positive = endothermic"},
    "dash.mapping.unknown": {"tr": "Bilinmiyor: endo/ekzo etiketi yok", "en": "Unknown: withhold endo/exo labels"},
    "dash.mapping.hint": {
        "tr": "Bu oturumdaki seçiminizi kontrol edin. Üstteki grafik ham veridir. Yön içe aktarırken bir kez uygulanır.",
        "en": "Check this session's selection. The plot shows raw values. Polarity applies once at import.",
    },
    "dash.mapping.scale": {
        "tr": "Kaydedilen sıcaklık birimini doğruladım (değerler Kelvin gibi görünüyorsa °C'yi kontrol edin).",
        "en": "I verified the recorded temperature scale (check °C if the values look like Kelvin).",
    },
    "dash.home.upload_drop": {"tr": "Dosyaları buraya sürükleyin veya ", "en": "Drag and drop files here, or "},
    "dash.home.upload_browse": {"tr": "göz at", "en": "browse"},
    "dash.home.btn_back": {"tr": "Geri", "en": "Back"},
    "dash.home.btn_next_preview": {"tr": "İleri: Önizleme", "en": "Next: Preview"},
    "dash.home.btn_next_map": {"tr": "İleri: Sütun eşleme", "en": "Next: Map Columns"},
    "dash.home.btn_next_review": {"tr": "İleri: Gözden geçir", "en": "Next: Review"},
    "dash.home.btn_next_confirm": {"tr": "İleri: İçe aktarmayı onayla", "en": "Next: Confirm Import"},
    "dash.home.step3_title": {"tr": "Ham veri önizlemesi", "en": "Raw Data Preview"},
    "dash.home.step4_title": {"tr": "Sütun eşleme", "en": "Column Mapping"},
    "dash.home.step4_intro": {
        "tr": "Eksen ve sinyal sütunlarını ham eğriyle karşılaştırın. Bilinmeyen alanları boş bırakın.",
        "en": "Check the axis and signal against the raw trace. Leave unknown sample details blank.",
    },
    "dash.home.label_time_optional": {"tr": "Zaman sütunu (isteğe bağlı)", "en": "Time Column (optional)"},
    "dash.home.label_sample_name": {"tr": "Numune adı", "en": "Sample Name"},
    "dash.home.label_sample_mass": {"tr": "Numune kütlesi (mg)", "en": "Sample Mass (mg)"},
    "dash.home.label_xrd_wavelength": {"tr": "XRD dalga boyu (Å)", "en": "XRD Wavelength (Å)"},
    "dash.xrd.wavelength_preset.custom": {"tr": "Özel değer", "en": "Custom value"},
    "dash.xrd.wavelength_preset.hint": {
        "tr": "Dosyadaki dalga boyu, yoksa Cu Kα1 kullanılır. Değiştirmek için tüp seçin veya değer girin.",
        "en": "Starts with the file wavelength or Cu Kα1. Pick a tube or enter a value to override it.",
    },
    "dash.home.step5_title": {"tr": "Birim ve metadata gözden geçirmesi", "en": "Unit & Metadata Review"},
    "dash.home.step6_title": {"tr": "Doğrulama özeti", "en": "Validation Summary"},
    "dash.home.btn_confirm_import": {"tr": "İçe aktarmayı onayla", "en": "Confirm Import"},
    "dash.home.loaded_datasets_title": {"tr": "Yüklenen veri setleri", "en": "Loaded Datasets"},
    "dash.home.label_active_dataset": {"tr": "Etkin veri seti", "en": "Active Dataset"},
    "dash.home.btn_remove": {"tr": "Kaldır", "en": "Remove"},
    "dash.home.modality_selected": {"tr": "Seçildi: {modality} - {desc}", "en": "Selected: {modality} - {desc}"},
    "dash.home.upload_queued_dup": {"tr": "Dosyalar içe aktarma önizlemesi için zaten kuyrukta.", "en": "Files already queued for import preview."},
    "dash.home.upload_queued_ok": {"tr": "Önizleme için kuyruğa alındı: {files}", "en": "Queued for preview: {files}"},
    "dash.home.pending_help_empty": {
        "tr": "Önizleme, eşleme ve çalışma alanına içe aktarma için bir dosya yükleyin.",
        "en": "Upload a file to preview, map, and import into the workspace.",
    },
    "dash.home.pending_help_count": {"tr": "{count} bekleyen dosya önizleme ve içe aktarma için hazır.", "en": "{count} pending file(s) ready for preview and import."},
    "dash.home.prereq_select_file_body": {
        "tr": "Ham veriyi önizlemek için bir dosya yükleyin ve seçin.",
        "en": "Upload a file and select it to preview raw data.",
    },
    "dash.home.prereq_select_file_title": {"tr": "Dosya seçilmedi", "en": "No file selected"},
    "dash.home.error_prefix": {"tr": "Hata:", "en": "Error:"},
    "dash.home.prereq_workspace_import_body": {
        "tr": "Çalışma alanı yok. Çalışma alanı oluşturmak veya yüklemek için Proje Alanı'nı açın, ardından İçe Aktar'a dönün.",
        "en": "No active workspace. Open Project Workspace to create or load a workspace, then return to Import.",
    },
    "dash.home.prereq_workspace_import_title": {"tr": "Çalışma alanı gerekli", "en": "Workspace required"},
    "dash.home.prereq_no_datasets_body": {
        "tr": "Henüz veri seti yok. Çalışma alanını doldurmak için ölçüm dosyalarınızı yükleyin.",
        "en": "No datasets are loaded yet. Upload your measurement files to populate this workspace.",
    },
    "dash.home.prereq_no_datasets_title": {"tr": "Çalışma alanında veri seti yok", "en": "No datasets in workspace"},
    "dash.home.remove_fail": {"tr": "Kaldırma başarısız: {error}", "en": "Remove failed: {error}"},
    "dash.home.remove_ok": {"tr": "Veri seti kaldırıldı: {key}", "en": "Removed dataset: {key}"},
    "dash.home.prereq_workspace_detail_body": {
        "tr": "Çalışma alanı yok. Veri setlerini içe aktarmak için önce Proje'de çalışma alanı başlatın veya yükleyin.",
        "en": "No active workspace. Start or load a workspace in Project, then import datasets here.",
    },
    "dash.home.prereq_select_dataset_body": {
        "tr": "Metadata, önizleme ve hızlı grafik için Yüklenen Veri Setleri panelinden etkin bir veri seti seçin.",
        "en": "Select an active dataset from the Loaded Datasets panel to inspect metadata, preview, and quick plot.",
    },
    "dash.home.prereq_select_dataset_title": {"tr": "Veri seti seçin", "en": "Select a dataset"},
    "dash.home.detail_metadata": {"tr": "Metadata", "en": "Metadata"},
    "dash.home.detail_columns": {"tr": "Sütun eşlemesi", "en": "Column Mapping"},
    "dash.home.detail_preview": {"tr": "Veri önizlemesi", "en": "Data Preview"},
    "dash.home.detail_stats": {"tr": "İstatistikler", "en": "Statistics"},
    "dash.home.detail_quick_view": {"tr": "Hızlı görünüm", "en": "Quick View"},
    "dash.home.axis_column_generic": {"tr": "Eksen sütunu", "en": "Axis Column"},
    "dash.home.signal_column_generic": {"tr": "Sinyal sütunu", "en": "Signal Column"},
    "dash.home.heating_rate_label": {"tr": "Isıtma hızı (°C/dk)", "en": "Heating Rate (°C/min)"},
    "dash.home.stepper.step1_label": {"tr": "1. Teknik", "en": "1. Technique"},
    "dash.home.stepper.step1_desc": {"tr": "Ölçüm tekniğini seçin", "en": "Select measurement technique"},
    "dash.home.stepper.step2_label": {"tr": "2. Yükleme", "en": "2. Upload"},
    "dash.home.stepper.step2_desc": {"tr": "Ölçüm dosyalarınızı yükleyin", "en": "Upload your measurement files"},
    "dash.home.stepper.step3_label": {"tr": "3. Önizleme", "en": "3. Preview"},
    "dash.home.stepper.step3_desc": {"tr": "Ham veriyi ve algılanan biçimi inceleyin", "en": "Inspect raw data and detected format"},
    "dash.home.stepper.step4_label": {"tr": "4. Eşleme", "en": "4. Mapping"},
    "dash.home.stepper.step4_desc": {"tr": "Sütunları eksen/sinyal rollerine eşleyin", "en": "Map columns to axis/signal roles"},
    "dash.home.stepper.step5_label": {"tr": "5. Gözden geçirme", "en": "5. Review"},
    "dash.home.stepper.step5_desc": {"tr": "Birimleri, metadata ve uyarıları gözden geçirin", "en": "Review units, metadata, and warnings"},
    "dash.home.stepper.step6_label": {"tr": "6. Onay", "en": "6. Confirm"},
    "dash.home.stepper.step6_desc": {"tr": "Doğrula ve içe aktarmayı onayla", "en": "Validate and confirm import"},
    "dash.home.modality_axis.dsc": {"tr": "Sıcaklık sütunu", "en": "Temperature Column"},
    "dash.home.modality_axis.tga": {"tr": "Sıcaklık sütunu", "en": "Temperature Column"},
    "dash.home.modality_axis.dta": {"tr": "Sıcaklık sütunu", "en": "Temperature Column"},
    "dash.home.modality_axis.ftir": {"tr": "Dalga sayısı sütunu", "en": "Wavenumber Column"},
    "dash.home.modality_axis.raman": {"tr": "Raman kayması sütunu", "en": "Raman Shift Column"},
    "dash.home.modality_axis.xrd": {"tr": "2θ sütunu", "en": "2θ Column"},
    "dash.home.modality_signal.dsc": {"tr": "Isı akışı sütunu", "en": "Heat Flow Column"},
    "dash.home.modality_signal.tga": {"tr": "Kütle sütunu", "en": "Mass Column"},
    "dash.home.modality_signal.dta": {"tr": "ΔT sütunu", "en": "ΔT Column"},
    "dash.home.modality_signal.ftir": {"tr": "Soğurganlık/geçirgenlik sütunu", "en": "Absorbance/Transmittance Column"},
    "dash.home.modality_signal.raman": {"tr": "Şiddet sütunu", "en": "Intensity Column"},
    "dash.home.modality_signal.xrd": {"tr": "Şiddet sütunu", "en": "Intensity Column"},
    "dash.home.modality_desc.dsc": {
        "tr": "Diferansiyel tarama kalorimetrisi - Sıcaklık / Isı akışı (mW/mg)",
        "en": "Differential Scanning Calorimetry - Temperature vs Heat Flow (mW/mg)",
    },
    "dash.home.modality_desc.tga": {
        "tr": "Termogravimetrik analiz - Sıcaklık / Kütle (%/mg)",
        "en": "Thermogravimetric Analysis - Temperature vs Mass (%/mg)",
    },
    "dash.home.modality_desc.dta": {
        "tr": "Diferansiyel termal analiz - Sıcaklık / ΔT (µV)",
        "en": "Differential Thermal Analysis - Temperature vs ΔT (µV)",
    },
    "dash.home.modality_desc.ftir": {
        "tr": "Fourier dönüşümlü kızılötesi - Dalga sayısı (cm⁻¹) / Soğurganlık veya geçirgenlik",
        "en": "Fourier Transform Infrared - Wavenumber (cm⁻¹) vs Absorbance/Transmittance",
    },
    "dash.home.modality_desc.raman": {
        "tr": "Raman spektroskopisi - Raman kayması (cm⁻¹) / Şiddet",
        "en": "Raman Spectroscopy - Raman Shift (cm⁻¹) vs Intensity",
    },
    "dash.home.modality_desc.xrd": {
        "tr": "X-ışını difraksiyonu - 2θ (derece) / Şiddet (sayım)",
        "en": "X-Ray Diffraction - 2θ (degrees) vs Intensity (counts)",
    },
    "dash.home.validation_badge.pass": {"tr": "GEÇTİ", "en": "PASS"},
    "dash.home.validation_badge.pass_with_review": {"tr": "İNCELE", "en": "REVIEW"},
    "dash.home.validation_badge.warn": {"tr": "UYARI", "en": "WARN"},
    "dash.home.validation_badge.fail": {"tr": "HATA", "en": "FAIL"},
    "dash.home.validation_badge.unknown": {"tr": "BİLİNMEYEN", "en": "UNKNOWN"},
    "dash.home.validation_text.pass": {
        "tr": "Tüm kontroller geçti. İçe aktarmaya hazır.",
        "en": "All checks passed. Ready to import.",
    },
    "dash.home.validation_text.pass_with_review": {
        "tr": "Veri içe aktarılabilir ancak inceleme bayrakları var. Onaylamadan önce uyarıları inceleyin.",
        "en": "Data is importable but review flags detected. Inspect warnings before confirming.",
    },
    "dash.home.validation_text.warn": {
        "tr": "Uyarılar algılandı. Onaylamadan önce gözden geçirin.",
        "en": "Warnings detected. Review before confirming.",
    },
    "dash.home.validation_text.fail": {
        "tr": "Engelleyici sorunlar var. Geri dönüp sütun eşlemesini düzeltin.",
        "en": "Blocking issues detected. Go back and fix column mapping.",
    },
    "dash.home.label_import_status": {"tr": "İçe aktarma durumu:", "en": "Import Status:"},
    "dash.home.label_warnings_block": {"tr": "Uyarılar:", "en": "Warnings:"},
    "dash.home.label_summary": {"tr": "Özet:", "en": "Summary:"},
    "dash.home.summary_li_technique": {"tr": "Teknik: {value}", "en": "Technique: {value}"},
    "dash.home.summary_li_axis": {"tr": "Eksen sütunu: {value}", "en": "Axis column: {value}"},
    "dash.home.summary_li_signal": {"tr": "Sinyal sütunu: {value}", "en": "Signal column: {value}"},
    "dash.home.summary_li_confidence": {"tr": "Güven: {value}", "en": "Confidence: {value}"},
    "dash.home.review_th_role": {"tr": "Rol", "en": "Role"},
    "dash.home.review_th_column": {"tr": "Sütun", "en": "Column"},
    "dash.home.review_td_axis": {"tr": "Eksen", "en": "Axis"},
    "dash.home.review_td_signal": {"tr": "Sinyal", "en": "Signal"},
    "dash.home.review_td_time": {"tr": "Zaman", "en": "Time"},
    "dash.home.meta_th_field": {"tr": "Alan", "en": "Field"},
    "dash.home.meta_th_value": {"tr": "Değer", "en": "Value"},
    "dash.home.meta_modality": {"tr": "Modalite", "en": "Modality"},
    "dash.home.meta_sample_name": {"tr": "Numune adı", "en": "Sample Name"},
    "dash.home.meta_sample_mass": {"tr": "Numune kütlesi", "en": "Sample Mass"},
    "dash.home.meta_heating_rate": {"tr": "Isıtma hızı", "en": "Heating Rate"},
    "dash.home.meta_wavelength": {"tr": "Dalga boyu", "en": "Wavelength"},
    "dash.home.meta_unknown": {"tr": "Bilinmiyor", "en": "Unknown"},
    "dash.home.meta_not_set": {"tr": "Ayarlanmadı", "en": "Not set"},
    "dash.home.meta_mass_fmt": {"tr": "{value} mg", "en": "{value} mg"},
    "dash.home.meta_rate_fmt": {"tr": "{value} °C/dk", "en": "{value} °C/min"},
    "dash.home.meta_wavelength_fmt": {"tr": "{value} Å", "en": "{value} Å"},
    "dash.home.label_unit_review": {"tr": "Birim gözden geçirmesi:", "en": "Unit Review:"},
    "dash.home.label_metadata_summary": {"tr": "Metadata özeti:", "en": "Metadata Summary:"},
    "dash.home.label_warnings_flags": {"tr": "Uyarılar ve bayraklar:", "en": "Warnings & Flags:"},
    "dash.home.no_warnings": {"tr": "Uyarı algılanmadı.", "en": "No warnings detected."},
    "dash.home.confidence_badge": {"tr": "Güven: {value}", "en": "Confidence: {value}"},
    "dash.home.preview_failed": {"tr": "Önizleme başarısız: {error}", "en": "Preview failed: {error}"},
    "dash.home.preview_status": {
        "tr": "Önizleme hazır: {file} | satır={rows} | algılanan tür={dtype} | güven={conf}",
        "en": "Preview ready: {file} | rows={rows} | detected type={dtype} | confidence={conf}",
    },
    "dash.home.preview_warnings_suffix": {"tr": " | {n} uyarı", "en": " | {n} warning(s)"},
    "dash.home.prereq_no_review_data_body": {
        "tr": "Gözden geçirme verisi yok.",
        "en": "No review data available.",
    },
    "dash.home.title_no_data": {"tr": "Veri yok", "en": "No data"},
    "dash.home.prereq_no_preview_for_review_body": {
        "tr": "Önizleme verisi yok. Geri dönüp bir dosya yükleyin.",
        "en": "No preview data available. Go back and upload a file.",
    },
    "dash.home.prereq_preview_required_title": {"tr": "Önizleme gerekli", "en": "Preview required"},
    "dash.home.prereq_preview_required_body": {
        "tr": "İçe aktarmadan önce bekleyen bir dosya seçerek önizleme oluşturun.",
        "en": "Select a pending file to build a preview before importing.",
    },
    "dash.home.import_axis_signal_required": {
        "tr": "Eksen ve sinyal sütunları zorunludur.",
        "en": "Axis and signal columns are required.",
    },
    "dash.home.import_mapping_stale": {
        "tr": "Sütun eşlemesi güncel değil. Dosyayı yeniden seçip eksen ve sinyal sütunlarını yeniden eşleyin.",
        "en": "Column mapping is stale. Select the file again, then re-map axis and signal columns.",
    },
    "dash.home.import_failed": {"tr": "İçe aktarma başarısız: {error}", "en": "Import failed: {error}"},
    "dash.home.import_hint_wavenumber": {
        "tr": " İpucu: eksen aralığı dalga sayısı verisine benziyor — FTIR veya RAMAN seçmeyi deneyin.",
        "en": " Hint: the axis range looks like wavenumber data -- try selecting FTIR or RAMAN.",
    },
    "dash.home.import_hint_monotonic": {
        "tr": " İpucu: eksen monoton değil — sütun eşlemesini kontrol edin veya spektral veri için FTIR/RAMAN deneyin.",
        "en": " Hint: the axis is not monotonic -- check column mapping or try FTIR/RAMAN for spectral data.",
    },
    "dash.home.import_success": {
        "tr": "İçe aktarıldı: {name} ({dtype}).",
        "en": "Imported: {name} ({dtype}).",
    },
    "dash.home.import_success_next": {
        "tr": "Sıradaki adım: bu tekniğin analiz sayfasında analizi çalıştırın.",
        "en": "Next step: run the analysis on this technique's analysis page.",
    },
    "dash.home.import_warnings_more": {
        "tr": "…ve {n} uyarı daha",
        "en": "…and {n} more warning(s)",
    },
    "dash.home.sheet_label": {"tr": "Çalışma sayfası", "en": "Worksheet"},
    # --- Dash analysis (shared + modality) ---
    "dash.analysis.badge": {"tr": "Analiz", "en": "Analysis"},
    "dash.analysis.result_summary": {"tr": "Sonuç özeti", "en": "Result Summary"},
    "dash.analysis.dataset_selection_title": {"tr": "Veri seti seçimi", "en": "Dataset Selection"},
    "dash.analysis.workflow_template_title": {"tr": "İş akışı şablonu", "en": "Workflow Template"},
    "dash.analysis.execute_title": {"tr": "Çalıştır", "en": "Execute"},
    "dash.analysis.unit_mode_title": {"tr": "Birim modu", "en": "Unit Mode"},
    "dash.analysis.workspace_inactive": {
        "tr": "Etkin çalışma alanı yok. Önce bir çalışma alanı oluşturun.",
        "en": "No workspace active. Create one first.",
    },
    "dash.analysis.error_loading_datasets": {"tr": "Veri setleri yüklenemedi: {error}", "en": "Error loading datasets: {error}"},
    "dash.analysis.error_loading_result": {"tr": "Sonuç yüklenemedi: {error}", "en": "Error loading result: {error}"},
    "dash.analysis.analysis_failed": {"tr": "Analiz başarısız: {error}", "en": "Analysis failed: {error}"},
    "dash.analysis.thermal_progress": {"tr": "Eğri işleniyor ve sonuç kaydediliyor…", "en": "Processing the curve and saving the result…"},
    "dash.analysis.run_in_progress": {
        "tr": "Analiz çalışıyor. Kütüphane eşleştirmesi biraz sürebilir…",
        "en": "Analysis running. Library matching can take a while…",
    },
    "dash.analysis.run_timed_out": {
        "tr": "Analiz başarısız: sunucu {seconds} saniye içinde yanıt vermedi. Lütfen tekrar deneyin.",
        "en": "Analysis failed: the server did not respond within {seconds} seconds. Please try again.",
    },
    "dash.analysis.run_unreachable": {
        "tr": "Analiz başarısız: sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.",
        "en": "Analysis failed: the server could not be reached. Check your connection and try again.",
    },
    "dash.analysis.no_eligible_prefix": {
        "tr": "Uygun veri seti bulunamadı ({types}). {empty}",
        "en": "No eligible datasets found ({types}). {empty}",
    },
    "dash.analysis.sample": {"tr": "Sentetik {technique} örneği", "en": "Synthetic {technique} example"},
    "dash.analysis.import": {"tr": "Veri içe aktar", "en": "Import data"},
    "dash.analysis.imported_signal": {"tr": "İçe aktarılan sinyal", "en": "Imported signal"},
    "dash.analysis.before_run": {
        "tr": "İşleme ayarlarını kontrol edin. Analizi Çalıştır sekmesinden başlatabilirsiniz.",
        "en": "Review the processing settings, then start the analysis from the Run tab.",
    },
    "dash.analysis.open_run": {"tr": "Çalıştır sekmesine git", "en": "Open Run tab"},
    "dash.analysis.jump.title": {"tr": "Sonuç bölümleri", "en": "Result sections"},
    "dash.analysis.jump.quality": {"tr": "Kalite", "en": "Quality"},
    "dash.analysis.jump.figure": {"tr": "Grafik", "en": "Figure"},
    "dash.analysis.jump.table": {"tr": "Tablo", "en": "Table"},
    "dash.analysis.jump.method": {"tr": "Yöntem", "en": "Method"},
    "dash.analysis.saved_view": {
        "tr": "Son kaydedilen sonuç. Ayar değişiklikleri bir sonraki analizde uygulanır.",
        "en": "Last saved result. Changes to settings apply to the next run.",
    },
    "dash.analysis.eligible_count": {
        "tr": "{eligible}/{total} veri seti uygun (türler: {types}).",
        "en": "{eligible} of {total} datasets are eligible (types: {types}).",
    },
    "dash.analysis.interpret_saved": {
        "tr": "Analiz kaydedildi (sonuç: {rid}). Doğrulama: {vstatus}, uyarılar: {warnings}.",
        "en": "Analysis saved (result: {rid}). Validation: {vstatus}, warnings: {warnings}.",
    },
    "dash.analysis.interpret_blocked": {"tr": "Analiz engellendi: {reason}", "en": "Analysis blocked: {reason}"},
    "dash.analysis.interpret_failed": {"tr": "Analiz başarısız: {reason}", "en": "Analysis failed: {reason}"},
    "dash.analysis.processing_title": {"tr": "İşleme ayrıntıları", "en": "Processing Details"},
    "dash.method.download": {"tr": "Tarifi indir (JSON)", "en": "Download recipe (JSON)"},
    "dash.check.run": {"tr": "Tarifi doğrula", "en": "Verify recipe"},
    "dash.check.hint": {
        "tr": "Kayıtlı yöntemi projeyi değiştirmeden ve bulut sorgusu yapmadan yeniden çalıştırır.",
        "en": "Reruns the saved method without changing your project or querying the cloud.",
    },
    "dash.check.busy": {"tr": "Ölçümler yeniden hesaplanıyor…", "en": "Recomputing measurements…"},
    "dash.check.download": {"tr": "Doğrulama raporunu indir (JSON)", "en": "Download verification (JSON)"},
    "dash.check.exact": {"tr": "Eğriler ve olaylar birebir eşleşiyor", "en": "Curves and events match exactly"},
    "dash.check.different": {"tr": "Kayıtlı ölçümler farklı", "en": "The saved measurements differ"},
    "dash.check.method_changed": {
        "tr": "Tarif, kayıtlı analizde kullanılan yöntemden farklı",
        "en": "The recipe differs from the method used for this run",
    },
    "dash.check.method_values": {"tr": "Analiz: {saved} · Tarif: {recipe}", "en": "Run: {saved} · Recipe: {recipe}"},
    "dash.check.missing_setting": {"tr": "Belirtilmemiş", "en": "Not specified"},
    "dash.check.field.workflow_template_version": {"tr": "Şablon sürümü", "en": "Template version"},
    "dash.check.field.window_length": {"tr": "Pencere (nokta)", "en": "Window (points)"},
    "dash.check.field.sigma_celsius": {"tr": "σ (°C)", "en": "σ (°C)"},
    "dash.check.field.sigma": {"tr": "σ (nokta)", "en": "σ (points)"},
    "dash.check.field.event_rows": {"tr": "Olay tablosu", "en": "Event table"},
    "dash.check.field.working_curves": {"tr": "Bu analizin eğrileri", "en": "Curves from this run"},
    "dash.check.field.dtg": {"tr": "Birinci türev", "en": "First derivative"},
    "dash.check.field.normalized": {"tr": "Normalize edilmiş sinyal", "en": "Normalized signal"},
    "dash.check.unavailable": {
        "tr": "Bu çalışmanın tüm ölçümleri doğrulanamadı",
        "en": "Some measurements could not be verified for this run",
    },
    "dash.check.positions": {"tr": "Nokta", "en": "Positions"},
    "dash.check.curves": {"tr": "Eğri", "en": "Curves"},
    "dash.check.peaks": {"tr": "Tepe", "en": "Peaks"},
    "dash.check.steps": {"tr": "Kütle kaybı adımı", "en": "Mass-loss steps"},
    "dash.check.axis": {"tr": "Girdi ekseni", "en": "Input axis"},
    "dash.check.signal": {"tr": "Girdi sinyali", "en": "Input signal"},
    "dash.check.diffraction_axis": {"tr": "Kırınım ekseni", "en": "Diffraction axis"},
    "dash.check.was_now": {"tr": "Kayıtlı: {before} · Şimdi: {now}", "en": "Saved: {before} · Now: {now}"},
    "dash.check.first_difference": {"tr": "İlk fark: {index}. nokta", "en": "First difference at position {index}"},
    "dash.check.changed": {"tr": "Değişti", "en": "Changed"},
    "dash.check.unavailable_fields": {"tr": "Karşılaştırılamayan alanlar: {names}", "en": "Not compared: {names}"},
    "dash.check.input_changed": {
        "tr": "Veri, tarifteki ölçümlerle eşleşmiyor. Doğrulama için özgün veriyi geri yükleyin.",
        "en": "The data no longer matches the recipe. Restore the original measurement to verify it.",
    },
    "dash.check.invalid": {
        "tr": "Kayıtlı yöntem bu veriyle çalıştırılamadı. Tarifi ve özgün veriyi kontrol edin.",
        "en": "The saved method could not run on this input. Check the recipe and the original data.",
    },
    "dash.check.refresh": {
        "tr": "Kayıtlı sonuç değişti. Sayfayı yenileyip tekrar deneyin.",
        "en": "The saved result changed. Reload the page and try again.",
    },
    "dash.check.failed": {
        "tr": "Doğrulama tamamlanamadı. Lütfen tekrar deneyin.",
        "en": "Verification could not finish. Please try again.",
    },
    "dash.check.recorded_library": {"tr": "Kayıtlı arama: {name}", "en": "Recorded search: {name}"},
    "dash.check.local_library": {"tr": "Yerel doğrulama: {name}", "en": "Local check: {name}"},
    "dash.check.rank_hint": {
        "tr": "Eğriler aynı olsa bile farklı bir kütüphane aday sıralamasını değiştirebilir.",
        "en": "A different catalog can change the candidate ranking even when the curves match.",
    },
    "dash.check.ranking_changed": {
        "tr": "Yerel aramada adaylar, puanlar veya eşleşme kararı farklı çıktı. Doğrulama, kayıtlı sonuçları değiştirmedi.",
        "en": "The local search returned different candidates, scores or a different match decision. It did not overwrite your results.",
    },
    "dash.check.ranking_same": {
        "tr": "Aday sıralaması, puanlar ve eşleşme kararı aynı.",
        "en": "Candidate order, scores and match decision agree.",
    },
    "dash.check.ranking_missing": {
        "tr": "Aramalardan en az birinde sıralı aday yok. Sıralamalar karşılaştırılamadı.",
        "en": "At least one search returned no ranked candidates. Rankings could not be compared.",
    },
    "dash.check.library.cloud_search": {"tr": "Bulut araması", "en": "Cloud search"},
    "dash.check.library.cloud_full_access": {"tr": "tam erişim", "en": "full access"},
    "dash.check.library.limited_cached_fallback": {"tr": "sınırlı erişim", "en": "limited access"},
    "dash.check.library.limited_fallback_cache": {"tr": "Yerel önbellek", "en": "Local cache"},
    "dash.check.library.demo_seed_reference_library": {"tr": "Örnek referanslar", "en": "Demo references"},
    "dash.check.library.dataset_embedded": {"tr": "Veriye gömülü referanslar", "en": "Embedded references"},
    "dash.check.library.unavailable": {"tr": "Kütüphane kullanılamıyor", "en": "Library unavailable"},
    "dash.check.library.not_configured": {"tr": "katalog yapılandırılmamış", "en": "no catalog configured"},
    "dash.check.library.unknown": {"tr": "Kaynak kaydedilmemiş", "en": "Source not recorded"},
    "dash.method.recorded": {"tr": "Tüm işleme parametrelerini göster", "en": "View all processing parameters"},
    "dash.method.count": {"tr": "{n} parametre", "en": "Settings: {n}"},
    "dash.method.disabled": {"tr": "Kapalı", "en": "Disabled"},
    "dash.method.requested": {"tr": "İstendi", "en": "Requested"},
    "dash.method.not_applied": {"tr": "Uygulanmadı", "en": "Not applied"},
    "dash.method.smoothing": {"tr": "Yumuşatma", "en": "Smoothing"},
    "dash.method.baseline": {"tr": "Taban çizgisi", "en": "Baseline"},
    "dash.method.normalization": {"tr": "Normalizasyon", "en": "Normalization"},
    "dash.method.axis_normalization": {"tr": "Eksen normalizasyonu", "en": "Axis normalization"},
    "dash.method.axis_conversion": {"tr": "Eksen dönüşümü", "en": "Axis conversion"},
    "dash.method.signal_conversion": {"tr": "Sinyal dönüşümü", "en": "Signal conversion"},
    "dash.method.peak_detection": {"tr": "Tepe algılama", "en": "Peak detection"},
    "dash.method.glass_transition": {"tr": "Cam geçişi", "en": "Glass transition"},
    "dash.method.step_detection": {"tr": "Adım algılama", "en": "Step detection"},
    "dash.method.residual_mass": {"tr": "Kalıntı kütle", "en": "Residual mass"},
    "dash.method.dtg_per_min": {"tr": "DTG (%/dk)", "en": "DTG (%/min)"},
    "dash.method.similarity_matching": {"tr": "Benzerlik eşlemesi", "en": "Similarity matching"},
    "dash.method.region_integration": {"tr": "Bölge entegrasyonu", "en": "Region integration"},
    "dash.method.integration": {"tr": "Entegrasyon", "en": "Integration"},
    "dash.method.scherrer": {"tr": "Scherrer", "en": "Scherrer"},
    "dash.method.prominence": {"tr": "Belirginlik: {value}", "en": "Prominence: {value}"},
    "dash.method.window": {"tr": "{method}, {n} nokta", "en": "{method}, {n} points"},
    "dash.method.sigma": {"tr": "{method}, σ = {n} nokta", "en": "{method}, σ = {n} points"},
    "dash.method.savgol": {"tr": "Savitzky–Golay", "en": "Savitzky–Golay"},
    "dash.method.moving_average": {"tr": "Hareketli ortalama", "en": "Moving average"},
    "dash.method.gaussian": {"tr": "Gauss", "en": "Gaussian"},
    "dash.method.std_distribution": {"tr": "Standart sapma dağılımı", "en": "Standard deviation distribution"},
    "dash.method.rolling_minimum": {"tr": "Hareketli minimum", "en": "Rolling minimum"},
    "dash.method.linear": {"tr": "Doğrusal", "en": "Linear"},
    "dash.method.vector": {"tr": "Vektör", "en": "Vector"},
    "dash.method.asls": {"tr": "AsLS", "en": "AsLS"},
    "dash.method.snv": {"tr": "SNV", "en": "SNV"},
    "dash.method.cosine": {"tr": "Kosinüs", "en": "Cosine"},
    "dash.method.step": {"tr": "Basamak", "en": "Step"},
    "dash.method.dtg_peaks": {"tr": "DTG tepeleri", "en": "DTG peaks"},
    "dash.method.scipy_find_peaks": {"tr": "SciPy find_peaks", "en": "SciPy find_peaks"},
    "dash.method.both": {"tr": "Her iki yön", "en": "Both directions"},
    "dash.method.endothermic": {"tr": "Endotermik", "en": "Endothermic"},
    "dash.method.exothermic": {"tr": "Ekzotermik", "en": "Exothermic"},
    "dash.analysis.processing_workflow": {"tr": "İş akışı: {label} (v{version})", "en": "Workflow: {label} (v{version})"},
    "dash.analysis.processing_smoothing": {"tr": "Yumuşatma: {detail}", "en": "Smoothing: {detail}"},
    "dash.analysis.empty_run_result": {
        "tr": "Sonuçları burada görmek için bir analiz çalıştırın.",
        "en": "Run an analysis to see results here.",
    },
    "dash.analysis.empty_figure": {"tr": "Grafik için veri yok.", "en": "No data available for plotting."},
    "dash.analysis.na": {"tr": "Yok", "en": "N/A"},
    "dash.analysis.metric.peaks": {"tr": "Tepe", "en": "Peaks"},
    "dash.analysis.metric.glass_transitions": {"tr": "Cam geçişleri", "en": "Glass Transitions"},
    "dash.analysis.metric.template": {"tr": "Şablon", "en": "Template"},
    "dash.analysis.metric.sample": {"tr": "Numune", "en": "Sample"},
    "dash.analysis.metric.steps": {"tr": "Adımlar", "en": "Steps"},
    "dash.analysis.metric.total_mass_loss": {"tr": "Toplam kütle kaybı", "en": "Total Mass Loss"},
    "dash.analysis.metric.residue": {"tr": "Kalıntı", "en": "Residue"},
    "dash.analysis.metric.tga_unit_mode": {"tr": "Birim modu", "en": "Unit mode"},
    "dash.analysis.metric.validation_status": {"tr": "Doğrulama", "en": "Validation"},
    "dash.analysis.metric.matches": {"tr": "Eşleşmeler", "en": "Matches"},
    "dash.analysis.metric.events": {"tr": "Olaylar", "en": "Events"},
    "dash.analysis.metric.candidates": {"tr": "Adaylar", "en": "Candidates"},
    "dash.analysis.metric.exothermic": {"tr": "Ekzotermik", "en": "Exothermic"},
    "dash.analysis.metric.endothermic": {"tr": "Endotermik", "en": "Endothermic"},
    "dash.analysis.metric.match_status": {"tr": "Eşleşme durumu", "en": "Match Status"},
    "dash.analysis.metric.top_score": {"tr": "En yüksek skor", "en": "Top Score"},
    "dash.analysis.metric.top_candidate_score": {"tr": "En iyi aday skoru", "en": "Top Candidate Score"},
    "dash.analysis.metric.detected_peaks": {"tr": "Algılanan tepeler", "en": "Detected Peaks"},
    "dash.analysis.match_status.not_run": {
        "tr": "Faz eşleştirme atlandı: referans kütüphanesi yok",
        "en": "Phase matching skipped: no reference library",
    },
    "dash.analysis.match_status.no_match": {"tr": "Eşleşme yok", "en": "No Match"},
    "dash.analysis.match_status.inconclusive": {"tr": "Kimlik doğrulanamadı", "en": "Identity Unconfirmed"},
    "dash.analysis.spectral.top_candidate.title": {"tr": "En İyi Aday — Kimlik Doğrulanamadı", "en": "Best Candidate — Identity Unconfirmed"},
    "dash.analysis.match_status.library_unavailable": {
        "tr": "Kütüphane eşlemesi kullanılamıyor",
        "en": "Library matching unavailable",
    },
    "dash.analysis.match_status.spectral_library_skipped": {
        "tr": "Kütüphane eşlemesi atlandı: referans kütüphanesi yok",
        "en": "Library matching skipped: no reference library",
    },
    "dash.analysis.match_status.partial_match": {"tr": "Kısmi eşleşme", "en": "Partial Match"},
    "dash.analysis.match_status.matched": {"tr": "Eşleşti", "en": "Matched"},
    "dash.analysis.match_status.high_confidence": {"tr": "Yüksek güven", "en": "High Confidence"},
    "dash.analysis.confidence.high_confidence": {"tr": "Yüksek güven", "en": "High Confidence"},
    "dash.analysis.confidence.moderate_confidence": {"tr": "Orta güven", "en": "Moderate Confidence"},
    "dash.analysis.confidence.low_confidence": {"tr": "Düşük güven", "en": "Low Confidence"},
    "dash.analysis.confidence.no_match": {"tr": "Eşleşme yok", "en": "No Match"},
    # FTIR/Raman bands are similarity-score thresholds, not calibrated confidence.
    "dash.analysis.similarity_band.high": {"tr": "Yüksek benzerlik", "en": "High Similarity"},
    "dash.analysis.similarity_band.medium": {"tr": "Orta benzerlik", "en": "Medium Similarity"},
    "dash.analysis.similarity_band.low": {"tr": "Düşük benzerlik", "en": "Low Similarity"},
    "dash.analysis.similarity_band.no_match": {"tr": "Eşleşme yok", "en": "No Match"},
    "dash.analysis.similarity_band.column": {"tr": "Benzerlik bandı", "en": "Similarity band"},
    "dash.analysis.section.key_thermal_events": {"tr": "Önemli termal olaylar", "en": "Key Thermal Events"},
    "dash.analysis.section.all_event_details": {"tr": "Tüm olay ayrıntıları", "en": "All Event Details"},
    "dash.analysis.section.match_data_table": {"tr": "Eşleşme veri tablosu", "en": "Match Data Table"},
    "dash.analysis.section.candidate_matches": {"tr": "Aday eşleşmeleri", "en": "Candidate Matches"},
    "dash.analysis.section.candidate_evidence_table": {"tr": "Aday kanıt tablosu", "en": "Candidate Evidence Table"},
    "dash.analysis.state.no_thermal_events": {"tr": "Termal olay algılanmadı.", "en": "No thermal events detected."},
    "dash.analysis.state.no_event_data": {"tr": "Olay verisi yok.", "en": "No event data."},
    "dash.analysis.state.no_library_matches": {"tr": "Kütüphane eşleşmesi bulunamadı.", "en": "No library matches found."},
    "dash.analysis.state.no_match_data": {"tr": "Eşleşme verisi yok.", "en": "No match data."},
    "dash.analysis.state.no_candidate_matches": {"tr": "Aday eşleşmesi döndürülmedi.", "en": "No candidate matches were returned."},
    "dash.analysis.state.no_processed_signal_plot": {
        "tr": "Grafik için işlenmiş sinyal yok.",
        "en": "No processed signal is available for plotting.",
    },
    "dash.analysis.dta.events_cards_intro": {
        "tr": "{shown} olay kartı gösteriliyor (en güçlü imzalar). Aşağıdaki tam tablo tüm {total} olayı listeler.",
        "en": "Showing {shown} event card(s) with the strongest resolved signatures. The full event table below keeps all {total} event(s).",
    },
    "dash.analysis.dta.show_more_events": {"tr": "{n} ek olay göster", "en": "Show {n} additional event(s)"},
    "dash.analysis.dta.baseline": {"tr": "Taban çizgisi: {detail}", "en": "Baseline: {detail}"},
    "dash.analysis.dta.peak_detection": {"tr": "Tepe algılama: {detail}", "en": "Peak Detection: {detail}"},
    "dash.analysis.dta.sign_convention": {"tr": "İşaret anlaşması: {detail}", "en": "Sign Convention: {detail}"},
    "dash.analysis.dta.no_plot_signal": {
        "tr": "Grafik için işlenmiş DTA sinyali yok.",
        "en": "No processed DTA signal is available for plotting.",
    },
    "dash.analysis.dta.direction.unknown": {"tr": "Bilinmeyen", "en": "Unknown"},
    "dash.analysis.figure.title_dta": {"tr": "DTA — {name}", "en": "DTA - {name}"},
    "dash.analysis.figure.axis_delta_t": {"tr": "Delta-T (a.b.)", "en": "Delta-T (a.u.)"},
    "dash.analysis.figure.legend_dtg": {"tr": "DTG (dm/dT)", "en": "DTG (dm/dT)"},
    "dash.analysis.figure.step_mid": {"tr": "Adım orta {v} C", "en": "Step mid {v} C"},
    "dash.analysis.figure.title_ftir_main": {"tr": "FTIR sorgu spektrumu", "en": "FTIR Query Spectrum"},
    "dash.analysis.figure.title_raman_main": {"tr": "Raman sorgu spektrumu", "en": "RAMAN Query Spectrum"},
    "dash.analysis.figure.title_xrd_main": {"tr": "XRD birincil difraktogram", "en": "XRD Primary Diffractogram"},
    "dash.analysis.figure.axis_wavenumber": {"tr": "Dalga sayısı (cm⁻¹)", "en": "Wavenumber (cm^-1)"},
    "dash.analysis.figure.axis_raman_shift": {"tr": "Raman kayması (cm⁻¹)", "en": "Raman Shift (cm^-1)"},
    "dash.analysis.figure.axis_signal_au": {"tr": "Sinyal (a.b.)", "en": "Signal (a.u.)"},
    "dash.analysis.figure.axis_intensity_au": {"tr": "Yoğunluk (a.b.)", "en": "Intensity (a.u.)"},
    "dash.analysis.figure.axis_two_theta": {"tr": "2θ (°)", "en": "2theta (deg)"},
    "dash.analysis.figure.axis_x_generic": {"tr": "X ekseni ({role})", "en": "X axis ({role})"},
    "dash.analysis.spectral_plot.card_title": {"tr": "Grafik Ayarları", "en": "Plot Settings"},
    "dash.analysis.spectral_plot.card_hint": {
        "tr": "Spektrum görünümünü ve dışa aktarma ölçeğini ayarlayın.",
        "en": "Tune spectrum display and export scale.",
    },
    "dash.analysis.spectral_plot.legend": {"tr": "Lejant", "en": "Legend"},
    "dash.analysis.spectral_plot.legend_auto": {"tr": "Otomatik", "en": "Auto"},
    "dash.analysis.spectral_plot.legend_external_right": {"tr": "Sağ dışta", "en": "External Right"},
    "dash.analysis.spectral_plot.legend_compact": {"tr": "Kompakt", "en": "Compact"},
    "dash.analysis.spectral_plot.legend_hidden": {"tr": "Gizli", "en": "Hidden"},
    "dash.analysis.spectral_plot.compact": {"tr": "Kompakt görünüm", "en": "Compact layout"},
    "dash.analysis.spectral_plot.show_grid": {"tr": "Izgarayı göster", "en": "Show grid"},
    "dash.analysis.spectral_plot.show_spikes": {"tr": "İmleç çizgilerini göster", "en": "Show crosshair spikes"},
    "dash.analysis.spectral_plot.reverse_x_axis": {"tr": "X eksenini ters çevir", "en": "Reverse x-axis"},
    "dash.analysis.spectral_plot.export_scale": {"tr": "Dışa aktarma ölçeği", "en": "Export scale"},
    "dash.analysis.spectral_plot.line_width": {"tr": "Çizgi kalınlığı", "en": "Line width"},
    "dash.analysis.spectral_plot.marker_size": {"tr": "İşaretçi boyutu", "en": "Marker size"},
    "dash.analysis.spectral_plot.show_raw": {"tr": "Ham izi göster", "en": "Show raw trace"},
    "dash.analysis.spectral_plot.show_smoothed": {"tr": "Yumuşatılmış izi göster", "en": "Show smoothed trace"},
    "dash.analysis.spectral_plot.show_corrected": {"tr": "Düzeltilmiş izi göster", "en": "Show corrected trace"},
    "dash.analysis.spectral_plot.show_normalized": {"tr": "Normalize izi göster", "en": "Show normalized trace"},
    "dash.analysis.spectral_plot.show_peaks": {"tr": "Pik işaretçilerini göster", "en": "Show peak markers"},
    "dash.analysis.spectral_plot.x_lock": {"tr": "X aralığını sabitle", "en": "Lock X range"},
    "dash.analysis.spectral_plot.y_lock": {"tr": "Y aralığını sabitle", "en": "Lock Y range"},
    "dash.analysis.spectral_plot.x_min": {"tr": "X minimum", "en": "X min"},
    "dash.analysis.spectral_plot.x_max": {"tr": "X maksimum", "en": "X max"},
    "dash.analysis.spectral_plot.y_min": {"tr": "Y minimum", "en": "Y min"},
    "dash.analysis.spectral_plot.y_max": {"tr": "Y maksimum", "en": "Y max"},
    "dash.analysis.figure.legend_estimated_baseline": {"tr": "Tahmini taban çizgisi", "en": "Estimated Baseline"},
    "dash.analysis.figure.legend_imported_spectrum": {"tr": "İçe aktarılan spektrum", "en": "Imported Spectrum"},
    "dash.analysis.figure.legend_smoothed_spectrum": {"tr": "Yumuşatılmış spektrum", "en": "Smoothed Spectrum"},
    "dash.analysis.figure.legend_query_spectrum": {"tr": "Sorgu spektrumu", "en": "Query Spectrum"},
    "dash.analysis.figure.legend_raw_diffractogram": {"tr": "Ham difraktogram", "en": "Raw Diffractogram"},
    "dash.analysis.figure.legend_smoothed_diffractogram": {"tr": "Yumuşatılmış difraktogram", "en": "Smoothed Diffractogram"},
    "dash.analysis.figure.legend_corrected_diffractogram": {"tr": "Düzeltilmiş difraktogram", "en": "Corrected Diffractogram"},
    "dash.analysis.figure.legend_dta_primary_corrected": {"tr": "Düzeltilmiş sinyal", "en": "Corrected Signal"},
    "dash.analysis.figure.legend_dta_primary_smoothed": {"tr": "Yumuşatılmış sinyal", "en": "Smoothed Signal"},
    "dash.analysis.figure.legend_dta_primary_raw": {"tr": "Ham sinyal", "en": "Raw Signal"},
    "dash.analysis.figure.btn_snapshot": {"tr": "Anlık görüntü", "en": "Snapshot"},
    "dash.analysis.figure.btn_report": {"tr": "Rapor grafiği", "en": "Report figure"},
    "dash.analysis.figure.snapshot_ok": {"tr": "Anlık görüntü kaydedildi: {figure_key}", "en": "Snapshot saved: {figure_key}"},
    "dash.analysis.figure.report_ok": {"tr": "Rapor grafiği güncellendi: {figure_key}", "en": "Report figure updated: {figure_key}"},
    "dash.analysis.figure.artifact_skip": {"tr": "Şekil kaydı atlandı: {reason}", "en": "Figure not saved: {reason}"},
    "dash.analysis.figure.artifact_error": {"tr": "Şekil kaydı başarısız: {reason}", "en": "Could not save figure: {reason}"},
    "dash.analysis.figure.artifacts_none": {"tr": "Bu sonuç için henüz kayıtlı şekil yok", "en": "No saved figures for this result yet"},
    "dash.analysis.figure.artifacts_title": {"tr": "Kayıtlı şekiller", "en": "Saved figures"},
    "dash.analysis.figure.artifacts_primary": {"tr": "Rapor grafiği: {label}", "en": "Report figure: {label}"},
    "dash.analysis.figure.artifacts_primary_none": {"tr": "Rapor grafiği henüz kaydedilmedi", "en": "No report figure saved yet"},
    "dash.analysis.figure.artifacts_details_summary": {
        "tr": "Kayıtlı şekiller ve rapor durumu",
        "en": "Saved figures and report status",
    },
    "dash.analysis.figure.artifacts_registry_summary": {
        "tr": "Kayıt anahtarlarını göster",
        "en": "Show registry keys",
    },
    "dash.analysis.figure.artifacts_keys_heading": {"tr": "Kayıtlı anahtarlar ({n})", "en": "Registered keys ({n})"},
    "dash.analysis.figure.artifacts_empty": {"tr": "Henüz ek şekil anahtarı yok", "en": "No additional figure keys yet"},
    "dash.analysis.figure.artifacts_status": {"tr": "Durum: {status}", "en": "Status: {status}"},
    "dash.analysis.figure.artifacts_error": {"tr": "Hata: {err}", "en": "Error: {err}"},
    "dash.analysis.figure.artifacts_previews_heading": {"tr": "Önizlemeler", "en": "Previews"},
    "dash.analysis.figure.artifacts_preview_missing": {"tr": "Önizleme yok", "en": "No preview"},
    "dash.analysis.figure.artifacts_previews_truncated": {"tr": "Altta {n} anahtar daha listeleniyor", "en": "{n} more keys listed below"},
    "dash.analysis.ftir.top_match": {"tr": "En iyi eşleşme: {name}", "en": "Top match: {name}"},
    "dash.analysis.ftir.baseline": {"tr": "Taban çizgisi: {detail}", "en": "Baseline: {detail}"},
    "dash.analysis.ftir.normalization": {"tr": "Normalizasyon: {detail}", "en": "Normalization: {detail}"},
    "dash.analysis.ftir.axis_conversion": {"tr": "Eksen dönüşümü: {detail}", "en": "Axis conversion: {detail}"},
    "dash.analysis.ftir.signal_conversion": {"tr": "Sinyal dönüşümü: {detail}", "en": "Signal conversion: {detail}"},
    "dash.analysis.ftir.region_integration": {"tr": "Bölge entegrasyonu: {detail}", "en": "Region integration: {detail}"},
    "dash.analysis.ftir.peak_detection": {"tr": "Tepe algılama: {detail}", "en": "Peak Detection: {detail}"},
    "dash.analysis.ftir.similarity_matching": {"tr": "Benzerlik eşlemesi: {detail}", "en": "Similarity Matching: {detail}"},
    "dash.analysis.ftir.library": {"tr": "Kütüphane: {mode} (kaynak: {source})", "en": "Library: {mode} (source: {source})"},
    "dash.analysis.ftir.literature.ready": {
        "tr": "Kaydedilmiş FTIR sonucunu literatür kaynaklarıyla karşılaştırın.",
        "en": "Compare the saved FTIR result to literature sources.",
    },
    "dash.analysis.ftir.literature.empty": {
        "tr": "Literatür karşılaştırmasını etkinleştirmek için önce bir FTIR analizi çalıştırın.",
        "en": "Run an FTIR analysis first to enable literature comparison.",
    },
    "dash.analysis.ftir.literature.missing_result": {
        "tr": "Önce bir FTIR analizi çalıştırın.",
        "en": "Run an FTIR analysis first.",
    },
    "dash.analysis.ftir.match.library_unavailable_body": {
        "tr": (
            "Referans spektral kütüphanesi bu çalıştırma için yapılandırılmamış veya kullanılamıyor; "
            "bu durum kimyasal bir 'eşleşme yok' sonucu olarak yorumlanmamalıdır."
        ),
        "en": (
            "The reference spectral library was not configured or was unavailable for this run; "
            "treat this as a tooling limitation rather than a spectroscopic 'no match' conclusion."
        ),
    },
    "dash.analysis.ftir.literature.technical_details_title": {
        "tr": "Teknik arama ayrıntıları",
        "en": "Technical search details",
    },
    "dash.analysis.ftir.literature.technical.provider_status": {"tr": "Sağlayıcı durumu", "en": "Provider status"},
    "dash.analysis.ftir.literature.technical.no_results_reason": {
        "tr": "Sonuç alınamama nedeni",
        "en": "No-results reason",
    },
    "dash.analysis.ftir.literature.technical.source_count": {"tr": "Kaynak sayısı", "en": "Source count"},
    "dash.analysis.ftir.literature.technical.citation_count": {"tr": "Atıf sayısı", "en": "Citation count"},
    "dash.analysis.ftir.literature.technical.provider_note": {"tr": "Sağlayıcı notu", "en": "Provider note"},
    "dash.analysis.ftir.literature.technical.query": {"tr": "Teknik sorgu", "en": "Technical query"},
    "dash.analysis.ftir.literature.technical.search_mode": {"tr": "Arama modu", "en": "Search mode"},
    "dash.analysis.ftir.literature.technical.subject_trust": {"tr": "Konu güveni", "en": "Subject trust"},
    "dash.analysis.ftir.literature.technical.display_terms": {"tr": "Görünen terimler", "en": "Display terms"},
    "dash.analysis.ftir.literature.technical.fallback_queries": {"tr": "Yedek sorgular", "en": "Fallback queries"},
    "dash.analysis.raman.top_match": {"tr": "En iyi eşleşme: {name}", "en": "Top match: {name}"},
    "dash.analysis.raman.baseline": {"tr": "Taban çizgisi: {detail}", "en": "Baseline: {detail}"},
    "dash.analysis.raman.normalization": {"tr": "Normalizasyon: {detail}", "en": "Normalization: {detail}"},
    "dash.analysis.raman.peak_detection": {"tr": "Tepe algılama: {detail}", "en": "Peak Detection: {detail}"},
    "dash.analysis.raman.similarity_matching": {"tr": "Benzerlik eşlemesi: {detail}", "en": "Similarity Matching: {detail}"},
    "dash.analysis.raman.library": {"tr": "Kütüphane: {mode} (kaynak: {source})", "en": "Library: {mode} (source: {source})"},
    "dash.analysis.raman.literature.ready": {
        "tr": "Kaydedilmiş Raman sonucunu literatür kaynaklarıyla karşılaştırın.",
        "en": "Compare the saved RAMAN result to literature sources.",
    },
    "dash.analysis.raman.literature.empty": {
        "tr": "Literatür karşılaştırmasını etkinleştirmek için önce bir Raman analizi çalıştırın.",
        "en": "Run a RAMAN analysis first to enable literature comparison.",
    },
    "dash.analysis.raman.literature.missing_result": {
        "tr": "Önce bir Raman analizi çalıştırın.",
        "en": "Run a RAMAN analysis first.",
    },
    "dash.analysis.raman.top_match": {"tr": "En iyi eşleşme: {name}", "en": "Top match: {name}"},
    "dash.analysis.raman.baseline": {"tr": "Taban çizgisi: {detail}", "en": "Baseline: {detail}"},
    "dash.analysis.raman.normalization": {"tr": "Normalizasyon: {detail}", "en": "Normalization: {detail}"},
    "dash.analysis.raman.peak_detection": {"tr": "Tepe algılama: {detail}", "en": "Peak Detection: {detail}"},
    "dash.analysis.raman.similarity_matching": {"tr": "Benzerlik eşlemesi: {detail}", "en": "Similarity Matching: {detail}"},
    "dash.analysis.raman.library": {"tr": "Kütüphane: {mode} (kaynak: {source})", "en": "Library: {mode} (source: {source})"},
    "dash.analysis.raman.literature.ready": {
        "tr": "Kaydedilmiş RAMAN sonucunu literatür kaynaklarıyla karşılaştırın.",
        "en": "Compare the saved RAMAN result to literature sources.",
    },
    "dash.analysis.raman.literature.empty": {
        "tr": "Literatür karşılaştırmasını etkinleştirmek için önce bir RAMAN analizi çalıştırın.",
        "en": "Run an RAMAN analysis first to enable literature comparison.",
    },
    "dash.analysis.raman.literature.missing_result": {
        "tr": "Önce bir RAMAN analizi çalıştırın.",
        "en": "Run an RAMAN analysis first.",
    },
    "dash.analysis.raman.match.library_unavailable_body": {
        "tr": (
            "Referans spektral kütüphanesi bu çalıştırma için yapılandırılmamış veya kullanılamıyor; "
            "bu durum kimyasal bir 'eşleşme yok' sonucu olarak yorumlanmamalıdır."
        ),
        "en": (
            "The reference spectral library was not configured or was unavailable for this run; "
            "treat this as a tooling limitation rather than a spectroscopic 'no match' conclusion."
        ),
    },
    "dash.analysis.raman.literature.technical_details_title": {
        "tr": "Teknik arama ayrıntıları",
        "en": "Technical search details",
    },
    "dash.analysis.raman.literature.technical.provider_status": {"tr": "Sağlayıcı durumu", "en": "Provider status"},
    "dash.analysis.raman.literature.technical.no_results_reason": {
        "tr": "Sonuç alınamama nedeni",
        "en": "No-results reason",
    },
    "dash.analysis.raman.literature.technical.source_count": {"tr": "Kaynak sayısı", "en": "Source count"},
    "dash.analysis.raman.literature.technical.citation_count": {"tr": "Atıf sayısı", "en": "Citation count"},
    "dash.analysis.raman.literature.technical.provider_note": {"tr": "Sağlayıcı notu", "en": "Provider note"},
    "dash.analysis.raman.literature.technical.query": {"tr": "Teknik sorgu", "en": "Technical query"},
    "dash.analysis.raman.literature.technical.search_mode": {"tr": "Arama modu", "en": "Search mode"},
    "dash.analysis.raman.literature.technical.subject_trust": {"tr": "Konu güveni", "en": "Subject trust"},
    "dash.analysis.raman.literature.technical.display_terms": {"tr": "Görünen terimler", "en": "Display terms"},
    "dash.analysis.raman.literature.technical.fallback_queries": {"tr": "Yedek sorgular", "en": "Fallback queries"},
    "dash.analysis.raman.top_match": {"tr": "En iyi eşleşme: {name}", "en": "Top match: {name}"},
    "dash.analysis.raman.baseline": {"tr": "Taban çizgisi: {detail}", "en": "Baseline: {detail}"},
    "dash.analysis.raman.normalization": {"tr": "Normalizasyon: {detail}", "en": "Normalization: {detail}"},
    "dash.analysis.raman.peak_detection": {"tr": "Tepe algılama: {detail}", "en": "Peak Detection: {detail}"},
    "dash.analysis.raman.similarity_matching": {"tr": "Benzerlik eşlemesi: {detail}", "en": "Similarity Matching: {detail}"},
    "dash.analysis.raman.library": {"tr": "Kütüphane: {mode} (kaynak: {source})", "en": "Library: {mode} (source: {source})"},
    "dash.analysis.raman.literature.ready": {
        "tr": "Kaydedilmiş Raman sonucunu literatür kaynaklarıyla karşılaştırın.",
        "en": "Compare the saved RAMAN result to literature sources.",
    },
    "dash.analysis.raman.title": {"tr": "RAMAN analizi", "en": "RAMAN Analysis"},
    "dash.analysis.raman.caption": {
        "tr": "Raman spektrumunuzdaki pikleri bulun ve kütüphanedeki malzemelerle karşılaştırın.",
        "en": "Find the peaks in your Raman spectrum and compare them with materials in the library.",
    },
    "dash.analysis.raman.run_btn": {"tr": "RAMAN analizini çalıştır", "en": "Run RAMAN Analysis"},
    "dash.analysis.raman.empty_import": {"tr": "Önce bir RAMAN dosyası içe aktarın.", "en": "Import an RAMAN file first."},
    "dash.analysis.raman.workflow_fallback": {"tr": "RAMAN analiz iş akışı.", "en": "RAMAN analysis workflow."},
    "dash.analysis.raman.template.raman.general.label": {"tr": "Genel RAMAN", "en": "General RAMAN"},
    "dash.analysis.raman.template.raman.functional_groups.label": {"tr": "Fonksiyonel grup taraması", "en": "Functional Group Screening"},
    "dash.analysis.raman.template.raman.general.desc": {
        "tr": "Genel RAMAN: hareketli ortalama yumuşatma, doğrusal taban çizgisi, vektör normalizasyonu, tepe algılama, kosinüs/Pearson benzerliği.",
        "en": "General RAMAN: Moving-average smoothing, linear baseline, vector normalization, peak detection, cosine/Pearson similarity matching.",
    },
    "dash.analysis.raman.template.raman.functional_groups.desc": {
        "tr": "Fonksiyonel grup taraması: daha kısa yumuşatma, daha toleranslı tepe algılama, fonksiyonel grup tanıma için daha geniş benzerlik.",
        "en": "Functional Group Screening: Shorter smoothing window, more permissive peak detection, broader similarity matching for functional group identification.",
    },
    "dash.analysis.raman.summary.empty": {"tr": "RAMAN analiz özeti boş.", "en": "RAMAN analysis summary is empty."},
    "dash.analysis.raman.summary.card_title": {"tr": "Analiz Özeti", "en": "Analysis Summary"},
    "dash.analysis.raman.summary.instrument_label": {"tr": "Cihaz", "en": "Instrument"},
    "dash.analysis.raman.summary.vendor_label": {"tr": "Üretici", "en": "Vendor"},
    "dash.analysis.raman.summary.dataset_label": {"tr": "Veri Seti", "en": "Dataset"},
    "dash.analysis.raman.summary.sample_label": {"tr": "Numune", "en": "Sample"},
    "dash.analysis.raman.tab.setup": {"tr": "Kurulum", "en": "Setup"},
    "dash.analysis.raman.tab.processing": {"tr": "İşleme", "en": "Processing"},
    "dash.analysis.raman.tab.run": {"tr": "Çalıştır", "en": "Run"},
    "dash.analysis.raman.presets.title": {"tr": "RAMAN presetleri", "en": "RAMAN Presets"},
    "dash.analysis.raman.presets.help.overview": {
        "tr": (
            "İş akışı şablonunu ve tam RAMAN işleme taslağını (yumuşatma, taban çizgisi, normalizasyon, "
            "tepe algılama, benzerlik) kaydedin; aynı ada tekrar kaydetmek üzerine yazar. Analiz türü başına en fazla 10 preset."
        ),
        "en": (
            "Save the workflow template and full RAMAN processing draft (smoothing, baseline, normalization, "
            "peak detection, similarity matching). Saving again with the same name overwrites that preset. "
            "Up to 10 presets per analysis type."
        ),
    },
    "dash.analysis.raman.presets.caption": {
        "tr": "{analysis_type} presetleri: {count}/{max_count}",
        "en": "{analysis_type} presets: {count}/{max_count}",
    },
    "dash.analysis.raman.presets.select_label": {"tr": "Kayıtlı presetler", "en": "Saved presets"},
    "dash.analysis.raman.presets.load_btn": {"tr": "Yükle", "en": "Load"},
    "dash.analysis.raman.presets.delete_btn": {"tr": "Sil", "en": "Delete"},
    "dash.analysis.raman.presets.save_name_label": {"tr": "Preset adı (Save As)", "en": "Preset name (Save As)"},
    "dash.analysis.raman.presets.save_name_placeholder": {"tr": "Yeni veya mevcut ad", "en": "New or existing name"},
    "dash.analysis.raman.presets.save_btn": {"tr": "Seçileni kaydet", "en": "Save (selected)"},
    "dash.analysis.raman.presets.saveas_btn": {"tr": "Farklı kaydet", "en": "Save As"},
    "dash.analysis.raman.presets.save_hint": {
        "tr": "Seçili presetin üzerine yazmak için Save; ad alanıyla yeni veya başka ada kaydetmek için Save As.",
        "en": "Save overwrites the selected preset. Save As uses the name field to create or overwrite by that name.",
    },
    "dash.analysis.raman.presets.loaded": {
        "tr": "'{preset}' presetinin ayarları yüklendi.",
        "en": "Loaded preset '{preset}'.",
    },
    "dash.analysis.raman.presets.loaded_line": {
        "tr": "Yüklü preset: {preset}",
        "en": "Loaded preset: {preset}",
    },
    "dash.analysis.raman.presets.saved": {
        "tr": "'{preset}' presetine kaydedildi ({template}).",
        "en": "Saved preset '{preset}' ({template}).",
    },
    "dash.analysis.raman.presets.deleted": {
        "tr": "'{preset}' preseti silindi.",
        "en": "Deleted preset '{preset}'.",
    },
    "dash.analysis.raman.presets.save_failed": {
        "tr": "Preset kaydedilemedi: {error}",
        "en": "Could not save preset: {error}",
    },
    "dash.analysis.raman.presets.delete_failed": {
        "tr": "Preset silinemedi: {error}",
        "en": "Could not delete preset: {error}",
    },
    "dash.analysis.raman.presets.load_failed": {
        "tr": "Preset yüklenemedi: {error}",
        "en": "Could not load preset: {error}",
    },
    "dash.analysis.raman.presets.list_failed": {
        "tr": "Preset listesi alınamadı: {error}",
        "en": "Could not load presets: {error}",
    },
    "dash.analysis.raman.presets.save_name_required": {
        "tr": "Save As için bir preset adı girin.",
        "en": "Enter a preset name for Save As.",
    },
    "dash.analysis.raman.presets.select_required": {
        "tr": "Önce listeden bir preset seçin.",
        "en": "Select a preset from the list first.",
    },
    "dash.analysis.raman.presets.dirty_no_baseline": {
        "tr": "Kayıtlı preset anlık görüntüsü yok (karşılaştırmak için preset yükleyin veya kaydedin).",
        "en": "No saved preset snapshot yet (load or save a preset to compare).",
    },
    "dash.analysis.raman.presets.clean": {"tr": "Yüklü preset ile uyumlu", "en": "Matches loaded preset"},
    "dash.analysis.raman.presets.dirty": {
        "tr": "Yüklü presetten farklı (kaydedilmemiş değişiklikler)",
        "en": "Modified vs loaded preset",
    },
    "dash.analysis.raman.processing.history_title": {"tr": "İşleme geçmişi", "en": "Processing history"},
    "dash.analysis.raman.processing.history_hint": {
        "tr": (
            "Yalnızca işleme taslağını etkiler: yumuşatma, taban çizgisi, normalizasyon, tepe algılama ve "
            "benzerlik eşleştirme ayarları; preset adı ayrı tutulur."
        ),
        "en": (
            "Affects the processing draft only: smoothing, baseline, normalization, peak detection, and "
            "similarity-matching settings; the preset name is kept separately."
        ),
    },
    "dash.analysis.raman.processing.undo_btn": {"tr": "Geri al", "en": "Undo"},
    "dash.analysis.raman.processing.redo_btn": {"tr": "İleri al", "en": "Redo"},
    "dash.analysis.raman.processing.reset_btn": {"tr": "Varsayılanlara dön", "en": "Reset to defaults"},
    "dash.analysis.raman.processing.history_status_undo": {
        "tr": "Önceki işleme taslağı geri yüklendi.",
        "en": "Restored previous processing draft.",
    },
    "dash.analysis.raman.processing.history_status_redo": {
        "tr": "Sonraki işleme taslağı geri yüklendi.",
        "en": "Restored next processing draft.",
    },
    "dash.analysis.raman.processing.history_status_reset": {
        "tr": "İşleme varsayılanlarına dönüldü; preset kirli durumu şablona göre güncellenir.",
        "en": "Processing reset to defaults; preset dirty state updates against your template.",
    },
    "dash.analysis.raman.processing.smoothing_card_title": {"tr": "Yumuşatma", "en": "Smoothing"},
    "dash.analysis.raman.processing.smoothing_card_hint": {
        "tr": "İçe aktarılan RAMAN spektrumu üzerinde uygulanan yumuşatma; presetlere dahildir.",
        "en": "Smoothing applied to the imported RAMAN spectrum before baseline correction; included in presets.",
    },
    "dash.analysis.raman.processing.smooth.method": {"tr": "Yöntem", "en": "Method"},
    "dash.analysis.raman.processing.smooth.window": {"tr": "Pencere uzunluğu", "en": "Window length"},
    "dash.analysis.raman.processing.smooth.polyorder": {"tr": "Polinom derecesi", "en": "Polynomial order"},
    "dash.analysis.raman.processing.smooth.sigma": {"tr": "Sigma", "en": "Sigma"},
    "dash.analysis.raman.processing.smooth.savgol": {"tr": "Savitzky–Golay", "en": "Savitzky–Golay"},
    "dash.analysis.raman.processing.smooth.moving_average": {"tr": "Hareketli ortalama", "en": "Moving average"},
    "dash.analysis.raman.processing.smooth.gaussian": {"tr": "Gauss", "en": "Gaussian"},
    "dash.analysis.raman.baseline.title": {"tr": "Taban çizgisi", "en": "Baseline"},
    "dash.analysis.raman.baseline.help.method": {
        "tr": "ASLS çoğu spektrum için uygundur; doğrusal düz ofsetler için; lastik bant düzensiz ofsetler için.",
        "en": "ASLS fits most spectra; linear for gentle offsets; rubberband for uneven offsets.",
    },
    "dash.analysis.raman.baseline.method": {"tr": "Taban çizgisi yöntemi", "en": "Baseline method"},
    "dash.analysis.raman.baseline.lam": {"tr": "Lambda (asls)", "en": "Lambda (asls)"},
    "dash.analysis.raman.baseline.p": {"tr": "Asimetri p (asls)", "en": "Asymmetry p (asls)"},
    "dash.analysis.raman.baseline.region_section": {
        "tr": "Spektral bölge (dalga sayısı) penceresi",
        "en": "Spectral region (wavenumber) window",
    },
    "dash.analysis.raman.baseline.help.enable_region": {
        "tr": "İsteğe bağlı: taban çizgisini yalnızca seçilen cm⁻¹ aralığında uyarlamak için etkinleştirin.",
        "en": "Optional: constrain baseline fitting to the selected wavenumber interval (cm^-1).",
    },
    "dash.analysis.raman.baseline.region_min": {"tr": "Min (cm⁻¹)", "en": "Min (cm^-1)"},
    "dash.analysis.raman.baseline.region_max": {"tr": "Maks (cm⁻¹)", "en": "Max (cm^-1)"},
    "dash.analysis.raman.quality.card_title": {"tr": "Doğrulama ve kalite", "en": "Validation and quality"},
    "dash.analysis.raman.quality.empty": {
        "tr": "Çalıştırma sonrası doğrulama özeti burada görünür.",
        "en": "Validation summary will appear here after a run.",
    },
    "dash.analysis.raman.quality.status_label": {"tr": "Durum", "en": "Status"},
    "dash.analysis.raman.quality.warnings_label": {"tr": "Uyarılar", "en": "Warnings"},
    "dash.analysis.raman.quality.issues_label": {"tr": "Sorunlar", "en": "Issues"},
    "dash.analysis.raman.quality.badge_warnings": {"tr": "{n} uyarı", "en": "{n} warnings"},
    "dash.analysis.raman.quality.badge_issues": {"tr": "{n} sorun", "en": "{n} issues"},
    "dash.analysis.raman.raw_metadata.card_title": {"tr": "Ham meta veri", "en": "Raw metadata"},
    "dash.analysis.raman.raw_metadata.empty": {
        "tr": "Bu veri seti için ek meta veri yok.",
        "en": "No extra metadata for this dataset.",
    },
    "dash.analysis.raman.raw_metadata.technical_details": {"tr": "Teknik ayrıntılar", "en": "Technical details"},
    "dash.analysis.raman.library.reference_title": {"tr": "Referans kütüphanesi", "en": "Reference library"},
    "dash.analysis.raman.library.not_configured_for_run": {
        "tr": "Bu çalıştırma için referans kütüphanesi yapılandırılmadı.",
        "en": "Reference library not configured for this run.",
    },
    "dash.analysis.raman.metric.score_not_applicable": {"tr": "—", "en": "—"},
    "dash.analysis.raman.empty_results_hint": {
        "tr": (
            "Metrikler, doğrulama, kütüphane eşleşmesi, tepeler ve işleme ayrıntıları bir RAMAN çalıştırmasından sonra burada görünür."
        ),
        "en": (
            "Metrics, validation, library matching, peaks, and processing details will appear here after you run RAMAN analysis."
        ),
    },
    "dash.analysis.raman.normalization.title": {"tr": "Normalizasyon", "en": "Normalization"},
    "dash.analysis.raman.normalization.hint": {"tr": "Spektrumu vektör, maksimum veya SNV ile normalize edin.", "en": "Normalize the spectrum using vector, max, or SNV."},
    "dash.analysis.raman.normalization.method": {"tr": "Normalizasyon yöntemi", "en": "Normalization method"},
    "dash.analysis.raman.norm.vector": {"tr": "Vektör", "en": "Vector"},
    "dash.analysis.raman.norm.max": {"tr": "Maksimum", "en": "Max"},
    "dash.analysis.raman.norm.snv": {"tr": "SNV", "en": "SNV"},
    "dash.analysis.raman.peaks.title": {"tr": "Spektral Tepeler", "en": "Spectral Peaks"},
    "dash.analysis.raman.peaks.hint": {"tr": "Belirginlik, mesafe ve maksimum tepe sayısı ile tepe algılama ayarları.", "en": "Peak detection settings using prominence, distance, and max peak count."},
    "dash.analysis.raman.peaks.prominence": {"tr": "Belirginlik", "en": "Prominence"},
    "dash.analysis.raman.peaks.distance": {"tr": "Mesafe", "en": "Distance"},
    "dash.analysis.raman.peaks.max_peaks": {"tr": "Maksimum tepe", "en": "Max peaks"},
    "dash.analysis.raman.peaks.truncation_note": {"tr": "{shown}/{total} tepe gösteriliyor. Tam liste tabloda.", "en": "Showing {shown}/{total} peaks. See full table below."},
    "dash.analysis.raman.similarity.title": {"tr": "Benzerlik Eşleştirme", "en": "Similarity Matching"},
    "dash.analysis.raman.similarity.hint": {"tr": "Kütüphane araması için en iyi aday sayısı, metrik ve minimum skor.", "en": "Metric, top candidate count, and minimum score for library search."},
    "dash.analysis.raman.similarity.metric": {"tr": "Benzerlik metriği", "en": "Similarity metric"},
    "dash.analysis.raman.similarity.metric.cosine": {"tr": "Kosinüs", "en": "Cosine"},
    "dash.analysis.raman.similarity.metric.pearson": {"tr": "Pearson", "en": "Pearson"},
    "dash.analysis.raman.similarity.top_n": {"tr": "En iyi N", "en": "Top N"},
    "dash.analysis.raman.similarity.minimum_score": {"tr": "Minimum skor", "en": "Minimum score"},
    "dash.analysis.raman.depth.title": {"tr": "Spektral Derinlik", "en": "Spectral Depth"},
    "dash.analysis.raman.depth.hint": {"tr": "Eksen dönüşümü (dalga boyu ↔ Raman kayması, uyarım dalga boyu gerektirir) ve bölge entegrasyonu.", "en": "Axis conversion (wavelength ↔ Raman shift, requires an excitation wavelength) and region integration."},
    "dash.analysis.raman.depth.axis_target": {"tr": "Eksen hedefi", "en": "Axis target"},
    "dash.analysis.raman.depth.axis_target.as_is": {"tr": "Olduğu gibi", "en": "As imported"},
    "dash.analysis.raman.depth.axis_target.raman_shift": {"tr": "Raman kayması (cm⁻¹)", "en": "Raman shift (cm⁻¹)"},
    "dash.analysis.raman.depth.axis_target.wavenumber": {"tr": "Dalga sayısı (cm⁻¹)", "en": "Wavenumber (cm⁻¹)"},
    "dash.analysis.raman.depth.axis_target.wavelength_nm": {"tr": "Dalga boyu (nm)", "en": "Wavelength (nm)"},
    "dash.analysis.raman.depth.axis_source": {"tr": "Kaynak eksen birimi", "en": "Source axis unit"},
    "dash.analysis.raman.depth.axis_source.auto": {"tr": "Veri setinden (bildirilen)", "en": "From dataset (declared)"},
    "dash.analysis.raman.depth.axis_source.raman_shift": {"tr": "Raman kayması (cm⁻¹)", "en": "Raman shift (cm⁻¹)"},
    "dash.analysis.raman.depth.axis_source.cm1": {"tr": "cm⁻¹ (mutlak)", "en": "cm⁻¹ (absolute)"},
    "dash.analysis.raman.depth.axis_source.nm": {"tr": "nm", "en": "nm"},
    "dash.analysis.raman.depth.laser_wavelength": {"tr": "Uyarım dalga boyu (nm)", "en": "Excitation wavelength (nm)"},
    "dash.analysis.raman.depth.regions_label": {"tr": "Entegrasyon bölgeleri", "en": "Integration regions"},
    "dash.analysis.raman.depth.regions_hint": {"tr": "Satır başına bir bölge: 'alt üst etiket' (eksen birimleri).", "en": "One region per line: 'low high label' (axis units)."},
    "dash.analysis.raman.depth.summary_axis": {"tr": "Eksen", "en": "Effective axis"},
    "dash.analysis.raman.depth.summary_regions": {"tr": "Bölge alanları", "en": "Region areas"},
    "dash.analysis.raman.axis_conversion": {"tr": "Eksen dönüşümü: {detail}", "en": "Axis conversion: {detail}"},
    "dash.analysis.raman.region_integration": {"tr": "Bölge entegrasyonu: {detail}", "en": "Region integration: {detail}"},
    "dash.analysis.raman.top_match.title": {"tr": "En İyi Eşleşme", "en": "Top Match"},
    "dash.analysis.raman.figure.section_title": {"tr": "RAMAN Spektrumu", "en": "RAMAN Spectrum"},
    "dash.analysis.raman.figure.run_summary": {"tr": "Tepeler: {peaks} | En iyi: {match} | Durum: {status} | Benzerlik bandı: {confidence}", "en": "Peaks: {peaks} | Top: {match} | Status: {status} | Similarity band: {confidence}"},
    "dash.analysis.raman.legend_normalized_spectrum": {"tr": "Normalize spektrum", "en": "Normalized Spectrum"},
    "dash.analysis.raman.raw_quality.card_title": {"tr": "Ham Veri Kalitesi", "en": "Raw Data Quality"},
    "dash.analysis.raman.raw_quality.card_hint": {"tr": "Çalıştırmadan önce veri setinin sağlamlığını değerlendirin.", "en": "Assess dataset sanity before running analysis."},
    "dash.analysis.raman.raw_quality.pick_dataset": {"tr": "Kalite bilgisi için bir veri seti seçin.", "en": "Select a dataset to see quality information."},
    "dash.analysis.raman.raw_quality.load_failed": {"tr": "Kalite yüklenemedi: {error}", "en": "Failed to load quality: {error}"},
    "dash.analysis.raman.raw_quality.stat_points": {"tr": "Nokta sayısı: {n:,}", "en": "Points: {n:,}"},
    "dash.analysis.raman.raw_quality.stat_axis_range": {"tr": "Dalga sayısı aralığı: {a0:.1f} – {a1:.1f} cm⁻¹", "en": "Wavenumber range: {a0:.1f} – {a1:.1f} cm^-1"},
    "dash.analysis.raman.raw_quality.stat_signal_range": {"tr": "Sinyal aralığı: {s0:.4f} – {s1:.4f} {u}", "en": "Signal range: {s0:.4f} – {s1:.4f} {u}"},
    "dash.analysis.raman.raw_quality.stat_missing": {"tr": "Eksik/geçersiz nokta: {n}", "en": "Missing/invalid points: {n}"},
    "dash.analysis.raman.raw_quality.stat_baseline_drift": {"tr": "Taban çizgisi kayması: {drift}", "en": "Baseline drift: {drift}"},
    "dash.analysis.raman.raw_quality.stat_spacing_cv": {"tr": "Aralık düzensizliği (CV): {cv}", "en": "Spacing irregularity (CV): {cv}"},
    "dash.analysis.raman.raw_quality.empty_missing_series": {"tr": "Veri eksik.", "en": "Data missing."},
    "dash.analysis.raman.raw_quality.empty_too_few_points": {"tr": "Çok az nokta.", "en": "Too few points."},
    "dash.analysis.raman.raw_quality.hint.axis_non_monotonic": {"tr": "Dalga sayısı ekseni tek yönlü değil; spektral sıralamayı gözden geçirin.", "en": "Wavenumber axis is not monotonic; review spectral ordering."},
    "dash.analysis.raman.raw_quality.hint.axis_mostly_decreasing": {"tr": "Dalga sayısı azalan; bu RAMAN için yaygındır.", "en": "Wavenumber is decreasing; this is common for RAMAN."},
    "dash.analysis.raman.raw_quality.hint.axis_mostly_increasing": {"tr": "Dalga sayısı artan; azalan eksen bekleniyordu.", "en": "Wavenumber is increasing; decreasing axis expected."},
    "dash.analysis.raman.raw_quality.hint.strong_baseline_drift": {"tr": "Güçlü taban çizgisi kayması; taban düzeltmesi önerilir.", "en": "Strong baseline drift; baseline correction recommended."},
    "dash.analysis.raman.raw_quality.hint.moderate_baseline_drift": {"tr": "Orta düzey taban çizgisi kayması.", "en": "Moderate baseline drift."},
    "dash.analysis.raman.raw_quality.hint.irregular_spacing": {"tr": "Aralık düzensizliği yüksek; örnekleme tutarsızlığı olabilir.", "en": "High spacing irregularity; sampling inconsistency possible."},
    "dash.analysis.raman.raw_quality.hint.somewhat_irregular_spacing": {"tr": "Aralık düzensizliği hafif.", "en": "Slight spacing irregularity."},
    "dash.analysis.raman.workflow_guide.title": {"tr": "İş Akışı Rehberi", "en": "Workflow Guide"},
    "dash.analysis.raman.workflow_guide.intro": {"tr": "RAMAN analizi için standart adımlar:", "en": "Standard steps for RAMAN analysis:"},
    "dash.analysis.raman.workflow_guide.step1": {"tr": "Bir RAMAN veri seti seçin.", "en": "Select an RAMAN dataset."},
    "dash.analysis.raman.workflow_guide.step2": {"tr": "İş akışı şablonu ve ön işleme parametrelerini ayarlayın.", "en": "Choose a workflow template and tuning parameters."},
    "dash.analysis.raman.workflow_guide.step3": {"tr": "Analizi çalıştırın ve spektral tepeleri inceleyin.", "en": "Run analysis and inspect spectral peaks."},
    "dash.analysis.raman.workflow_guide.step4": {"tr": "Kütüphane eşleştirmesini ve literatür karşılaştırmasını inceleyin.", "en": "Review library matches and literature comparison."},
    "dash.analysis.label.position": {"tr": "Pozisyon (cm⁻¹)", "en": "Position (cm^-1)"},
    "dash.analysis.label.intensity": {"tr": "Yoğunluk", "en": "Intensity"},
    "dash.analysis.raman.title": {"tr": "Raman analizi", "en": "RAMAN Analysis"},
    "dash.analysis.raman.caption": {
        "tr": "Raman spektrumunuzdaki pikleri bulun ve kütüphanedeki malzemelerle karşılaştırın.",
        "en": "Find the peaks in your Raman spectrum and compare them with materials in the library.",
    },
    "dash.analysis.xrd.top_candidate": {"tr": "En iyi aday: {name}", "en": "Top candidate: {name}"},
    "dash.analysis.xrd.axis_role_note": {
        "tr": "Eksen rolü: {role}; çıktı 2θ odaklı difraktogram olarak gösteriliyor.",
        "en": "Axis role: {role}; output shown as 2theta-oriented diffractogram.",
    },
    "dash.analysis.xrd.wavelength_line": {"tr": "Dalga boyu (Å): {value}", "en": "Wavelength (angstrom): {value}"},
    "dash.analysis.xrd.wavelength_not_provided": {"tr": "sağlanmadı", "en": "not provided"},
    "dash.analysis.xrd.provenance_state": {"tr": "Veri kökeni: {state}", "en": "Data lineage: {state}"},
    "dash.analysis.xrd.provenance_warning": {"tr": "Provenance uyarısı: {warning}", "en": "Provenance warning: {warning}"},
    "dash.analysis.xrd.qualitative_notice": {
        "tr": "Bu sayfa nitel faz taraması içindir; en iyi adayları kesin tanımlama olarak düşünmeyin.",
        "en": "This page is for qualitative phase-screening; do not treat top candidates as definitive identification.",
    },
    "dash.analysis.xrd.peak_detection": {"tr": "Tepe algılama: {detail}", "en": "Peak Detection: {detail}"},
    "dash.analysis.xrd.no_plot_signal": {
        "tr": "Grafik için işlenmiş XRD sinyali yok.",
        "en": "No processed XRD signal is available for plotting.",
    },
    "dash.analysis.xrd.literature.ready": {
        "tr": "Kaydedilmiş XRD sonucunu literatür kaynaklarıyla karşılaştırın.",
        "en": "Compare the saved XRD result to literature sources.",
    },
    "dash.analysis.xrd.literature.empty": {
        "tr": "Literatür karşılaştırmasını etkinleştirmek için önce bir XRD analizi çalıştırın.",
        "en": "Run an XRD analysis first to enable literature comparison.",
    },
    "dash.analysis.xrd.literature.missing_result": {
        "tr": "Önce bir XRD analizi çalıştırın.",
        "en": "Run an XRD analysis first.",
    },
    "dash.analysis.xrd.literature.title": {"tr": "Literatür karşılaştırma", "en": "Literature Compare"},
    "dash.analysis.xrd.literature.max_claims": {"tr": "Yorum cümlesi sayısı", "en": "Interpretation claims"},
    "dash.analysis.xrd.literature.persist": {"tr": "Projeye kaydet", "en": "Persist to project"},
    "dash.analysis.xrd.literature.compare_btn": {"tr": "Karşılaştır", "en": "Compare"},
    "dash.analysis.xrd.literature.options_summary": {"tr": "Karşılaştırma seçenekleri", "en": "Compare options"},
    "dash.analysis.xrd.literature.evidence_list_summary": {
        "tr": "Tam referans kanıtı ({n})",
        "en": "Full reference evidence ({n})",
    },
    "dash.analysis.xrd.literature.evidence_show_more": {"tr": "{n} kaynak daha göster", "en": "Show {n} more references"},
    "dash.analysis.xrd.literature.evidence_show_more_hint": {"tr": "(genişlet)", "en": "(expand)"},
    "dash.analysis.xrd.literature.claims_show_more": {"tr": "{n} iddia daha göster", "en": "Show {n} more claims"},
    "dash.analysis.xrd.literature.claims_note_compact": {
        "tr": "Modelden üretilmiş maddeler; harici literatür değildir.",
        "en": "Model-generated bullets; not external literature.",
    },
    "dash.analysis.xrd.literature.error": {
        "tr": "Literatür karşılaştırması başarısız: {error}",
        "en": "Literature compare failed: {error}",
    },
    "dash.analysis.xrd.literature.status.evidence_found": {
        "tr": "Kalıcı literatür kanıtı bulundu.",
        "en": "Retained literature evidence was found.",
    },
    "dash.analysis.xrd.literature.status.evidence_found_detail": {
        "tr": "Kalıcı kaynakları bu yorum için bağlamsal destek olarak kullanın.",
        "en": "Use retained references as contextual support for this interpretation.",
    },
    "dash.analysis.xrd.literature.status.limited_evidence": {
        "tr": "Kalıcı literatür kanıtı sınırlı.",
        "en": "Retained literature evidence is limited.",
    },
    "dash.analysis.xrd.literature.status.limited_evidence_detail": {
        "tr": "Kalıcı kaynaklar bulundu, ancak kanıtlar temkinli bağlamsal destek olarak yorumlanmalıdır.",
        "en": "Retained references were found, but the evidence should be treated as cautious contextual support.",
    },
    "dash.analysis.xrd.literature.status.claims_without_evidence": {
        "tr": "Yorum iddiaları üretildi, ancak kalıcı literatür kanıtı bulunamadı.",
        "en": "Interpretation claims were generated, but no retained literature evidence was found.",
    },
    "dash.analysis.xrd.literature.status.no_evidence": {
        "tr": "Kalıcı literatür kanıtı bulunamadı.",
        "en": "No retained literature evidence was found.",
    },
    "dash.analysis.xrd.literature.status.reason.provider_unavailable": {
        "tr": "Canlı literatür araması sağlayıcı kullanılamadığı için tamamlanamadı.",
        "en": "Live literature search could not complete because the provider was unavailable.",
    },
    "dash.analysis.xrd.literature.status.reason.request_failed": {
        "tr": "Sağlayıcı isteği bu çalıştırma için kullanılabilir bir literatür yanıtı döndürmedi.",
        "en": "The provider request did not return a usable literature response for this run.",
    },
    "dash.analysis.xrd.literature.status.reason.not_configured": {
        "tr": "Bu ortamda canlı literatür araması yapılandırılmadı.",
        "en": "Live literature search is not configured in this environment.",
    },
    "dash.analysis.xrd.literature.status.not_configured_setup_hint": {
        "tr": "Canlı arama için sunucu ortamına MATERIALSCOPE_OPENALEX_EMAIL (önerilir) veya MATERIALSCOPE_OPENALEX_API_KEY ekleyin; "
        "veya demo için MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK=1 kullanın. Ortam değişkenlerinden sonra uygulamayı yeniden başlatın.",
        "en": "To enable live search, set MATERIALSCOPE_OPENALEX_EMAIL (recommended) or MATERIALSCOPE_OPENALEX_API_KEY in the server environment, "
        "or set MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK=1 for bundled demo fixtures. Restart the app after changing environment variables.",
    },
    "dash.analysis.xrd.literature.status.reason.query_too_narrow": {
        "tr": "Mevcut literatür sorgusu, kullanılabilir kaynakları elde tutmak için çok dardı.",
        "en": "The current literature query was too narrow to retain usable references.",
    },
    "dash.analysis.xrd.literature.status.reason.no_retained": {
        "tr": "Bu yorum için mevcut çalıştırmada elde tutulabilir literatür kanıtı bulunamadı.",
        "en": "No retainable literature evidence was found for this interpretation in the current run.",
    },
    "dash.analysis.xrd.literature.claims_generated": {
        "tr": "Üretilen yorum iddiaları",
        "en": "Generated interpretation claims",
    },
    "dash.analysis.xrd.literature.claims_note": {
        "tr": "Bu iddialar analiz yorumundan üretilir; tek başına kalıcı dış literatür kanıtı sayılmaz.",
        "en": "These claims are generated from the analysis interpretation and are not retained external literature evidence on their own.",
    },
    "dash.analysis.xrd.literature.retained_evidence_title": {
        "tr": "Kalıcı literatür kanıtı",
        "en": "Retained literature evidence",
    },
    "dash.analysis.xrd.literature.relevant_references": {
        "tr": "İlgili kalıcı kaynaklar",
        "en": "Relevant retained references",
    },
    "dash.analysis.xrd.literature.relevant_references_empty": {
        "tr": "İlgili kalıcı kaynak bulunamadı.",
        "en": "No relevant retained references were found.",
    },
    "dash.analysis.xrd.literature.alternative_references": {
        "tr": "Alternatif veya doğrulayıcı olmayan kaynaklar",
        "en": "Alternative or non-validating references",
    },
    "dash.analysis.xrd.literature.alternative_references_empty": {
        "tr": "Alternatif veya doğrulayıcı olmayan kalıcı kaynak bulunamadı.",
        "en": "No alternative or non-validating references were retained.",
    },
    "dash.analysis.xrd.literature.no_evidence_title": {
        "tr": "Kalıcı literatür kanıtı yok",
        "en": "No retained literature evidence",
    },
    "dash.analysis.xrd.literature.follow_up.refine_query": {
        "tr": "Kalıcı kanıt kalitesini artırmak için numune/olay ifadesini daha seçici hale getirin.",
        "en": "Try a narrower sample/event phrasing to improve retained evidence quality.",
    },
    "dash.analysis.xrd.literature.follow_up.retry_provider": {
        "tr": "Bu ortamda canlı sağlayıcı erişimi hazır olduğunda yeniden deneyin.",
        "en": "Retry when live provider access is available for this environment.",
    },
    "dash.analysis.xrd.literature.follow_up.add_accessible_sources": {
        "tr": "Mümkünse kalıcı kanıtı güçlendirmek için erişilebilir destekleyici dokümanlar ekleyin.",
        "en": "If possible, include accessible supporting documents to strengthen retained evidence.",
    },
    "dash.analysis.xrd.literature.technical_details_title": {
        "tr": "Teknik arama ayrıntıları",
        "en": "Technical search details",
    },
    "dash.analysis.xrd.literature.technical.provider_status": {"tr": "Sağlayıcı durumu", "en": "Provider status"},
    "dash.analysis.xrd.literature.technical.no_results_reason": {"tr": "Sonuç alınamama nedeni", "en": "No-results reason"},
    "dash.analysis.xrd.literature.technical.source_count": {"tr": "Kaynak sayısı", "en": "Source count"},
    "dash.analysis.xrd.literature.technical.citation_count": {"tr": "Atıf sayısı", "en": "Citation count"},
    "dash.analysis.xrd.literature.technical.provider_note": {"tr": "Sağlayıcı notu", "en": "Provider note"},
    "dash.analysis.xrd.literature.technical.query": {"tr": "Teknik sorgu", "en": "Technical query"},
    "dash.analysis.xrd.literature.technical.search_mode": {"tr": "Arama modu", "en": "Search mode"},
    "dash.analysis.xrd.literature.technical.subject_trust": {"tr": "Konu güveni", "en": "Subject trust"},
    "dash.analysis.xrd.literature.technical.display_terms": {"tr": "Görünen terimler", "en": "Display terms"},
    "dash.analysis.xrd.literature.technical.fallback_queries": {"tr": "Yedek sorgular", "en": "Fallback queries"},
    "dash.analysis.xrd.literature.evidence.provider_prefix": {"tr": "Kaynak: {source}", "en": "Source: {source}"},
    "dash.analysis.xrd.literature.evidence.citations_prefix": {"tr": "Bağlı atıflar: {titles}", "en": "Linked citations: {titles}"},
    "dash.analysis.xrd.literature.evidence.generic_title": {"tr": "Kalıcı literatür kaynağı", "en": "Retained literature reference"},
    "dash.analysis.xrd.tab.setup": {"tr": "Kurulum", "en": "Setup"},
    "dash.analysis.xrd.tab.processing": {"tr": "İşleme", "en": "Processing"},
    "dash.analysis.xrd.tab.run": {"tr": "Çalıştır", "en": "Run"},
    "dash.analysis.xrd.workflow_guide.title": {"tr": "İş Akışı Rehberi", "en": "Workflow Guide"},
    "dash.analysis.xrd.workflow_guide.intro": {
        "tr": "Bu sayfa çalışma alanı verisinde sunucu tarafı XRD analizi çalıştırır.",
        "en": "This page runs server-side XRD analysis on workspace data.",
    },
    "dash.analysis.xrd.workflow_guide.step1": {
        "tr": "Kurulum’da uygun veri setini seçin; eksen onayı ve dalga boyu incelemesini tamamlayın.",
        "en": "In Setup, pick an eligible dataset; complete axis confirmation and wavelength review.",
    },
    "dash.analysis.xrd.workflow_guide.step2": {
        "tr": "İşleme’de ön işleme ve eşleştirme parametrelerini ayarlayın; gerektiğinde preset veya Geri Al / İleri Al / Sıfırla kullanın.",
        "en": "In Processing, tune preprocessing and matching; use presets or Undo / Redo / Reset as needed.",
    },
    "dash.analysis.xrd.workflow_guide.step3": {
        "tr": "Çalıştır’da analizi başlatın; özet, doğrulama, grafik ve literatürü sonuç sütununda inceleyin.",
        "en": "In Run, start analysis; review summary, validation, figure, and literature in the results column.",
    },
    "dash.analysis.xrd.workflow_guide.step4": {
        "tr": "Aday faz seçicisi ile grafik üzerinde kanıt katmanlarını doğrulayın.",
        "en": "Use the candidate selector to verify evidence layers on the figure.",
    },
    "dash.analysis.xrd.raw_quality.card_title": {"tr": "Ham Veri Kalitesi", "en": "Raw Data Quality"},
    "dash.analysis.xrd.raw_quality.card_hint": {"tr": "Çalıştırmadan önce veri setinin sağlamlığını değerlendirin.", "en": "Assess dataset sanity before running analysis."},
    "dash.analysis.xrd.raw_quality.pick_dataset": {"tr": "Kalite bilgisi için bir veri seti seçin.", "en": "Select a dataset to see quality information."},
    "dash.analysis.xrd.raw_quality.load_failed": {"tr": "Kalite yüklenemedi: {error}", "en": "Failed to load quality: {error}"},
    "dash.analysis.xrd.raw_quality.empty_missing_series": {"tr": "Veri yok veya eksen/sinyal kolonları çıkarılamadı.", "en": "No data or axis/signal columns could not be extracted."},
    "dash.analysis.xrd.raw_quality.empty_too_few_points": {"tr": "Kalite bilgisi için yeterli veri noktası yok.", "en": "Not enough data points for quality information."},
    "dash.analysis.xrd.raw_quality.stat_points": {"tr": "Nokta sayısı: {n:,}", "en": "Points: {n:,}"},
    "dash.analysis.xrd.raw_quality.stat_axis_range": {"tr": "Eksen aralığı: {a0:.3f} – {a1:.3f} {u}", "en": "Axis range: {a0:.3f} – {a1:.3f} {u}"},
    "dash.analysis.xrd.raw_quality.stat_signal_range": {"tr": "Sinyal aralığı: {s0:.4f} – {s1:.4f} {u}", "en": "Signal range: {s0:.4f} – {s1:.4f} {u}"},
    "dash.analysis.xrd.raw_quality.stat_missing": {"tr": "Eksik/geçersiz nokta: {n}", "en": "Missing/invalid points: {n}"},
    "dash.analysis.xrd.raw_quality.stat_spacing_cv": {"tr": "Aralık düzensizliği (CV): {cv}", "en": "Spacing irregularity (CV): {cv}"},
    "dash.analysis.xrd.raw_quality.stat_edge_drift": {"tr": "Kenar kayması: {drift}", "en": "Edge drift: {drift}"},
    "dash.analysis.xrd.raw_quality.hint.axis_non_monotonic": {"tr": "Eksen tek yönlü değil; sıralamayı gözden geçirin.", "en": "Axis is not monotonic; review ordering."},
    "dash.analysis.xrd.raw_quality.hint.axis_mostly_decreasing": {"tr": "Eksen azalan sırada; XRD için artan eksen beklenir.", "en": "Axis is decreasing; increasing order is expected for XRD."},
    "dash.analysis.xrd.raw_quality.hint.irregular_spacing": {"tr": "Aralık düzensizliği yüksek; örnekleme tutarsızlığı olabilir.", "en": "High spacing irregularity; sampling inconsistency possible."},
    "dash.analysis.xrd.raw_quality.hint.somewhat_irregular_spacing": {"tr": "Aralık düzensizliği hafif.", "en": "Slight spacing irregularity."},
    "dash.analysis.xrd.raw_quality.hint.strong_edge_drift": {"tr": "Güçlü kenar kayması var; baseline ayarlarını kontrol edin.", "en": "Strong edge drift; check baseline settings."},
    "dash.analysis.xrd.raw_quality.hint.moderate_edge_drift": {"tr": "Orta düzey kenar kayması var.", "en": "Moderate edge drift."},
    "dash.analysis.xrd.setup.review_title": {"tr": "Analizden önce", "en": "Before the analysis"},
    "dash.analysis.xrd.setup.review_hint": {
        "tr": "Analizden önce iki şeyi kontrol edin: yatay eksenin 2θ açısı olduğunu ve cihazınızın X-ışını dalga boyunu.",
        "en": "Check two things before the analysis: that the horizontal axis is the 2θ angle, and your instrument's X-ray wavelength.",
    },
    "dash.analysis.xrd.setup.axis_confirm": {"tr": "Yatay eksen 2θ açısı (derece)", "en": "The horizontal axis is the 2θ angle (degrees)"},
    "dash.analysis.xrd.setup.wavelength_label": {"tr": "Dalga boyu (Å)", "en": "Wavelength (Å)"},
    "dash.analysis.xrd.setup.import_warnings": {"tr": "Dosyayla ilgili notlar", "en": "Notes about the file"},
    "dash.analysis.xrd.setup.validation_hint": {"tr": "Veri kontrolü", "en": "Data check"},
    "dash.analysis.xrd.empty_results_hint": {
        "tr": "Kaydedilmiş sonuç yok. Çalıştır sonrası ölçümler burada görünür.",
        "en": "No saved result yet. Metrics appear here after a successful run.",
    },
    "dash.analysis.xrd.summary.card_title": {"tr": "Analiz özeti", "en": "Analysis summary"},
    "dash.analysis.xrd.summary.empty": {"tr": "Özet için önce analiz çalıştırın.", "en": "Run an analysis to populate the summary."},
    "dash.analysis.xrd.summary.dataset_label": {"tr": "Veri seti", "en": "Dataset"},
    "dash.analysis.xrd.summary.sample_label": {"tr": "Numune", "en": "Sample"},
    "dash.analysis.xrd.summary.instrument_label": {"tr": "Enstrüman", "en": "Instrument"},
    "dash.analysis.xrd.summary.vendor_label": {"tr": "Üretici", "en": "Vendor"},
    "dash.analysis.xrd.quality.card_title": {"tr": "Doğrulama ve kalite", "en": "Validation and quality"},
    "dash.analysis.xrd.quality.empty": {"tr": "Kalite ayrıntıları ilk sonuçtan sonra görünür.", "en": "Quality details appear after the first result."},
    "dash.analysis.xrd.quality.status_label": {"tr": "Durum", "en": "Status"},
    "dash.analysis.xrd.quality.warnings_label": {"tr": "Uyarılar", "en": "Warnings"},
    "dash.analysis.xrd.quality.issues_label": {"tr": "Sorunlar", "en": "Issues"},
    "dash.analysis.xrd.quality.checks_title": {"tr": "Teknik doğrulama ayrıntıları", "en": "Technical validation details"},
    "dash.analysis.xrd.raw_metadata.card_title": {"tr": "Ham üst veri", "en": "Raw metadata"},
    "dash.analysis.xrd.raw_metadata.empty": {"tr": "Üst veri yok.", "en": "No metadata available."},
    "dash.analysis.xrd.raw_metadata.user_section": {"tr": "Kullanıcı alanları", "en": "User-facing fields"},
    "dash.analysis.xrd.raw_metadata.technical_section": {"tr": "Teknik üst veri", "en": "Technical metadata"},
    "dash.analysis.xrd.figure.btn_snapshot": {"tr": "Anlık görüntü", "en": "Snapshot"},
    "dash.analysis.xrd.figure.btn_report": {"tr": "Rapor grafiği", "en": "Report figure"},
    "dash.analysis.xrd.figure.snapshot_ok": {"tr": "Anlık görüntü kaydedildi: {figure_key}", "en": "Snapshot saved: {figure_key}"},
    "dash.analysis.xrd.figure.report_ok": {"tr": "Rapor grafiği güncellendi: {figure_key}", "en": "Report figure updated: {figure_key}"},
    "dash.analysis.xrd.figure.artifact_skip": {"tr": "Şekil kaydı atlandı: {reason}", "en": "Figure not saved: {reason}"},
    "dash.analysis.xrd.figure.artifact_error": {"tr": "Şekil kaydı başarısız: {reason}", "en": "Could not save figure: {reason}"},
    "dash.analysis.xrd.figure.artifacts_none": {"tr": "Bu sonuç için henüz kayıtlı şekil yok", "en": "No figures registered for this result yet"},
    "dash.analysis.xrd.figure.artifacts_title": {"tr": "Kayıtlı şekiller", "en": "Saved figures"},
    "dash.analysis.xrd.figure.artifacts_primary": {"tr": "Rapor grafiği: {label}", "en": "Report figure: {label}"},
    "dash.analysis.xrd.figure.artifacts_primary_none": {"tr": "Rapor grafiği henüz kaydedilmedi", "en": "No primary report figure registered yet"},
    "dash.analysis.xrd.figure.artifacts_details_summary": {
        "tr": "Şekil ekleri (anlık görüntüler ve rapor)",
        "en": "Saved figures & keys",
    },
    "dash.analysis.xrd.figure.artifacts_registry_summary": {
        "tr": "Kayıt durumu ve şekil anahtarları",
        "en": "Keys & registration details",
    },
    "dash.analysis.xrd.figure.artifacts_keys_heading": {"tr": "Kayıtlı anahtarlar ({n})", "en": "Registered keys ({n})"},
    "dash.analysis.xrd.figure.artifacts_empty": {"tr": "Henüz ek şekil anahtarı yok", "en": "No additional figure keys yet"},
    "dash.analysis.xrd.figure.artifacts_status": {"tr": "Durum: {status}", "en": "Status: {status}"},
    "dash.analysis.xrd.figure.artifacts_error": {"tr": "Hata: {err}", "en": "Error: {err}"},
    "dash.analysis.xrd.figure.artifacts_previews_heading": {"tr": "Önizlemeler", "en": "Previews"},
    "dash.analysis.xrd.figure.artifacts_preview_missing": {"tr": "Önizleme yok", "en": "No preview"},
    "dash.analysis.xrd.figure.artifacts_previews_truncated": {"tr": "Altta {n} anahtar daha listeleniyor", "en": "{n} more keys listed below"},
    "dash.analysis.xrd.figure.overlay_label": {"tr": "Grafik üstü faz", "en": "Overlay on chart"},
    "dash.analysis.xrd.figure.peaks": {"tr": "Tespit edilen pikler", "en": "Detected peaks"},
    "dash.analysis.xrd.figure.matched_observed": {"tr": "Eşleşen gözlenen", "en": "Matched observed"},
    "dash.analysis.xrd.figure.matched_reference": {"tr": "Eşleşen referans", "en": "Matched reference"},
    "dash.analysis.xrd.figure.unmatched_observed": {"tr": "Eşleşmeyen gözlenen", "en": "Unmatched observed"},
    "dash.analysis.xrd.figure.unmatched_reference": {"tr": "Eşleşmeyen referans", "en": "Unmatched reference"},
    "dash.analysis.xrd.figure.selected_candidate": {"tr": "Seçili aday: {name}", "en": "Selected candidate: {name}"},
    "dash.analysis.xrd.section.top_match": {"tr": "En iyi aday özeti", "en": "Top candidate summary"},
    "dash.analysis.xrd.top_match.empty": {"tr": "Üst aday özeti için sonuç gerekli.", "en": "A saved result is required for the top-candidate summary."},
    "dash.analysis.xrd.top_match.rejected": {"tr": "Eşik altında veya reddedildi", "en": "Below threshold or rejected"},
    "dash.analysis.xrd.hero.formula": {"tr": "Formül", "en": "Formula"},
    "dash.analysis.xrd.hero.score": {"tr": "Skor", "en": "Score"},
    "dash.analysis.xrd.hero.confidence": {"tr": "Güven bandı", "en": "Confidence band"},
    "dash.analysis.xrd.processing.match_metric": {"tr": "Eşleşme metriği: {raw}", "en": "Match metric: {raw}"},
    "dash.analysis.xrd.hero.provider": {"tr": "Sağlayıcı", "en": "Provider"},
    "dash.analysis.xrd.hero.package": {"tr": "Paket", "en": "Package"},
    "dash.analysis.xrd.hero.shared_peaks": {"tr": "Ortak pikler", "en": "Shared peaks"},
    "dash.analysis.xrd.hero.weighted_overlap": {"tr": "Ağırlıklı örtüşme", "en": "Weighted overlap"},
    "dash.analysis.xrd.hero.coverage": {"tr": "Kapsam", "en": "Coverage"},
    "dash.analysis.xrd.hero.mean_delta": {"tr": "Ortalama Δ2θ", "en": "Mean Δ2θ"},
    "dash.analysis.xrd.table.shared_peaks": {"tr": "Ortak pik", "en": "Shared peaks"},
    "dash.analysis.xrd.table.mean_delta": {"tr": "Ort. Δ2θ", "en": "Mean Δ2θ"},
    "dash.analysis.xrd.table.coverage": {"tr": "Kapsam", "en": "Coverage"},
    "dash.analysis.xrd.table.overlap": {"tr": "Örtüşme", "en": "Overlap"},
    "dash.analysis.xrd.presets.title": {"tr": "XRD ön ayarları", "en": "XRD presets"},
    "dash.analysis.xrd.presets.help.overview": {
        "tr": "İşlem taslağını ve şablon kimliğini kaydedin veya yükleyin.",
        "en": "Save or load the processing draft and workflow template id.",
    },
    "dash.analysis.xrd.presets.select_label": {"tr": "Ön ayar", "en": "Preset"},
    "dash.analysis.xrd.presets.load_btn": {"tr": "Yükle", "en": "Load"},
    "dash.analysis.xrd.presets.delete_btn": {"tr": "Sil", "en": "Delete"},
    "dash.analysis.xrd.presets.save_name_label": {"tr": "Yeni ad", "en": "New name"},
    "dash.analysis.xrd.presets.save_name_placeholder": {"tr": "ör. laboratuvar varsayılanı", "en": "e.g. lab default"},
    "dash.analysis.xrd.presets.save_btn": {"tr": "Kaydet", "en": "Save"},
    "dash.analysis.xrd.presets.saveas_btn": {"tr": "Farklı kaydet", "en": "Save as"},
    "dash.analysis.xrd.presets.save_hint": {"tr": "Kaydet, seçili ön adı günceller.", "en": "Save updates the selected preset name."},
    "dash.analysis.xrd.presets.caption": {"tr": "{analysis_type}: {count}/{max_count} ön ayar", "en": "{analysis_type}: {count}/{max_count} presets"},
    "dash.analysis.xrd.presets.list_failed": {"tr": "Ön ayar listesi yüklenemedi: {error}", "en": "Could not list presets: {error}"},
    "dash.analysis.xrd.presets.select_required": {"tr": "Bir ön ayar seçin.", "en": "Select a preset."},
    "dash.analysis.xrd.presets.load_failed": {"tr": "Ön ayar yüklenemedi: {error}", "en": "Could not load preset: {error}"},
    "dash.analysis.xrd.presets.loaded": {"tr": "Yüklendi: {preset}", "en": "Loaded preset {preset}."},
    "dash.analysis.xrd.presets.save_name_required": {"tr": "Kayıt adı gerekli.", "en": "Save name is required."},
    "dash.analysis.xrd.presets.saved": {"tr": "Kaydedildi: {preset} ({template})", "en": "Saved preset {preset} ({template})."},
    "dash.analysis.xrd.presets.save_failed": {"tr": "Kayıt başarısız: {error}", "en": "Save failed: {error}"},
    "dash.analysis.xrd.presets.delete_failed": {"tr": "Silme başarısız: {error}", "en": "Delete failed: {error}"},
    "dash.analysis.xrd.presets.deleted": {"tr": "Silindi: {preset}", "en": "Deleted preset {preset}."},
    "dash.analysis.xrd.presets.loaded_line": {"tr": "Yüklü ön ayar: {preset}", "en": "Loaded preset: {preset}"},
    "dash.analysis.xrd.presets.dirty_no_baseline": {"tr": "Ön ayar temeli yok", "en": "No preset baseline"},
    "dash.analysis.xrd.presets.clean": {"tr": "Ön ayarla uyumlu", "en": "Matches loaded preset"},
    "dash.analysis.xrd.presets.dirty": {"tr": "Ön ayardan farklı", "en": "Differs from loaded preset"},
    "dash.analysis.xrd.processing.history_title": {"tr": "İşlem geçmişi", "en": "Processing history"},
    "dash.analysis.xrd.processing.history_hint": {
        "tr": "Geri Al / İleri Al yalnızca İşleme sekmesindeki taslağı etkiler.",
        "en": "Undo / Redo affect the Processing tab draft only.",
    },
    "dash.analysis.xrd.processing.undo_btn": {"tr": "Geri al", "en": "Undo"},
    "dash.analysis.xrd.processing.redo_btn": {"tr": "İleri al", "en": "Redo"},
    "dash.analysis.xrd.processing.reset_btn": {"tr": "Varsayılanlara sıfırla", "en": "Reset to defaults"},
    "dash.analysis.xrd.processing.history_status_undo": {"tr": "Geri alındı.", "en": "Undid last change."},
    "dash.analysis.xrd.processing.history_status_redo": {"tr": "İleri alındı.", "en": "Redid change."},
    "dash.analysis.xrd.processing.history_status_reset": {"tr": "Varsayılanlara dönüldü.", "en": "Reset to defaults."},
    "dash.analysis.xrd.axis.card_title": {"tr": "Eksen normalizasyonu", "en": "Axis normalization"},
    "dash.analysis.xrd.axis.hint": {"tr": "Sıralama, yinelenenleri kaldırma ve aralık penceresi.", "en": "Sort, deduplicate, and axis window."},
    "dash.analysis.xrd.axis.sort": {"tr": "Ekseni sırala", "en": "Sort axis"},
    "dash.analysis.xrd.axis.dedup": {"tr": "Yinelenen modu", "en": "Deduplicate mode"},
    "dash.analysis.xrd.axis.min": {"tr": "Eksen min", "en": "Axis min"},
    "dash.analysis.xrd.axis.max": {"tr": "Eksen max", "en": "Axis max"},
    "dash.analysis.xrd.smoothing.card_title": {"tr": "Yumuşatma", "en": "Smoothing"},
    "dash.analysis.xrd.smoothing.hint": {
        "tr": "Savitzky–Golay veya hareketli ortalama. Pencereler °2θ cinsindendir; her adım aralığında aynı fiziksel genişliği korur.",
        "en": "Savitzky–Golay or moving average. Windows are in °2θ, so they keep the same physical width at any step size.",
    },
    "dash.analysis.xrd.smoothing.method": {"tr": "Yöntem", "en": "Method"},
    "dash.analysis.xrd.smoothing.window": {"tr": "Pencere (°2θ)", "en": "Window (°2θ)"},
    "dash.analysis.xrd.smoothing.polyorder": {"tr": "Polinom derecesi", "en": "Polynomial order"},
    "dash.analysis.xrd.smoothing.savgol": {"tr": "Savitzky–Golay", "en": "Savitzky–Golay"},
    "dash.analysis.xrd.smoothing.moving_average": {"tr": "Hareketli ortalama", "en": "Moving average"},
    "dash.analysis.xrd.baseline.card_title": {"tr": "Taban çizgisi", "en": "Baseline"},
    "dash.analysis.xrd.baseline.hint": {"tr": "Yuvarlanan minimum, doğrusal veya AsLS.", "en": "Rolling minimum, linear, or AsLS."},
    "dash.analysis.xrd.baseline.method": {"tr": "Yöntem", "en": "Method"},
    "dash.analysis.xrd.baseline.window": {"tr": "Pencere (°2θ)", "en": "Baseline window (°2θ)"},
    "dash.analysis.xrd.baseline.smoothing_window": {"tr": "Yumuşatma penceresi (°2θ)", "en": "Smoothing window (°2θ)"},
    "dash.analysis.xrd.baseline.rolling": {"tr": "Yuvarlanan minimum", "en": "Rolling minimum"},
    "dash.analysis.xrd.baseline.linear": {"tr": "Doğrusal", "en": "Linear"},
    "dash.analysis.xrd.baseline.asls": {"tr": "AsLS (asimetrik en küçük kareler)", "en": "AsLS (asymmetric least squares)"},
    "dash.analysis.xrd.baseline.lam": {"tr": "λ (yumuşaklık)", "en": "λ (smoothness)"},
    "dash.analysis.xrd.baseline.asymmetry": {"tr": "p (asimetri)", "en": "p (asymmetry)"},
    "dash.analysis.xrd.scherrer.card_title": {"tr": "Scherrer kristalit boyutu", "en": "Scherrer crystallite size"},
    "dash.analysis.xrd.scherrer.hint": {
        "tr": "İsteğe bağlı Scherrer tahmini; dalga boyu ve varsayımlar kaydedilir.",
        "en": "Optional Scherrer estimate; wavelength and assumptions are recorded.",
    },
    "dash.analysis.xrd.scherrer.enabled": {"tr": "Scherrer hesapla", "en": "Compute Scherrer"},
    "dash.analysis.xrd.scherrer.shape_factor": {"tr": "Şekil faktörü K", "en": "Shape factor K"},
    "dash.analysis.xrd.scherrer.instrumental_fwhm": {
        "tr": "Cihaz FWHM (2θ°, boş = düzeltme yok)",
        "en": "Instrumental FWHM (2θ°, blank = no correction)",
    },
    "dash.analysis.xrd.matching_blocked": {
        "tr": "Eşleştirme engellendi: {reason}",
        "en": "Matching blocked: {reason}",
    },
    "dash.analysis.xrd.wavelength_gate_line": {
        "tr": "Dalga boyu süzgeci: {candidates} aday, {peaks} tepe hariç tutuldu.",
        "en": "Wavelength gate: {candidates} candidates, {peaks} peaks excluded.",
    },
    "dash.analysis.xrd.scherrer.summary_line": {
        "tr": "Scherrer: {count} tepe hesaplandı, medyan {median} (K={k}, λ={wavelength} Å).",
        "en": "Scherrer: {count} peaks computed, median {median} (K={k}, lambda={wavelength} angstrom).",
    },
    "dash.analysis.xrd.scherrer.assumptions_line": {
        "tr": "FWHM birimi: {fwhm}; cihaz genişlemesi: {instrumental}.",
        "en": "FWHM units: {fwhm}; instrumental broadening: {instrumental}.",
    },
    "dash.analysis.xrd.scherrer.withheld_line": {
        "tr": "Scherrer tutuldu: {reason}",
        "en": "Scherrer withheld: {reason}",
    },
    "dash.analysis.xrd.peak.card_title": {"tr": "Tepe algılama", "en": "Peak detection"},
    "dash.analysis.xrd.peak.hint": {"tr": "scipy.find_peaks parametreleri.", "en": "scipy.find_peaks parameters."},
    "dash.analysis.xrd.peak.prominence": {"tr": "Belirginlik", "en": "Prominence"},
    "dash.analysis.xrd.peak.distance": {"tr": "Min. mesafe (°2θ)", "en": "Min distance (°2θ)"},
    "dash.analysis.xrd.peak.width": {"tr": "Min. genişlik (nokta)", "en": "Min width (points)"},
    "dash.analysis.xrd.peak.max_peaks": {"tr": "Maks. tepe", "en": "Max peaks"},
    "dash.analysis.xrd.match.card_title": {"tr": "XRD eşleştirme", "en": "XRD matching"},
    "dash.analysis.xrd.match.hint": {"tr": "Tolerans ve skor eşiği.", "en": "Tolerance and score thresholds."},
    "dash.analysis.xrd.match.metric": {"tr": "Metrik", "en": "Metric"},
    "dash.analysis.xrd.match.tolerance": {"tr": "Tolerans (°)", "en": "Tolerance (deg)"},
    "dash.analysis.xrd.match.top_n": {"tr": "Üst N", "en": "Top N"},
    "dash.analysis.xrd.match.minimum_score": {"tr": "Minimum skor", "en": "Minimum score"},
    "dash.analysis.xrd.match.intensity_weight": {"tr": "Yoğunluk ağırlığı", "en": "Intensity weight"},
    "dash.analysis.xrd.match.major_fraction": {"tr": "Ana tepe oranı", "en": "Major peak fraction"},
    "dash.analysis.xrd.plot.card_title": {"tr": "Grafik ayarları", "en": "Plot settings"},
    "dash.analysis.xrd.plot.hint": {"tr": "Sonuç grafiği katmanları ve etiketler.", "en": "Result figure layers and labels."},
    "dash.analysis.xrd.plot.advanced_title": {"tr": "Gelişmiş grafik", "en": "Advanced plot"},
    "dash.analysis.xrd.plot.show_peak_labels": {"tr": "Tepe etiketleri", "en": "Peak labels"},
    "dash.analysis.xrd.plot.label_density": {"tr": "Etiket yoğunluğu", "en": "Label density"},
    "dash.analysis.xrd.plot.max_labels": {"tr": "Maks. etiket", "en": "Max labels"},
    "dash.analysis.xrd.plot.min_intensity_ratio": {"tr": "Min. yoğunluk oranı", "en": "Min intensity ratio"},
    "dash.analysis.xrd.plot.marker_size": {"tr": "İşaret boyutu", "en": "Marker size"},
    "dash.analysis.xrd.plot.label_pos_precision": {"tr": "Konum hassasiyeti", "en": "Position precision"},
    "dash.analysis.xrd.plot.label_int_precision": {"tr": "Yoğunluk hassasiyeti", "en": "Intensity precision"},
    "dash.analysis.xrd.plot.show_matched": {"tr": "Eşleşen katmanlar", "en": "Matched layers"},
    "dash.analysis.xrd.plot.show_unmatched_obs": {"tr": "Eşleşmeyen gözlenen", "en": "Unmatched observed"},
    "dash.analysis.xrd.plot.show_unmatched_ref": {"tr": "Eşleşmeyen referans", "en": "Unmatched reference"},
    "dash.analysis.xrd.plot.show_connectors": {"tr": "Bağlayıcı çizgiler", "en": "Connector lines"},
    "dash.analysis.xrd.plot.show_match_labels": {"tr": "Eşleşme etiketleri", "en": "Match labels"},
    "dash.analysis.xrd.plot.style_preset": {"tr": "Stil", "en": "Style preset"},
    "dash.analysis.xrd.plot.x_lock": {"tr": "X aralığı kilidi", "en": "Lock X range"},
    "dash.analysis.xrd.plot.x_min": {"tr": "X min", "en": "X min"},
    "dash.analysis.xrd.plot.x_max": {"tr": "X max", "en": "X max"},
    "dash.analysis.xrd.plot.y_lock": {"tr": "Y aralığı kilidi", "en": "Lock Y range"},
    "dash.analysis.xrd.plot.y_min": {"tr": "Y min", "en": "Y min"},
    "dash.analysis.xrd.plot.y_max": {"tr": "Y max", "en": "Y max"},
    "dash.analysis.xrd.plot.log_y": {"tr": "Log Y", "en": "Log Y"},
    "dash.analysis.xrd.plot.line_width": {"tr": "Çizgi kalınlığı", "en": "Line width"},
    "dash.analysis.xrd.plot.advanced_section": {"tr": "Grafik görünümü (gelişmiş)", "en": "Plot appearance (advanced)"},
    "dash.analysis.xrd.plot.advanced_hint": {
        "tr": "Katmanlar, eşleşme bindirmeleri ve eksen seçenekleri.",
        "en": "Layers, match overlays, and axis options.",
    },
    "dash.analysis.xrd.plot.show_intermediate": {
        "tr": "Yumuşatılmış ve taban çizgisi izlerini göster",
        "en": "Show smoothed & baseline traces",
    },
    "dash.analysis.xrd.plot.density.smart": {"tr": "Akıllı", "en": "Smart"},
    "dash.analysis.xrd.plot.density.all": {"tr": "Tümü", "en": "All"},
    "dash.analysis.xrd.plot.density.selected": {"tr": "Seçili", "en": "Selected"},
    "dash.analysis.xrd.plot.style.color_shape": {"tr": "Renk + şekil", "en": "Color + shape"},
    "dash.analysis.xrd.plot.style.color_only": {"tr": "Yalnız renk", "en": "Color only"},
    "dash.analysis.xrd.plot.style.shape_only": {"tr": "Yalnız şekil", "en": "Shape only"},
    "dash.analysis.label.midpoint": {"tr": "Orta nokta", "en": "Midpoint"},
    "dash.analysis.label.onset": {"tr": "Başlangıç", "en": "Onset"},
    "dash.analysis.label.endset": {"tr": "Bitiş", "en": "Endset"},
    "dash.analysis.label.area": {"tr": "Alan", "en": "Area"},
    "dash.analysis.label.dcp": {"tr": "dCp", "en": "dCp"},
    "dash.analysis.dsc.label.delta_cp_j_g_k": {
        "tr": "ΔCp birimi: J/(g·K) (β ile düzeltilmiş)",
        "en": "ΔCp units: J/(g·K) (β-corrected)",
    },
    "dash.analysis.dsc.label.delta_cp_legacy": {
        "tr": "ΔCp: bilinmeyen temel — eski sonuç, J/(g·K) olarak gösterilemez",
        "en": "ΔCp: unknown basis — legacy result, not shown as J/(g·K)",
    },
    "dash.analysis.dsc.label.step_height": {
        "tr": "ΔCp düzeltilmedi; bu bir basamak yüksekliğidir ({unit})",
        "en": "ΔCp not corrected; this is a step height ({unit})",
    },
    "dash.analysis.dsc.label.enthalpy_j_g": {
        "tr": "Entalpi (J/g)",
        "en": "Enthalpy (J/g)",
    },
    "dash.analysis.label.fwhm": {"tr": "FWHM", "en": "FWHM"},
    "dash.analysis.label.height": {"tr": "Yükseklik", "en": "Height"},
    "dash.analysis.label.mass_loss": {"tr": "Kütle kaybı", "en": "Mass Loss"},
    "dash.analysis.label.residual": {"tr": "Kalıntı", "en": "Residual"},
    "dash.analysis.label.peak_n": {"tr": "Tepe {n}", "en": "Peak {n}"},
    "dash.analysis.label.step_n": {"tr": "Adım {n}", "en": "Step {n}"},
    "dash.analysis.label.match_n": {"tr": "Eşleşme {n}", "en": "Match {n}"},
    "dash.analysis.label.candidate_n": {"tr": "Aday {n}", "en": "Candidate {n}"},
    "dash.analysis.label.glass_transition_n": {"tr": "Cam geçişi {n}", "en": "Glass Transition {n}"},
    "dash.analysis.label.candidate": {"tr": "Aday", "en": "Candidate"},
    "dash.analysis.label.score": {"tr": "Skor", "en": "Score"},
    "dash.analysis.label.peak_overlap": {"tr": "Tepe örtüşmesi", "en": "Peak Overlap"},
    "dash.analysis.label.provider": {"tr": "Sağlayıcı", "en": "Provider"},
    "dash.analysis.label.phase": {"tr": "Faz", "en": "Phase"},
    "dash.analysis.label.formula": {"tr": "Formül", "en": "Formula"},
    "dash.analysis.label.package": {"tr": "Paket", "en": "Package"},
    "dash.analysis.match_ref.material_class": {"tr": "Malzeme sınıfı", "en": "Material class"},
    "dash.analysis.match_ref.formula_source": {"tr": "Formül kaynağı", "en": "Formula source"},
    "dash.analysis.match_ref.formula_from_rruff_species": {
        "tr": "RRUFF'ın bu mineral türü için verdiği ideal formül; ölçülen numunenin analizi değil",
        "en": "RRUFF ideal formula of the mineral species, not an analysis of this specimen",
    },
    "dash.analysis.match_ref.formula_from_polymer": {
        "tr": "polimerin tekrar birimi",
        "en": "polymer repeat unit",
    },
    "dash.analysis.match_ref.formula_from_rruff_sample": {
        "tr": "aynı RRUFF numunesinin Raman/IR kaydından",
        "en": "from the Raman/IR record of the same RRUFF sample",
    },
    "dash.analysis.match_ref.space_group": {"tr": "Uzay grubu", "en": "Space group"},
    "dash.analysis.match_ref.origin": {"tr": "Desen kaynağı", "en": "Pattern origin"},
    "dash.analysis.match_ref.origin.measured": {"tr": "Ölçülmüş desen", "en": "Measured pattern"},
    "dash.analysis.match_ref.origin.simulated_experimental": {
        "tr": "Deneysel kristal yapıdan simüle",
        "en": "Simulated from an experimental crystal structure",
    },
    "dash.analysis.match_ref.origin.simulated_dft": {
        "tr": "DFT ile hesaplanmış yapıdan simüle",
        "en": "Simulated from a DFT-computed structure",
    },
    "dash.analysis.match_ref.ehull": {"tr": "Kararlılık (E hull)", "en": "Stability (E above hull)"},
    "dash.analysis.match_ref.ehull_value": {"tr": "{value} eV/atom", "en": "{value} eV/atom"},
    "dash.analysis.match_ref.laser": {"tr": "Lazer", "en": "Laser"},
    "dash.analysis.match_ref.source_organization": {"tr": "Spektrum kaynağı", "en": "Spectrum source"},
    "dash.analysis.match_ref.source_citation": {"tr": "Kaynağın atfı", "en": "Cite the source as"},
    "dash.analysis.match_ref.source_record": {"tr": "Kaynak kayıt", "en": "Source record"},
    "dash.analysis.match_ref.open_record": {"tr": "Kaydı aç", "en": "Open record"},
    "dash.analysis.label.shared_peaks": {"tr": "Ortak tepeler", "en": "Shared Peaks"},
    "dash.analysis.section.glass_transitions": {"tr": "Cam geçişleri", "en": "Glass Transitions"},
    "dash.analysis.section.detected_peaks": {"tr": "Algılanan tepeler", "en": "Detected Peaks"},
    "dash.analysis.section.detected_steps": {"tr": "Algılanan adımlar", "en": "Detected Steps"},
    "dash.analysis.section.step_table": {"tr": "Adım veri tablosu", "en": "Step Data Table"},
    "dash.analysis.section.detected_events": {"tr": "Algılanan olaylar", "en": "Detected Events"},
    "dash.analysis.section.library_matches": {"tr": "Kütüphane eşleşmeleri", "en": "Library Matches"},
    "dash.analysis.section.phase_candidates": {"tr": "Faz adayları", "en": "Phase Candidates"},
    "dash.analysis.state.not_detected": {"tr": "Algılanmadı.", "en": "Not detected."},
    "dash.analysis.state.no_peaks": {"tr": "Tepe algılanmadı.", "en": "No peaks detected."},
    "dash.analysis.state.no_steps": {"tr": "Adım algılanmadı.", "en": "No steps detected."},
    "dash.analysis.state.no_step_data": {"tr": "Adım verisi yok.", "en": "No step data."},
    "dash.analysis.state.more_transitions": {"tr": "... ve {n} ek geçiş.", "en": "... and {n} more transition(s)."},
    "dash.analysis.figure.axis_temperature_c": {"tr": "Sıcaklık (°C)", "en": "Temperature (C)"},
    "dash.analysis.figure.axis_heat_flow": {"tr": "Isı akışı (a.b.)", "en": "Heat Flow (a.u.)"},
    "dash.analysis.figure.axis_mass_pct": {"tr": "Kütle (%)", "en": "Mass (%)"},
    "dash.analysis.figure.axis_dtg": {"tr": "DTG (%/°C)", "en": "DTG (%/C)"},
    "dash.analysis.figure.legend_raw_signal": {"tr": "Ham sinyal", "en": "Raw Signal"},
    "dash.analysis.figure.legend_smoothed": {"tr": "Yumuşatılmış", "en": "Smoothed"},
    "dash.analysis.figure.legend_baseline": {"tr": "Taban çizgisi", "en": "Baseline"},
    "dash.analysis.figure.legend_corrected": {"tr": "Düzeltilmiş", "en": "Corrected"},
    "dash.analysis.figure.title_dsc": {"tr": "DSC — {name}", "en": "DSC - {name}"},
    "dash.analysis.figure.title_tga": {"tr": "TGA — {name}", "en": "TGA - {name}"},
    "dash.analysis.figure.annot_tg": {"tr": "Tg {v}", "en": "Tg {v}"},
    "dash.analysis.figure.annot_on": {"tr": "Baş {v}", "en": "On {v}"},
    "dash.analysis.figure.annot_end": {"tr": "Son {v}", "en": "End {v}"},
    "dash.analysis.figure.legend_raw_mass": {"tr": "Ham kütle", "en": "Raw Mass"},
    "dash.analysis.figure.legend_smoothed_mass": {"tr": "Yumuşatılmış kütle", "en": "Smoothed Mass"},
    "dash.analysis.dsc.title": {"tr": "DSC analizi", "en": "DSC Analysis"},
    "dash.analysis.dsc.caption": {
        "tr": "Erime, kristalleşme ve camsı geçiş gibi ısıl olayları DSC eğrinizden bulun.",
        "en": "Find thermal events such as melting, crystallization and the glass transition in your DSC curve.",
    },
    "dash.analysis.dsc.run_btn": {"tr": "DSC analizini çalıştır", "en": "Run DSC Analysis"},
    "dash.analysis.dsc.empty_import": {"tr": "Önce bir DSC dosyası içe aktarın.", "en": "Import a DSC file first."},
    "dash.analysis.dsc.workflow_fallback": {"tr": "DSC analiz iş akışı.", "en": "DSC analysis workflow."},
    "dash.analysis.dsc.baseline": {"tr": "Taban çizgisi: {detail}", "en": "Baseline: {detail}"},
    "dash.analysis.dsc.peak_detection": {"tr": "Tepe algılama: {detail}", "en": "Peak Detection: {detail}"},
    "dash.analysis.dsc.tg_detection": {"tr": "Tg algılama: {detail}", "en": "Tg Detection: {detail}"},
    "dash.analysis.dsc.sign_convention": {"tr": "İşaret anlaşması: {detail}", "en": "Sign Convention: {detail}"},
    "dash.analysis.dsc.template.dsc.general.label": {"tr": "Genel DSC", "en": "General DSC"},
    "dash.analysis.dsc.template.dsc.polymer_tg.label": {"tr": "Polimer Tg", "en": "Polymer Tg"},
    "dash.analysis.dsc.template.dsc.polymer_melting_crystallization.label": {
        "tr": "Polimer erime/kristalleşme",
        "en": "Polymer Melting/Crystallization",
    },
    "dash.analysis.dsc.template.dsc.general.desc": {
        "tr": "Genel DSC: Savitzky-Golay yumuşatma, ASLS taban çizgisi, çift yönlü tepe algılama, otomatik Tg algılama.",
        "en": "General DSC: Savitzky-Golay smoothing, ASLS baseline, peak detection (both directions), automatic Tg detection.",
    },
    "dash.analysis.dsc.template.dsc.polymer_tg.desc": {
        "tr": "Polimer Tg: Daha net cam geçişi için daha geniş yumuşatma penceresi, ASLS taban çizgisi, otomatik Tg algılama.",
        "en": "Polymer Tg: Wider smoothing window for clearer glass transition, ASLS baseline, automatic Tg detection.",
    },
    "dash.analysis.dsc.template.dsc.polymer_melting_crystallization.desc": {
        "tr": "Polimer erime/kristalleşme: Standart yumuşatma, ASLS taban çizgisi, erime ve kristalleşme olayları için tepe algılama.",
        "en": "Polymer Melting/Crystallization: Standard smoothing, ASLS baseline, peak detection for melting and crystallization events.",
    },
    "dash.analysis.dsc.tab.setup": {"tr": "Kurulum", "en": "Setup"},
    "dash.analysis.dsc.tab.processing": {"tr": "İşleme", "en": "Processing"},
    "dash.analysis.dsc.tab.run": {"tr": "Çalıştır", "en": "Run"},
    "dash.analysis.dsc.presets.title": {"tr": "İşleme Presetleri", "en": "Processing Presets"},
    "dash.analysis.dsc.presets.caption": {
        "tr": "{analysis_type} presetleri: {count}/{max_count}",
        "en": "{analysis_type} presets: {count}/{max_count}",
    },
    "dash.analysis.dsc.presets.select_label": {"tr": "Kayıtlı presetler", "en": "Saved Presets"},
    "dash.analysis.dsc.presets.select_placeholder": {"tr": "— Preset seçin —", "en": "— Select preset —"},
    "dash.analysis.dsc.presets.apply_btn": {"tr": "Preseti uygula", "en": "Apply Preset"},
    "dash.analysis.dsc.presets.delete_btn": {"tr": "Preseti sil", "en": "Delete Preset"},
    "dash.analysis.dsc.presets.save_name_label": {"tr": "Yeni preset adı", "en": "New Preset Name"},
    "dash.analysis.dsc.presets.save_name_placeholder": {"tr": "Preset adı", "en": "Preset name"},
    "dash.analysis.dsc.presets.save_btn": {"tr": "Mevcut ayarları kaydet", "en": "Save Current Settings"},
    "dash.analysis.dsc.presets.applied": {
        "tr": "'{preset}' presetinin ayarları uygulandı.",
        "en": "Applied preset '{preset}'.",
    },
    "dash.analysis.dsc.presets.saved": {
        "tr": "'{preset}' presetine kaydedildi ({template}).",
        "en": "Saved preset '{preset}' ({template}).",
    },
    "dash.analysis.dsc.presets.deleted": {
        "tr": "'{preset}' preseti silindi.",
        "en": "Deleted preset '{preset}'.",
    },
    "dash.analysis.dsc.presets.save_failed": {
        "tr": "Preset kaydedilemedi: {error}",
        "en": "Could not save preset: {error}",
    },
    "dash.analysis.dsc.presets.delete_failed": {
        "tr": "Preset silinemedi: {error}",
        "en": "Could not delete preset: {error}",
    },
    "dash.analysis.dsc.presets.apply_failed": {
        "tr": "Preset uygulanamadı: {error}",
        "en": "Could not apply preset: {error}",
    },
    "dash.analysis.dsc.presets.list_failed": {
        "tr": "Preset listesi alınamadı: {error}",
        "en": "Could not load presets: {error}",
    },
    "dash.analysis.dsc.presets.save_name_required": {
        "tr": "Preset adı gereklidir.",
        "en": "Preset name is required.",
    },
    "dash.analysis.dsc.presets.select_required": {
        "tr": "Önce bir preset seçin.",
        "en": "Select a preset first.",
    },
    "dash.analysis.dsc.presets.loaded_line": {
        "tr": "Yüklü preset: {preset}",
        "en": "Loaded preset: {preset}",
    },
    "dash.analysis.dsc.presets.dirty_no_baseline": {
        "tr": "Karşılaştırılacak yüklü preset yok",
        "en": "No loaded preset to compare",
    },
    "dash.analysis.dsc.presets.clean": {"tr": "Yüklü preset ile uyumlu", "en": "Matches loaded preset"},
    "dash.analysis.dsc.presets.dirty": {
        "tr": "Yüklü presetten farklı (kaydedilmemiş değişiklikler)",
        "en": "Differs from loaded preset (unsaved changes)",
    },
    "dash.analysis.dsc.presets.help.overview": {
        "tr": "Mevcut işleme ayarlarını adlandırılmış bir preset olarak kaydedin, ardından yeni veri setlerinde tek tıkla yeniden uygulayın. Analiz türü başına en fazla 10 preset.",
        "en": "Save the current processing settings as a named preset, then re-apply them to new datasets with one click. Up to 10 presets per analysis type.",
    },
    "dash.analysis.dsc.smoothing.title": {"tr": "Yumuşatma", "en": "Smoothing"},
    "dash.analysis.dsc.smoothing.method": {"tr": "Yumuşatma yöntemi", "en": "Smoothing Method"},
    "dash.analysis.dsc.smoothing.window": {"tr": "Pencere uzunluğu", "en": "Window Length"},
    "dash.analysis.dsc.smoothing.polyorder": {"tr": "Polinom derecesi", "en": "Polynomial Order"},
    "dash.analysis.dsc.smoothing.sigma": {"tr": "Sigma", "en": "Sigma"},
    "dash.analysis.dsc.smoothing.apply_btn": {"tr": "Yumuşatmayı uygula", "en": "Apply Smoothing"},
    "dash.analysis.dsc.smoothing.applied": {"tr": "Uygulandı", "en": "Applied"},
    "dash.analysis.dsc.smoothing.help.method": {
        "tr": "Savitzky-Golay tepe şeklini korur; Moving Average basit ve hızlıdır; Gaussian en pürüzsüz eğriyi verir.",
        "en": "Savitzky-Golay preserves peak shape; Moving Average is simple and fast; Gaussian gives the smoothest curve.",
    },
    "dash.analysis.dsc.smoothing.help.window": {
        "tr": "Ortalamaya dahil edilen nokta sayısı. Büyük değerler daha fazla yumuşatır ama küçük tepeleri bulanıklaştırır. Tek sayı olmalı; tipik DSC eğrileri için 7-15.",
        "en": "Number of points averaged. Larger values smooth more but can blur small peaks. Must be odd; try 7-15 for typical DSC traces.",
    },
    "dash.analysis.dsc.smoothing.help.polyorder": {
        "tr": "Savitzky-Golay için polinom derecesi. Yüksek dereceler keskin tepeleri korur ancak gürültüyü geri getirebilir. Genellikle 2-4.",
        "en": "Polynomial order for Savitzky-Golay. Higher orders preserve sharp peaks but may re-introduce noise. Usually 2-4.",
    },
    "dash.analysis.dsc.smoothing.help.sigma": {
        "tr": "Gaussian çekirdek genişliği. Büyük sigma = daha güçlü yumuşatma. 1.0-3.0 ile başlayın, taban hâlâ gürültülüyse artırın.",
        "en": "Gaussian kernel width. Larger sigma = stronger smoothing. Start from 1.0-3.0 and raise if baseline noise remains.",
    },
    "dash.analysis.dsc.undo_btn": {"tr": "Geri al", "en": "Undo"},
    "dash.analysis.dsc.redo_btn": {"tr": "Yinele", "en": "Redo"},
    "dash.analysis.dsc.reset_btn": {"tr": "Sıfırla", "en": "Reset"},
    "dash.analysis.dsc.processing.history_hint": {
        "tr": "Yalnızca işleme taslağını (yumuşatma, taban çizgisi, kütle normalizasyonu, tepe algılama, Tg) etkiler; preset seçimi ayrı tutulur.",
        "en": "Affects the processing draft (smoothing, baseline, mass normalization, peak detection, Tg) only; preset selection is kept separate.",
    },
    "dash.analysis.dsc.processing.history_title": {"tr": "İşleme geçmişi", "en": "Processing history"},
    "dash.analysis.dsc.processing.undo_btn": {"tr": "Geri al", "en": "Undo"},
    "dash.analysis.dsc.processing.redo_btn": {"tr": "İleri al", "en": "Redo"},
    "dash.analysis.dsc.processing.reset_btn": {"tr": "Varsayılanlara dön", "en": "Reset to defaults"},
    "dash.analysis.dsc.processing.history_status_undo": {
        "tr": "Önceki işleme taslağı geri yüklendi.",
        "en": "Restored previous processing draft.",
    },
    "dash.analysis.dsc.processing.history_status_redo": {
        "tr": "Sonraki işleme taslağı geri yüklendi.",
        "en": "Restored next processing draft.",
    },
    "dash.analysis.dsc.processing.history_status_reset": {
        "tr": "İşleme varsayılanlarına dönüldü.",
        "en": "Processing reset to defaults.",
    },
    "dash.analysis.dsc.normalization.title": {"tr": "Kütleye göre normalizasyon", "en": "Normalize by mass"},
    "dash.analysis.dsc.normalization.hint": {
        "tr": "Etkinleştirildiğinde DSC sinyali numune kütlesine bölünür. Varsayılan açık durum mevcut analiz davranışını korur.",
        "en": "When enabled, the DSC signal is divided by sample mass. Defaulting to on preserves current analysis behavior.",
    },
    "dash.analysis.dsc.normalization.enable": {"tr": "Numune kütlesine göre normalize et", "en": "Normalize by sample mass"},
    "dash.analysis.dsc.normalization.force": {
        "tr": "Etiketli özgül birimi yine de yeniden normalize et (birimin yanlış olduğunu onaylıyorum)",
        "en": "Re-normalize anyway (I confirm the labelled specific unit is wrong)",
    },
    "dash.analysis.dsc.normalization": {"tr": "Kütle normalizasyonu: {detail}", "en": "Mass normalization: {detail}"},
    "dash.analysis.dsc.normalization.enabled": {"tr": "açık", "en": "enabled"},
    "dash.analysis.dsc.normalization.disabled": {"tr": "kapalı", "en": "disabled"},
    "dash.analysis.dsc.baseline.title": {"tr": "Taban çizgisi", "en": "Baseline"},
    "dash.analysis.dsc.baseline.method": {"tr": "Taban çizgisi yöntemi", "en": "Baseline Method"},
    "dash.analysis.dsc.baseline.lam": {"tr": "Lambda (AsLS / airPLS)", "en": "Lambda (AsLS / airPLS)"},
    "dash.analysis.dsc.baseline.p": {"tr": "Asimetri p (asls)", "en": "Asymmetry p (asls)"},
    "dash.analysis.dsc.baseline.poly_order": {"tr": "Polinom derecesi", "en": "Polynomial order"},
    "dash.analysis.dsc.baseline.max_half_window": {"tr": "Maks. yarım pencere", "en": "Max half-window"},
    "dash.analysis.dsc.baseline.n_anchors": {"tr": "Ankraj sayısı", "en": "Anchor count"},
    "dash.analysis.dsc.baseline.apply_btn": {"tr": "Taban çizgisini uygula", "en": "Apply Baseline"},
    "dash.analysis.dsc.baseline.applied": {"tr": "Uygulandı", "en": "Applied"},
    "dash.analysis.dsc.baseline.help.method": {
        "tr": "İki yönlü (otomatik) tabanı yerel pürüzlülüğe göre seçer; endoterm ve ekzotermleri birlikte korur, varsayılan budur. AsLS, airPLS, SNIP, ModPoly/iModPoly ve Rubberband tek yönlüdür: tabanı alttan sararlar ve aşağı bakan endotermlere çökerler — yalnızca tek yönlü olay içeren eğrilerde kullanın. Linear düz çizgi uydurur; Spline ankraj noktalarıyla uyar.",
        "en": "Two-sided (auto), the default, picks baseline points by local roughness and keeps endotherms and exotherms alike. AsLS, airPLS, SNIP, ModPoly/iModPoly and Rubberband are one-sided: they wrap the signal from below and sink into downward endotherms — use them only for curves whose events all point one way. Linear fits a straight line; Spline fits through anchor points.",
    },
    "dash.analysis.dsc.baseline.help.lam": {
        "tr": "AsLS / airPLS taban sertliği. Yüksek değerler tabanı daha düz tutar; düşük değerler tepeleri daha fazla takip etmesine izin verir.",
        "en": "AsLS / airPLS baseline stiffness. Higher values keep the baseline flatter; lower values let it follow peaks more closely.",
    },
    "dash.analysis.dsc.baseline.help.p": {
        "tr": "AsLS asimetri katsayısı. Küçük değerler tabanı altta tutar; büyük değerler tabanı daha yukarı iter.",
        "en": "AsLS asymmetry coefficient. Smaller values pull baseline lower; larger values move baseline upward.",
    },
    "dash.analysis.dsc.baseline.help.poly_order": {
        "tr": "ModPoly / iModPoly için polinom derecesi. Daha yüksek dereceler daha karmaşık arka planlara uyar; tipik aralık 3-8.",
        "en": "Polynomial order for ModPoly / iModPoly. Higher orders fit more complex backgrounds; typical range 3-8.",
    },
    "dash.analysis.dsc.baseline.help.max_half_window": {
        "tr": "SNIP yarım pencere boyutu. Büyük değerler daha geniş arka plan özelliklerini kırpar; tipik aralık 20-100.",
        "en": "SNIP half-window size. Larger values clip broader background features; typical range 20-100.",
    },
    "dash.analysis.dsc.baseline.help.n_anchors": {
        "tr": "Spline tabanı için otomatik seçilen ankraj noktası sayısı. Daha fazla ankraj sinyali daha yakından izler; tipik aralık 4-10.",
        "en": "Number of automatically selected anchor points for the Spline baseline. More anchors follow the signal more closely; typical range 4-10.",
    },
    "dash.analysis.dsc.peaks.title": {"tr": "Tepe algılama", "en": "Peak Detection"},
    "dash.analysis.dsc.peaks.direction": {"tr": "Yön", "en": "Direction"},
    "dash.analysis.dsc.peaks.prominence": {"tr": "Belirginlik (0 = otomatik)", "en": "Prominence (0 = auto)"},
    "dash.analysis.dsc.peaks.distance": {"tr": "Min. mesafe (örnek)", "en": "Min Distance (samples)"},
    "dash.analysis.dsc.peaks.apply_btn": {"tr": "Tepeleri uygula", "en": "Apply Peaks"},
    "dash.analysis.dsc.peaks.applied": {"tr": "Uygulandı", "en": "Applied"},
    "dash.analysis.dsc.peaks.help.direction": {
        "tr": "Her iki yönü, yalnızca yukarı (ekzotermik) veya yalnızca aşağı (endotermik) pikleri algılayın.",
        "en": "Detect both directions, only upward (exothermic), or only downward (endothermic) peaks.",
    },
    "dash.analysis.dsc.peaks.help.prominence": {
        "tr": "Bir tepenin çevresine göre minimum göreli yüksekliği. 0 = otomatik eşik.",
        "en": "Minimum relative height a peak must stand above its surroundings. 0 = auto threshold.",
    },
    "dash.analysis.dsc.peaks.help.distance": {
        "tr": "Bitişik tepeler arasındaki minimum örnek mesafesi.",
        "en": "Minimum sample separation between adjacent peaks.",
    },
    "dash.analysis.dsc.tg.title": {"tr": "Cam geçişi (Tg)", "en": "Glass Transition (Tg)"},
    "dash.analysis.dsc.tg.enable_region": {"tr": "Bölgeyi sınırla", "en": "Constrain Region"},
    "dash.analysis.dsc.tg.region_min": {"tr": "Bölge min sıcaklığı (°C)", "en": "Region Min Temperature (°C)"},
    "dash.analysis.dsc.tg.region_max": {"tr": "Bölge max sıcaklığı (°C)", "en": "Region Max Temperature (°C)"},
    "dash.analysis.dsc.tg.apply_btn": {"tr": "Tg ayarlarını uygula", "en": "Apply Tg Settings"},
    "dash.analysis.dsc.tg.help.enable_region": {
        "tr": "Açıkken Tg araması verilen min-max sıcaklık aralığında sınırlandırılır.",
        "en": "When enabled, Tg search is constrained to the provided min-max range.",
    },
    "dash.analysis.dsc.tg.help.region_min": {
        "tr": "Tg araması için alt sıcaklık sınırı.",
        "en": "Lower temperature bound for Tg search.",
    },
    "dash.analysis.dsc.tg.help.region_max": {
        "tr": "Tg araması için üst sıcaklık sınırı.",
        "en": "Upper temperature bound for Tg search.",
    },
    "dash.analysis.dsc.tg.applied": {"tr": "Uygulandı", "en": "Applied"},
    "dash.analysis.dsc.tg.region_auto": {"tr": "otomatik bölge", "en": "auto region"},
    "dash.analysis.dsc.tg.region_custom": {"tr": "özel bölge [{tmin}, {tmax}]", "en": "custom region [{tmin}, {tmax}]"},
    "dash.analysis.dsc.tg.method_label": {"tr": "Tg yöntemi", "en": "Tg method"},
    "dash.analysis.dsc.tg.method_step": {"tr": "basamak morfolojisi", "en": "step morphology"},
    "dash.analysis.dsc.tg.method_iso": {"tr": "ISO iki-teğet", "en": "ISO two-tangent"},
    "dash.analysis.dsc.tg.help.method": {
        "tr": "Basamak morfolojisi en keskin tekil geçişi raporlar; ISO iki-teğet konstrüksiyonu (ISO 11357-2 tarzı) tüm uygun geçişleri teğet kesişimleriyle raporlar.",
        "en": "Step morphology reports the single sharpest transition; the ISO two-tangent construction (ISO 11357-2 style) reports every qualifying transition via tangent intersections.",
    },
    "dash.analysis.dsc.integration.title": {"tr": "Tepe entegrasyonu", "en": "Peak Integration"},
    "dash.analysis.dsc.integration.enable": {"tr": "Sınırları yapılandır", "en": "Configure bounds"},
    "dash.analysis.dsc.integration.bound_min": {"tr": "Alt sınır (°C)", "en": "Lower bound (°C)"},
    "dash.analysis.dsc.integration.bound_max": {"tr": "Üst sınır (°C)", "en": "Upper bound (°C)"},
    "dash.analysis.dsc.integration.snap": {"tr": "Karakterize onset/endset'e yasla", "en": "Snap to characterized onset/endset"},
    "dash.analysis.dsc.integration.apply_btn": {"tr": "Entegrasyonu uygula", "en": "Apply Integration"},
    "dash.analysis.dsc.integration.help.enable": {
        "tr": "Açıkken tespit edilen tepeler yapılandırılan sınırlar üzerinden yeniden entegre edilir; boş sınırlar karakterize onset/endset kullanır.",
        "en": "When enabled, detected peaks are re-integrated over configured bounds; empty bounds use each peak's characterized onset/endset.",
    },
    "dash.analysis.dsc.integration.help.bound_min": {
        "tr": "Entegrasyon penceresinin alt sıcaklık sınırı. Boş bırakılırsa her tepe kendi onset/endset'i üzerinden entegre edilir.",
        "en": "Lower temperature bound of the integration window. Leave empty to integrate each peak over its onset/endset.",
    },
    "dash.analysis.dsc.integration.help.bound_max": {
        "tr": "Entegrasyon penceresinin üst sıcaklık sınırı.",
        "en": "Upper temperature bound of the integration window.",
    },
    "dash.analysis.dsc.integration.help.snap": {
        "tr": "Açıkken girilen pencere tepeyi seçer ve gerçek entegrasyon sınırları karakterize onset/endset'e yaslanır.",
        "en": "When enabled, the typed window selects the peak and the actual integration bounds snap to its characterized onset/endset.",
    },
    "dash.analysis.dsc.integration.applied": {"tr": "Uygulandı", "en": "Applied"},
    "dash.analysis.dsc.integration.status_disabled": {"tr": "Varsayılan FWHM penceresi", "en": "Default FWHM window"},
    "dash.analysis.dsc.integration.bounds_custom": {"tr": "pencere [{tmin}, {tmax}]", "en": "window [{tmin}, {tmax}]"},
    "dash.analysis.dsc.integration.bounds_characterized": {"tr": "karakterize onset/endset", "en": "characterized onset/endset"},
    "dash.analysis.dsc.integration.snap_suffix": {"tr": "yaslanmış", "en": "snapped"},
    "dash.analysis.dsc.integration.bounds_line": {"tr": "Entegrasyon sınırları", "en": "Integration bounds"},
    "dash.analysis.dsc.integration.mode.characterized": {"tr": "karakterize sınırlar", "en": "characterized bounds"},
    "dash.analysis.dsc.integration.mode.custom": {"tr": "özel pencere", "en": "custom window"},
    "dash.analysis.dsc.integration.mode.custom_snapped": {"tr": "özel pencere → onset/endset", "en": "custom window → onset/endset"},
    "dash.analysis.dsc.integration.mode.fwhm_window": {"tr": "FWHM penceresi", "en": "FWHM window"},
    "dash.analysis.dsc.summary.card_title": {"tr": "Analiz Özeti", "en": "Analysis Summary"},
    "dash.analysis.dsc.summary.dataset_label": {"tr": "Veri Seti", "en": "Dataset"},
    "dash.analysis.dsc.summary.sample_label": {"tr": "Numune", "en": "Sample"},
    "dash.analysis.dsc.summary.mass_label": {"tr": "Kütle", "en": "Mass"},
    "dash.analysis.dsc.summary.heating_rate_label": {"tr": "Isıtma Hızı", "en": "Heating Rate"},
    "dash.analysis.dsc.summary.mass_unit": {"tr": "mg", "en": "mg"},
    "dash.analysis.dsc.summary.heating_rate_unit": {"tr": "°C/dk", "en": "°C/min"},
    "dash.analysis.dsc.summary.empty": {
        "tr": "Sonuç yok — önce analizi çalıştırın.",
        "en": "No results yet — run the analysis first.",
    },
    "dash.analysis.dsc.quality.card_title": {"tr": "Doğrulama ve kalite", "en": "Validation and quality"},
    "dash.analysis.dsc.quality.status_label": {"tr": "Durum:", "en": "Status:"},
    "dash.analysis.dsc.quality.warnings_label": {"tr": "Uyarılar:", "en": "Warnings:"},
    "dash.analysis.dsc.quality.issues_label": {"tr": "Sorunlar:", "en": "Issues:"},
    "dash.analysis.dsc.quality.empty": {
        "tr": "Sonuç yok — kalite özeti analiz çalıştırıldığında görünür.",
        "en": "No results yet — quality summary appears after you run an analysis.",
    },
    "dash.analysis.dsc.raw_metadata.card_title": {"tr": "Ham üst veri (metadata)", "en": "Raw dataset metadata"},
    "dash.analysis.dsc.raw_metadata.technical_details": {"tr": "Teknik detaylar", "en": "Technical details"},
    "dash.analysis.dsc.raw_metadata.empty": {
        "tr": "Üst veri yok veya henüz yüklenmedi.",
        "en": "No metadata loaded yet.",
    },
    "dash.analysis.dsc.processing.expand_summary": {
        "tr": "Uygulanan işleme özeti",
        "en": "Applied processing summary",
    },
    "dash.analysis.dsc.processing.block_smoothing": {"tr": "Yumuşatma parametreleri", "en": "Smoothing parameters"},
    "dash.analysis.dsc.processing.block_normalization": {"tr": "Kütle normalizasyonu parametreleri", "en": "Mass normalization parameters"},
    "dash.analysis.dsc.processing.block_baseline": {"tr": "Taban çizgisi parametreleri", "en": "Baseline parameters"},
    "dash.analysis.dsc.processing.block_peaks": {"tr": "Tepe algılama parametreleri", "en": "Peak detection parameters"},
    "dash.analysis.dsc.processing.block_tg": {"tr": "Cam geçişi parametreleri", "en": "Glass transition parameters"},
    "dash.analysis.dsc.events_cards_intro": {
        "tr": "En güçlü {shown} olay kartı gösteriliyor. Toplam {total} olayın tamamı detay tablosunda yer alır.",
        "en": "Showing {shown} key event card(s). The full details table keeps all {total} event(s).",
    },
    "dash.analysis.dsc.show_more_events": {"tr": "{n} ek olay göster", "en": "Show {n} additional event(s)"},
    "dash.analysis.dsc.events.empty": {
        "tr": "Cam geçişi veya tepe olayı bulunamadı.",
        "en": "No glass-transition or peak events were found.",
    },
    "dash.analysis.dsc.events.tg_one_liner": {
        "tr": "Tg ≈ {midpoint} °C (başlangıç {onset} °C, bitiş {endset} °C, ΔCp {dcp}).",
        "en": "Tg ≈ {midpoint} °C (onset {onset} °C, endset {endset} °C, ΔCp {dcp}).",
    },
    "dash.analysis.dsc.prerun.card_title": {"tr": "Veri seti özeti (çalıştırmadan önce)", "en": "Dataset snapshot (before run)"},
    "dash.analysis.dsc.prerun.range": {"tr": "Sıcaklık aralığı", "en": "Temperature range"},
    "dash.analysis.dsc.prerun.temp_range": {"tr": "{tmin:.1f}–{tmax:.1f} °C", "en": "{tmin:.1f}–{tmax:.1f} °C"},
    "dash.analysis.dsc.prerun.points": {"tr": "Nokta sayısı", "en": "Data points"},
    "dash.analysis.dsc.prerun.sample_mass": {"tr": "Numune kütlesi", "en": "Sample mass"},
    "dash.analysis.dsc.prerun.heating_rate": {"tr": "Isıtma hızı", "en": "Heating rate"},
    "dash.analysis.dsc.baseline.region_section": {"tr": "Taban çizgisi sıcaklık penceresi", "en": "Baseline temperature window"},
    "dash.analysis.dsc.baseline.enable_region": {"tr": "Sıcaklık penceresini etkinleştir", "en": "Restrict baseline fit to window"},
    "dash.analysis.dsc.baseline.help.enable_region": {
        "tr": "Etkinleştirildiğinde taban çizgisi yalnızca seçilen aralıkta uydurulur.",
        "en": "When enabled, the baseline is fitted only inside the selected temperature window.",
    },
    "dash.analysis.dsc.baseline.region_min": {"tr": "Min (°C)", "en": "Min (°C)"},
    "dash.analysis.dsc.baseline.region_max": {"tr": "Maks (°C)", "en": "Max (°C)"},
    "dash.analysis.dsc.baseline.help.region_min": {
        "tr": "Taban çizgisi penceresinin alt sıcaklığı.",
        "en": "Lower bound of the baseline fit window.",
    },
    "dash.analysis.dsc.baseline.help.region_max": {
        "tr": "Taban çizgisi penceresinin üst sıcaklığı.",
        "en": "Upper bound of the baseline fit window.",
    },
    "dash.analysis.dsc.baseline.region_applied": {"tr": "pencere [{tmin:g}, {tmax:g}] °C", "en": "window [{tmin:g}, {tmax:g}] °C"},
    "dash.analysis.dsc.derivative.card_title": {"tr": "Türev (dQ/dT) önizlemesi", "en": "Derivative (dQ/dT) preview"},
    "dash.analysis.dsc.derivative.caption": {
        "tr": "Düzeltilmiş sinyalin sıcaklığa göre birinci türevi; ana DSC grafiğinden ayrıdır.",
        "en": "First derivative of the corrected signal vs temperature; separate from the main DSC figure.",
    },
    "dash.analysis.dsc.derivative.title": {"tr": "DSC türevi", "en": "DSC derivative"},
    "dash.analysis.dsc.derivative.trace_name": {"tr": "dQ/dT", "en": "dQ/dT"},
    "dash.analysis.dsc.derivative.axis_label": {"tr": "dQ/dT", "en": "dQ/dT"},
    "dash.analysis.dsc.literature.title": {"tr": "Literatür karşılaştırma", "en": "Literature Compare"},
    "dash.analysis.dsc.literature.ready": {
        "tr": "Kaydedilmiş DSC sonucunu literatür kaynaklarıyla karşılaştırın.",
        "en": "Compare the saved DSC result to literature sources.",
    },
    "dash.analysis.dsc.literature.empty": {
        "tr": "Literatür karşılaştırmasını etkinleştirmek için önce bir DSC analizi çalıştırın.",
        "en": "Run a DSC analysis first to enable literature comparison.",
    },
    "dash.analysis.dsc.literature.max_claims": {"tr": "Yorum cümlesi sayısı", "en": "Interpretation claims"},
    "dash.analysis.dsc.literature.persist": {"tr": "Projeye kaydet", "en": "Persist to project"},
    "dash.analysis.dsc.literature.compare_btn": {"tr": "Karşılaştır", "en": "Compare"},
    "dash.analysis.dsc.literature.missing_result": {
        "tr": "Önce bir DSC analizi çalıştırın.",
        "en": "Run a DSC analysis first.",
    },
    "dash.analysis.dsc.literature.error": {
        "tr": "Literatür karşılaştırması başarısız: {error}",
        "en": "Literature compare failed: {error}",
    },
    "dash.analysis.dsc.literature.status.evidence_found": {
        "tr": "Kalıcı literatür kanıtı bulundu.",
        "en": "Retained literature evidence was found.",
    },
    "dash.analysis.dsc.literature.status.evidence_found_detail": {
        "tr": "Kalıcı kaynakları bu yorum için bağlamsal destek olarak kullanın.",
        "en": "Use retained references as contextual support for this interpretation.",
    },
    "dash.analysis.dsc.literature.status.limited_evidence": {
        "tr": "Kalıcı literatür kanıtı sınırlı.",
        "en": "Retained literature evidence is limited.",
    },
    "dash.analysis.dsc.literature.status.limited_evidence_detail": {
        "tr": "Kalıcı kaynaklar bulundu, ancak kanıtlar temkinli bağlamsal destek olarak yorumlanmalıdır.",
        "en": "Retained references were found, but the evidence should be treated as cautious contextual support.",
    },
    "dash.analysis.dsc.literature.status.claims_without_evidence": {
        "tr": "Yorum iddiaları üretildi, ancak kalıcı literatür kanıtı bulunamadı.",
        "en": "Interpretation claims were generated, but no retained literature evidence was found.",
    },
    "dash.analysis.dsc.literature.status.no_evidence": {
        "tr": "Kalıcı literatür kanıtı bulunamadı.",
        "en": "No retained literature evidence was found.",
    },
    "dash.analysis.dsc.literature.status.reason.provider_unavailable": {
        "tr": "Canlı literatür araması sağlayıcı kullanılamadığı için tamamlanamadı.",
        "en": "Live literature search could not complete because the provider was unavailable.",
    },
    "dash.analysis.dsc.literature.status.reason.request_failed": {
        "tr": "Sağlayıcı isteği bu çalıştırma için kullanılabilir bir literatür yanıtı döndürmedi.",
        "en": "The provider request did not return a usable literature response for this run.",
    },
    "dash.analysis.dsc.literature.status.reason.not_configured": {
        "tr": "Bu ortamda canlı literatür araması yapılandırılmadı.",
        "en": "Live literature search is not configured in this environment.",
    },
    "dash.analysis.dsc.literature.status.not_configured_setup_hint": {
        "tr": "Canlı arama için sunucu ortamına MATERIALSCOPE_OPENALEX_EMAIL (önerilir) veya MATERIALSCOPE_OPENALEX_API_KEY ekleyin; "
        "veya demo için MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK=1 kullanın. Ortam değişkenlerinden sonra uygulamayı yeniden başlatın.",
        "en": "To enable live search, set MATERIALSCOPE_OPENALEX_EMAIL (recommended) or MATERIALSCOPE_OPENALEX_API_KEY in the server environment, "
        "or set MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK=1 for bundled demo fixtures. Restart the app after changing environment variables.",
    },
    "dash.analysis.dsc.literature.status.reason.query_too_narrow": {
        "tr": "Mevcut literatür sorgusu, kullanılabilir kaynakları elde tutmak için çok dardı.",
        "en": "The current literature query was too narrow to retain usable references.",
    },
    "dash.analysis.dsc.literature.status.reason.no_retained": {
        "tr": "Bu yorum için mevcut çalıştırmada elde tutulabilir literatür kanıtı bulunamadı.",
        "en": "No retainable literature evidence was found for this interpretation in the current run.",
    },
    "dash.analysis.dsc.literature.claims_generated": {
        "tr": "Üretilen yorum iddiaları",
        "en": "Generated interpretation claims",
    },
    "dash.analysis.dsc.literature.claims_note": {
        "tr": "Bu iddialar analiz yorumundan üretilir; tek başına kalıcı dış literatür kanıtı sayılmaz.",
        "en": "These claims are generated from the analysis interpretation and are not retained external literature evidence on their own.",
    },
    "dash.analysis.dsc.literature.retained_evidence_title": {
        "tr": "Kalıcı literatür kanıtı",
        "en": "Retained literature evidence",
    },
    "dash.analysis.dsc.literature.relevant_references": {
        "tr": "İlgili kalıcı kaynaklar",
        "en": "Relevant retained references",
    },
    "dash.analysis.dsc.literature.relevant_references_empty": {
        "tr": "İlgili kalıcı kaynak bulunamadı.",
        "en": "No relevant retained references were found.",
    },
    "dash.analysis.dsc.literature.alternative_references": {
        "tr": "Alternatif veya doğrulayıcı olmayan kaynaklar",
        "en": "Alternative or non-validating references",
    },
    "dash.analysis.dsc.literature.alternative_references_empty": {
        "tr": "Alternatif veya doğrulayıcı olmayan kalıcı kaynak bulunamadı.",
        "en": "No alternative or non-validating references were retained.",
    },
    "dash.analysis.dsc.literature.no_evidence_title": {
        "tr": "Kalıcı literatür kanıtı yok",
        "en": "No retained literature evidence",
    },
    "dash.analysis.dsc.literature.follow_up.refine_query": {
        "tr": "Kalıcı kanıt kalitesini artırmak için numune/olay ifadesini daha seçici hale getirin.",
        "en": "Try a narrower sample/event phrasing to improve retained evidence quality.",
    },
    "dash.analysis.dsc.literature.follow_up.retry_provider": {
        "tr": "Bu ortamda canlı sağlayıcı erişimi hazır olduğunda yeniden deneyin.",
        "en": "Retry when live provider access is available for this environment.",
    },
    "dash.analysis.dsc.literature.follow_up.add_accessible_sources": {
        "tr": "Mümkünse kalıcı kanıtı güçlendirmek için erişilebilir destekleyici dokümanlar ekleyin.",
        "en": "If possible, include accessible supporting documents to strengthen retained evidence.",
    },
    "dash.analysis.dsc.literature.technical_details_title": {
        "tr": "Teknik arama ayrıntıları",
        "en": "Technical search details",
    },
    "dash.analysis.dsc.literature.technical.provider_status": {"tr": "Sağlayıcı durumu", "en": "Provider status"},
    "dash.analysis.dsc.literature.technical.no_results_reason": {"tr": "Sonuç alınamama nedeni", "en": "No-results reason"},
    "dash.analysis.dsc.literature.technical.source_count": {"tr": "Kaynak sayısı", "en": "Source count"},
    "dash.analysis.dsc.literature.technical.citation_count": {"tr": "Atıf sayısı", "en": "Citation count"},
    "dash.analysis.dsc.literature.technical.provider_note": {"tr": "Sağlayıcı notu", "en": "Provider note"},
    "dash.analysis.dsc.literature.technical.query": {"tr": "Teknik sorgu", "en": "Technical query"},
    "dash.analysis.dsc.literature.evidence.provider_prefix": {"tr": "Kaynak: {source}", "en": "Source: {source}"},
    "dash.analysis.dsc.literature.evidence.citations_prefix": {"tr": "Bağlı atıflar: {titles}", "en": "Linked citations: {titles}"},
    "dash.analysis.dsc.literature.evidence.generic_title": {"tr": "Kalıcı literatür kaynağı", "en": "Retained literature reference"},
    "dash.analysis.dsc.no_plot_signal": {
        "tr": "Çizim için işlenmiş DSC sinyali bulunamadı.",
        "en": "No processed DSC signal is available for plotting.",
    },
    "dash.analysis.dsc.figure.hover.temperature": {"tr": "Sıcaklık", "en": "Temperature"},
    "dash.analysis.dsc.figure.hover.signal": {"tr": "Sinyal", "en": "Signal"},
    "dash.analysis.dsc.peak_type.endotherm": {"tr": "Endotermik", "en": "Endotherm"},
    "dash.analysis.dsc.peak_type.exotherm": {"tr": "Ekzotermik", "en": "Exotherm"},
    "dash.analysis.dsc.peak_type.step": {"tr": "Basamak", "en": "Step"},
    "dash.analysis.dsc.peak_type.unknown": {"tr": "Bilinmiyor", "en": "Unknown"},
    "dash.analysis.tga.title": {"tr": "TGA analizi", "en": "TGA Analysis"},
    "dash.analysis.tga.caption": {
        "tr": "Numunenin ısıtılırken ne kadar kütle kaybettiğini ve bunun hangi sıcaklıklarda olduğunu bulun.",
        "en": "Find how much mass your sample loses on heating, and at which temperatures.",
    },
    "dash.analysis.tga.run_btn": {"tr": "TGA analizini çalıştır", "en": "Run TGA Analysis"},
    "dash.analysis.tga.tab.setup": {"tr": "Kurulum", "en": "Setup"},
    "dash.analysis.tga.tab.processing": {"tr": "İşleme", "en": "Processing"},
    "dash.analysis.tga.tab.run": {"tr": "Çalıştır", "en": "Run"},
    "dash.analysis.tga.empty_import": {"tr": "Önce bir TGA dosyası içe aktarın.", "en": "Import a TGA file first."},
    "dash.analysis.tga.workflow_fallback": {"tr": "TGA analiz iş akışı.", "en": "TGA analysis workflow."},
    "dash.analysis.tga.unit_mode_help": {
        "tr": "Otomatik: aralık ve birim metadata’sından çıkar. Yüzde: sinyal kütle % olarak. Mutlak kütle: sinyal mg, %’ye dönüştürülür.",
        "en": "Auto: infer from signal range and unit metadata. Percent: signal is mass %. Absolute Mass: signal is mg, will be converted to %.",
    },
    "dash.analysis.tga.unit.auto.desc": {
        "tr": "Otomatik: aralık ve birim metadata’sından çıkar. Çoğu durum için en iyisi.",
        "en": "Auto: infer from signal range and unit metadata. Best for most cases.",
    },
    "dash.analysis.tga.unit.percent.desc": {
        "tr": "Yüzde: sinyal kütle % olarak. Veri zaten %100’e normalize edildiğinde kullanın.",
        "en": "Percent: signal is mass %. Use when data is already normalized to 100%.",
    },
    "dash.analysis.tga.unit.absolute_mass.desc": {
        "tr": "Mutlak kütle: sinyal mg cinsinden. Başlangıç kütle referansı ile %’ye dönüştürülür.",
        "en": "Absolute Mass: signal is in mg. Will be converted to % using initial mass reference.",
    },
    "dash.analysis.tga.unit.fallback": {"tr": "TGA birim modu.", "en": "TGA unit mode."},
    "dash.analysis.tga.step_detection": {"tr": "Adım algılama: {detail}", "en": "Step Detection: {detail}"},
    "dash.analysis.tga.residual_mass": {"tr": "Hedef sıcaklıkta kalıntı kütle: {detail}", "en": "Residual mass at target: {detail}"},
    "dash.analysis.tga.dtg_per_min": {"tr": "DTG %/min: {detail}", "en": "DTG %/min: {detail}"},
    "dash.analysis.tga.unit_mode_line": {"tr": "Birim modu: {label} (temel: {basis})", "en": "Unit Mode: {label} (basis: {basis})"},
    "dash.analysis.tga.calibration": {"tr": "Kalibrasyon: {detail}", "en": "Calibration: {detail}"},
    "dash.analysis.tga.template.tga.general.label": {"tr": "Genel TGA", "en": "General TGA"},
    "dash.analysis.tga.template.tga.single_step_decomposition.label": {"tr": "Tek adım ayrışma", "en": "Single-Step Decomposition"},
    "dash.analysis.tga.template.tga.multi_step_decomposition.label": {"tr": "Çok adımlı ayrışma", "en": "Multi-Step Decomposition"},
    "dash.analysis.tga.template.tga.general.desc": {
        "tr": "Genel TGA: Savitzky-Golay yumuşatma, DTG hesaplama, DTG tepe bulma ile adım algılama.",
        "en": "General TGA: Savitzky-Golay smoothing, DTG computation, step detection via DTG peak finding.",
    },
    "dash.analysis.tga.template.tga.single_step_decomposition.desc": {
        "tr": "Tek adım ayrışma: Standart yumuşatma, tek kütle kaybı olayı için DTG tepe algılama.",
        "en": "Single-Step Decomposition: Standard smoothing, DTG peak detection for a single mass-loss event.",
    },
    "dash.analysis.tga.template.tga.multi_step_decomposition.desc": {
        "tr": "Çok adımlı ayrışma: Daha geniş yumuşatma penceresi, üst üste binen birden fazla adım için daha düşük kütle kaybı eşiği.",
        "en": "Multi-Step Decomposition: Wider smoothing window, lower mass-loss threshold for multiple overlapping steps.",
    },
    "dash.analysis.tga.unit.auto.label": {"tr": "Otomatik", "en": "Auto"},
    "dash.analysis.tga.unit.percent.label": {"tr": "Yüzde (%)", "en": "Percent (%)"},
    "dash.analysis.tga.unit.absolute_mass.label": {"tr": "Mutlak kütle (mg)", "en": "Absolute Mass (mg)"},
    "dash.analysis.tga.mass_loss_mg": {"tr": "Kütle kaybı: {v:.3f} mg", "en": "Mass loss: {v:.3f} mg"},
    "dash.analysis.tga.summary.card_title": {"tr": "Analiz özeti", "en": "Analysis summary"},
    "dash.analysis.tga.summary.empty": {
        "tr": "Sonuç seçildiğinde analiz özeti burada görünür.",
        "en": "Analysis summary appears here when a result is selected.",
    },
    "dash.analysis.tga.summary.dataset_label": {"tr": "Veri Seti", "en": "Dataset"},
    "dash.analysis.tga.summary.sample_label": {"tr": "Numune", "en": "Sample"},
    "dash.analysis.tga.summary.mass_label": {"tr": "Kütle", "en": "Mass"},
    "dash.analysis.tga.summary.heating_rate_label": {"tr": "Isıtma Hızı", "en": "Heating Rate"},
    "dash.analysis.tga.summary.mass_unit": {"tr": "mg", "en": "mg"},
    "dash.analysis.tga.summary.heating_rate_unit": {"tr": "°C/dk", "en": "°C/min"},
    "dash.analysis.tga.summary.unit_mode_label": {"tr": "Çözümlenen birim modu", "en": "Resolved unit mode"},
    "dash.analysis.tga.summary.unit_inference_label": {"tr": "Birim çıkarım temeli", "en": "Unit inference basis"},
    "dash.analysis.tga.quality.major_warnings_heading": {"tr": "Önemli uyarılar", "en": "Major warnings"},
    "dash.analysis.tga.quality.calibration_reference_heading": {"tr": "Kalibrasyon ve referans bağlamı", "en": "Calibration and reference context"},
    "dash.analysis.tga.quality.calibration_label": {"tr": "Kalibrasyon:", "en": "Calibration:"},
    "dash.analysis.tga.quality.reference_label": {"tr": "Referans:", "en": "Reference:"},
    "dash.analysis.tga.quality.context_na": {"tr": "Kayıtlı değil", "en": "Not recorded"},
    "dash.analysis.tga.quality.import_checks_heading": {"tr": "İçe aktarma ve çıkarım denetimleri", "en": "Import and inference checks"},
    "dash.analysis.tga.quality.technical_validation_title": {
        "tr": "Teknik doğrulama ayrıntıları",
        "en": "Technical validation details",
    },
    "dash.analysis.tga.quality.badge_warnings": {"tr": "{n} uyarı", "en": "{n} warning(s)"},
    "dash.analysis.tga.quality.badge_issues": {"tr": "{n} sorun", "en": "{n} issue(s)"},
    "dash.analysis.tga.quality.card_title": {"tr": "Doğrulama ve kalite", "en": "Validation and quality"},
    "dash.analysis.tga.quality.status_label": {"tr": "Durum:", "en": "Status:"},
    "dash.analysis.tga.quality.warnings_label": {"tr": "Uyarılar:", "en": "Warnings:"},
    "dash.analysis.tga.quality.issues_label": {"tr": "Sorunlar:", "en": "Issues:"},
    "dash.analysis.tga.quality.empty": {
        "tr": "Henüz doğrulama sonucu yok.",
        "en": "No validation results yet.",
    },
    "dash.analysis.tga.raw_metadata.card_title": {"tr": "Ham üst veri (metadata)", "en": "Raw dataset metadata"},
    "dash.analysis.tga.raw_metadata.technical_details": {"tr": "Teknik detaylar", "en": "Technical details"},
    "dash.analysis.tga.raw_metadata.empty": {
        "tr": "Üst veri bulunmuyor.",
        "en": "No metadata available.",
    },
    "dash.analysis.tga.metric.validation_ok": {"tr": "Tamam", "en": "OK"},
    "dash.analysis.tga.metric.validation_warnings": {"tr": "{n} uyarı", "en": "{n} warning(s)"},
    "dash.analysis.tga.metric.validation_issues": {"tr": "{n} sorun", "en": "{n} issue(s)"},
    "dash.analysis.tga.steps.truncation_note": {
        "tr": "Önem sırasına göre üst {shown} / {total} adım (önce en yüksek kütle kaybı). Tam liste aşağıdaki tabloda.",
        "en": "Showing top {shown} of {total} steps by significance (largest mass-loss steps first). See the full table below.",
    },
    "dash.analysis.tga.steps.table_authority_note": {
        "tr": "Kartlar yalnızca bir alt küme vurgusudur; tüm algılanan adımlar için aşağıdaki tablo eksiksiz kaynaktır.",
        "en": "Cards highlight a curated subset only; the step table below is the complete source of truth for every detected step.",
    },
    "dash.analysis.tga.presets.title": {"tr": "TGA presetleri", "en": "TGA Presets"},
    "dash.analysis.tga.presets.help.overview": {
        "tr": "Şablon, birim modu ve işleme ayarlarını kaydedin; aynı ada tekrar kaydetmek üzerine yazar. Analiz türü başına en fazla 10 preset.",
        "en": "Save workflow template, unit mode, and processing parameters. Saving again with the same name overwrites that preset. Up to 10 presets per analysis type.",
    },
    "dash.analysis.tga.presets.caption": {
        "tr": "{analysis_type} presetleri: {count}/{max_count}",
        "en": "{analysis_type} presets: {count}/{max_count}",
    },
    "dash.analysis.tga.presets.select_label": {"tr": "Kayıtlı presetler", "en": "Saved presets"},
    "dash.analysis.tga.presets.load_btn": {"tr": "Yükle", "en": "Load"},
    "dash.analysis.tga.presets.delete_btn": {"tr": "Sil", "en": "Delete"},
    "dash.analysis.tga.presets.save_name_label": {"tr": "Preset adı (Save As)", "en": "Preset name (Save As)"},
    "dash.analysis.tga.presets.save_name_placeholder": {"tr": "Yeni veya mevcut ad", "en": "New or existing name"},
    "dash.analysis.tga.presets.save_btn": {"tr": "Seçileni kaydet", "en": "Save (selected)"},
    "dash.analysis.tga.presets.saveas_btn": {"tr": "Farklı kaydet", "en": "Save As"},
    "dash.analysis.tga.presets.save_hint": {
        "tr": "Seçili presetin üzerine yazmak için Save; ad alanıyla yeni veya başka ada kaydetmek için Save As.",
        "en": "Save overwrites the selected preset. Save As uses the name field to create or overwrite by that name.",
    },
    "dash.analysis.tga.presets.loaded": {
        "tr": "'{preset}' presetinin ayarları yüklendi.",
        "en": "Loaded preset '{preset}'.",
    },
    "dash.analysis.tga.presets.loaded_line": {
        "tr": "Yüklü preset: {preset}",
        "en": "Loaded preset: {preset}",
    },
    "dash.analysis.tga.presets.saved": {
        "tr": "'{preset}' presetine kaydedildi ({template}).",
        "en": "Saved preset '{preset}' ({template}).",
    },
    "dash.analysis.tga.presets.deleted": {
        "tr": "'{preset}' preseti silindi.",
        "en": "Deleted preset '{preset}'.",
    },
    "dash.analysis.tga.presets.save_failed": {
        "tr": "Preset kaydedilemedi: {error}",
        "en": "Could not save preset: {error}",
    },
    "dash.analysis.tga.presets.delete_failed": {
        "tr": "Preset silinemedi: {error}",
        "en": "Could not delete preset: {error}",
    },
    "dash.analysis.tga.presets.load_failed": {
        "tr": "Preset yüklenemedi: {error}",
        "en": "Could not load preset: {error}",
    },
    "dash.analysis.tga.presets.list_failed": {
        "tr": "Preset listesi alınamadı: {error}",
        "en": "Could not load presets: {error}",
    },
    "dash.analysis.tga.presets.save_name_required": {
        "tr": "Save As için bir preset adı girin.",
        "en": "Enter a preset name for Save As.",
    },
    "dash.analysis.tga.presets.select_required": {
        "tr": "Önce listeden bir preset seçin.",
        "en": "Select a preset from the list first.",
    },
    "dash.analysis.tga.presets.dirty_no_baseline": {
        "tr": "Kayıtlı preset ile karşılaştırma yok (henüz yükleme veya kayıt yapılmadı).",
        "en": "No saved preset baseline yet (load or save to compare).",
    },
    "dash.analysis.tga.presets.clean": {"tr": "Yüklü preset ile uyumlu", "en": "Matches loaded preset"},
    "dash.analysis.tga.presets.dirty": {"tr": "Yüklü presetten farklı (kaydedilmemiş değişiklikler)", "en": "Modified vs loaded preset"},
    "dash.analysis.tga.processing.smoothing_card_title": {"tr": "Yumuşatma", "en": "Smoothing"},
    "dash.analysis.tga.processing.smoothing_card_hint": {
        "tr": "Kütle sinyali ve DTG için kullanılan yumuşatma; presetlere dahildir.",
        "en": "Smoothing applied to the mass signal and DTG pipeline; included in presets.",
    },
    "dash.analysis.tga.processing.step_card_title": {"tr": "Adım algılama", "en": "Step detection"},
    "dash.analysis.tga.processing.step_card_hint": {
        "tr": "Adımlar DTG tepelerinden bulunur; kütle kaybı, adımın öncesi ve sonrasındaki plato çizgileri arasındaki farktır (ISO 11358). Eşikler presetlere dahildir.",
        "en": "Steps are found from DTG peaks; the mass loss is the gap between the plateau lines before and after the step (ISO 11358). Thresholds are included in presets.",
    },
    "dash.analysis.tga.processing.smooth.heading": {"tr": "Yumuşatma", "en": "Smoothing"},
    "dash.analysis.tga.processing.smooth.method": {"tr": "Yöntem", "en": "Method"},
    "dash.analysis.tga.processing.smooth.window": {"tr": "Pencere uzunluğu", "en": "Window length"},
    "dash.analysis.tga.processing.smooth.polyorder": {"tr": "Polinom derecesi", "en": "Polynomial order"},
    "dash.analysis.tga.processing.smooth.sigma": {"tr": "Sigma", "en": "Sigma"},
    "dash.analysis.tga.processing.smooth.savgol": {"tr": "Savitzky–Golay", "en": "Savitzky–Golay"},
    "dash.analysis.tga.processing.smooth.moving_average": {"tr": "Hareketli ortalama", "en": "Moving average"},
    "dash.analysis.tga.processing.smooth.gaussian": {"tr": "Gauss", "en": "Gaussian"},
    "dash.analysis.tga.processing.step.heading": {"tr": "Adım algılama", "en": "Step detection"},
    "dash.analysis.tga.processing.step.prominence": {
        "tr": "Belirginlik (boş = otomatik)",
        "en": "Prominence (empty = auto)",
    },
    "dash.analysis.tga.processing.step.prominence_ph": {"tr": "boş = otomatik", "en": "empty = auto"},
    "dash.analysis.tga.processing.step.min_mass": {"tr": "Min. kütle kaybı (%)", "en": "Min mass loss (%)"},
    "dash.analysis.tga.processing.step.plateau_window": {"tr": "Plato penceresi (°C, boş = otomatik)", "en": "Plateau window (°C, empty = auto)"},
    "dash.analysis.tga.processing.smooth.window_c": {
        "tr": "Pencere (°C)",
        "en": "Window (°C)",
    },
    "dash.analysis.tga.processing.smooth.window_c_hint": {
        "tr": "Varsayılan 12 °C: aynı fiziksel genişlik her örnekleme aralığında geçerli olur. Boşaltılırsa nokta penceresi kullanılır; Gauss için σ (°C) olur.",
        "en": "Defaults to 12 °C so the same physical width applies at any sampling step. Clear it to use the point window; becomes σ (°C) for Gaussian.",
    },
    "dash.analysis.tga.depth.card_title": {"tr": "Derinlik", "en": "Depth"},
    "dash.analysis.tga.depth.card_hint": {
        "tr": "Hedef sıcaklıkta kalıntı kütle ve izlenebilir ısıtma hızı varsa DTG %/min.",
        "en": "Residual mass at target temperatures and DTG %/min when a traceable heating rate exists.",
    },
    "dash.analysis.tga.depth.dtg_per_min": {
        "tr": "DTG'yi %/min olarak hesapla (izlenebilir ısıtma hızı gerekir)",
        "en": "Compute DTG as %/min (requires traceable heating rate)",
    },
    "dash.analysis.tga.depth.dtg_per_min_hint": {
        "tr": "Isıtma hızı yoksa ya da doğrulanamıyorsa %/min açık bir gerekçeyle saklanmaz (üretilmez).",
        "en": "If the heating rate is missing or unverified, %/min is withheld with an explicit reason.",
    },
    "dash.analysis.tga.depth.residual_enabled": {
        "tr": "Hedef sıcaklıklarda kalıntı kütle ölç",
        "en": "Measure residual mass at target temperatures",
    },
    "dash.analysis.tga.depth.residual_targets": {
        "tr": "Hedef sıcaklıklar",
        "en": "Target temperatures",
    },
    "dash.analysis.tga.depth.residual_targets_ph": {"tr": "örn. 350, 550, 700", "en": "e.g. 350, 550, 700"},
    "dash.analysis.tga.depth.residual_targets_hint": {
        "tr": "Virgülle ayrılmış °C değerleri; ölçüm aralığı dışındakiler gerekçeyle saklanır, ekstrapole edilmez.",
        "en": "Comma-separated °C values; out-of-range targets are withheld with a reason, never extrapolated.",
    },
    "dash.analysis.tga.dtg.card_title": {"tr": "DTG önizlemesi", "en": "DTG preview"},
    "dash.analysis.tga.dtg.caption": {
        "tr": "Kütle kaybının sıcaklığa göre türevi (DTG); ana kütle eğrisinden ayrı gösterilir.",
        "en": "Derivative of mass with respect to temperature (DTG); shown separately from the main mass trace.",
    },
    "dash.analysis.tga.dtg.title": {"tr": "TGA DTG", "en": "TGA DTG"},
    "dash.analysis.tga.dtg.trace_name": {"tr": "DTG", "en": "DTG"},
    "dash.analysis.tga.figure.section_title": {"tr": "TGA kütle eğrisi", "en": "TGA mass trace"},
    "dash.analysis.tga.figure.run_summary": {
        "tr": "Adımlar: {steps} · Toplam kütle kaybı: {loss} · Kalıntı: {residue}",
        "en": "Steps: {steps} · Total mass loss: {loss} · Residue: {residue}",
    },
    "dash.analysis.section.tga_key_steps": {"tr": "Önemli kütle kaybı adımları", "en": "Key mass-loss steps"},
    "dash.analysis.tga.literature.title": {"tr": "Literatür karşılaştırma", "en": "Literature Compare"},
    "dash.analysis.tga.literature.ready": {
        "tr": "Kaydedilmiş TGA sonucunu literatür kaynaklarıyla karşılaştırın.",
        "en": "Compare the saved TGA result to literature sources.",
    },
    "dash.analysis.tga.literature.empty": {
        "tr": "Literatür karşılaştırmasını etkinleştirmek için önce bir TGA analizi çalıştırın.",
        "en": "Run a TGA analysis first to enable literature comparison.",
    },
    "dash.analysis.tga.literature.max_claims": {"tr": "Yorum cümlesi sayısı", "en": "Interpretation claims"},
    "dash.analysis.tga.literature.persist": {"tr": "Projeye kaydet", "en": "Persist to project"},
    "dash.analysis.tga.literature.compare_btn": {"tr": "Karşılaştır", "en": "Compare"},
    "dash.analysis.tga.literature.evidence_show_more": {"tr": "{n} kaynak daha göster", "en": "Show {n} more references"},
    "dash.analysis.tga.literature.evidence_show_more_hint": {"tr": "(genişlet)", "en": "(expand)"},
    "dash.analysis.tga.literature.claims_show_more": {"tr": "{n} iddia daha göster", "en": "Show {n} more claims"},
    "dash.analysis.tga.literature.claims_note_compact": {
        "tr": "Modelden üretilmiş maddeler; harici literatür değildir.",
        "en": "Model-generated bullets; not external literature.",
    },
    "dash.analysis.tga.literature.missing_result": {
        "tr": "Önce bir TGA analizi çalıştırın.",
        "en": "Run a TGA analysis first.",
    },
    "dash.analysis.tga.literature.error": {
        "tr": "Literatür karşılaştırması başarısız: {error}",
        "en": "Literature compare failed: {error}",
    },
    "dash.analysis.tga.literature.status.evidence_found": {
        "tr": "Kalıcı literatür kanıtı bulundu.",
        "en": "Retained literature evidence was found.",
    },
    "dash.analysis.tga.literature.status.evidence_found_detail": {
        "tr": "Kalıcı kaynakları bu yorum için bağlamsal destek olarak kullanın.",
        "en": "Use retained references as contextual support for this interpretation.",
    },
    "dash.analysis.tga.literature.status.limited_evidence": {
        "tr": "Kalıcı literatür kanıtı sınırlı.",
        "en": "Retained literature evidence is limited.",
    },
    "dash.analysis.tga.literature.status.limited_evidence_detail": {
        "tr": "Kalıcı kaynaklar bulundu, ancak kanıtlar temkinli bağlamsal destek olarak yorumlanmalıdır.",
        "en": "Retained references were found, but the evidence should be treated as cautious contextual support.",
    },
    "dash.analysis.tga.literature.status.claims_without_evidence": {
        "tr": "Yorum iddiaları üretildi, ancak kalıcı literatür kanıtı bulunamadı.",
        "en": "Interpretation claims were generated, but no retained literature evidence was found.",
    },
    "dash.analysis.tga.literature.status.no_evidence": {
        "tr": "Kalıcı literatür kanıtı bulunamadı.",
        "en": "No retained literature evidence was found.",
    },
    "dash.analysis.tga.literature.status.reason.provider_unavailable": {
        "tr": "Canlı literatür araması sağlayıcı kullanılamadığı için tamamlanamadı.",
        "en": "Live literature search could not complete because the provider was unavailable.",
    },
    "dash.analysis.tga.literature.status.reason.request_failed": {
        "tr": "Sağlayıcı isteği bu çalıştırma için kullanılabilir bir literatür yanıtı döndürmedi.",
        "en": "The provider request did not return a usable literature response for this run.",
    },
    "dash.analysis.tga.literature.status.reason.not_configured": {
        "tr": "Bu ortamda canlı literatür araması yapılandırılmadı.",
        "en": "Live literature search is not configured in this environment.",
    },
    "dash.analysis.tga.literature.status.not_configured_setup_hint": {
        "tr": "Canlı arama için sunucu ortamına MATERIALSCOPE_OPENALEX_EMAIL (önerilir) veya MATERIALSCOPE_OPENALEX_API_KEY ekleyin; "
        "veya demo için MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK=1 kullanın. Ortam değişkenlerinden sonra uygulamayı yeniden başlatın.",
        "en": "To enable live search, set MATERIALSCOPE_OPENALEX_EMAIL (recommended) or MATERIALSCOPE_OPENALEX_API_KEY in the server environment, "
        "or set MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK=1 for bundled demo fixtures. Restart the app after changing environment variables.",
    },
    "dash.analysis.tga.literature.status.reason.query_too_narrow": {
        "tr": "Mevcut literatür sorgusu, kullanılabilir kaynakları elde tutmak için çok dardı.",
        "en": "The current literature query was too narrow to retain usable references.",
    },
    "dash.analysis.tga.literature.status.reason.no_retained": {
        "tr": "Bu yorum için mevcut çalıştırmada elde tutulabilir literatür kanıtı bulunamadı.",
        "en": "No retainable literature evidence was found for this interpretation in the current run.",
    },
    "dash.analysis.tga.literature.claims_generated": {
        "tr": "Üretilen yorum iddiaları",
        "en": "Generated interpretation claims",
    },
    "dash.analysis.tga.literature.claims_note": {
        "tr": "Bu iddialar analiz yorumundan üretilir; tek başına kalıcı dış literatür kanıtı sayılmaz.",
        "en": "These claims are generated from the analysis interpretation and are not retained external literature evidence on their own.",
    },
    "dash.analysis.tga.literature.retained_evidence_title": {
        "tr": "Kalıcı literatür kanıtı",
        "en": "Retained literature evidence",
    },
    "dash.analysis.tga.literature.relevant_references": {
        "tr": "İlgili kalıcı kaynaklar",
        "en": "Relevant retained references",
    },
    "dash.analysis.tga.literature.relevant_references_empty": {
        "tr": "İlgili kalıcı kaynak bulunamadı.",
        "en": "No relevant retained references were found.",
    },
    "dash.analysis.tga.literature.alternative_references": {
        "tr": "Alternatif veya doğrulayıcı olmayan kaynaklar",
        "en": "Alternative or non-validating references",
    },
    "dash.analysis.tga.literature.alternative_references_empty": {
        "tr": "Alternatif veya doğrulayıcı olmayan kalıcı kaynak bulunamadı.",
        "en": "No alternative or non-validating references were retained.",
    },
    "dash.analysis.tga.literature.no_evidence_title": {
        "tr": "Kalıcı literatür kanıtı yok",
        "en": "No retained literature evidence",
    },
    "dash.analysis.tga.literature.follow_up.refine_query": {
        "tr": "Kalıcı kanıt kalitesini artırmak için numune/olay ifadesini daha seçici hale getirin.",
        "en": "Try a narrower sample/event phrasing to improve retained evidence quality.",
    },
    "dash.analysis.tga.literature.follow_up.retry_provider": {
        "tr": "Bu ortamda canlı sağlayıcı erişimi hazır olduğunda yeniden deneyin.",
        "en": "Retry when live provider access is available for this environment.",
    },
    "dash.analysis.tga.literature.follow_up.add_accessible_sources": {
        "tr": "Mümkünse kalıcı kanıtı güçlendirmek için erişilebilir destekleyici dokümanlar ekleyin.",
        "en": "If possible, include accessible supporting documents to strengthen retained evidence.",
    },
    "dash.analysis.tga.literature.technical_details_title": {
        "tr": "Teknik arama ayrıntıları",
        "en": "Technical search details",
    },
    "dash.analysis.tga.literature.technical.provider_status": {"tr": "Sağlayıcı durumu", "en": "Provider status"},
    "dash.analysis.tga.literature.technical.no_results_reason": {"tr": "Sonuç alınamama nedeni", "en": "No-results reason"},
    "dash.analysis.tga.literature.technical.source_count": {"tr": "Kaynak sayısı", "en": "Source count"},
    "dash.analysis.tga.literature.technical.citation_count": {"tr": "Atıf sayısı", "en": "Citation count"},
    "dash.analysis.tga.literature.technical.provider_note": {"tr": "Sağlayıcı notu", "en": "Provider note"},
    "dash.analysis.tga.literature.technical.query": {"tr": "Teknik sorgu", "en": "Technical query"},
    "dash.analysis.tga.literature.technical.search_mode": {"tr": "Arama modu", "en": "Search mode"},
    "dash.analysis.tga.literature.technical.subject_trust": {"tr": "Konu güveni", "en": "Subject trust"},
    "dash.analysis.tga.literature.technical.display_terms": {"tr": "Görünen terimler", "en": "Display terms"},
    "dash.analysis.tga.literature.technical.fallback_queries": {"tr": "Yedek sorgular", "en": "Fallback queries"},
    "dash.analysis.tga.literature.evidence.provider_prefix": {"tr": "Kaynak: {source}", "en": "Source: {source}"},
    "dash.analysis.tga.literature.evidence.citations_prefix": {"tr": "Bağlı atıflar: {titles}", "en": "Linked citations: {titles}"},
    "dash.analysis.tga.literature.evidence.generic_title": {"tr": "Kalıcı literatür kaynağı", "en": "Retained literature reference"},
    "dash.analysis.tga.workflow_guide.title": {"tr": "İş Akışı Rehberi", "en": "Workflow Guide"},
    "dash.analysis.tga.workflow_guide.intro": {
        "tr": "Bu sayfa proje verisinde sunucu tarafı analiz çalıştırır. Kısa yol:",
        "en": "This page runs server-side analysis on workspace data. Short path:",
    },
    "dash.analysis.tga.workflow_guide.step1": {
        "tr": "Kurulum’da uygun TGA veri setini ve birim modunu seçin; ham kalite panelini gözden geçirin.",
        "en": "In Setup, pick a TGA dataset and unit mode; skim the raw quality panel.",
    },
    "dash.analysis.tga.workflow_guide.step2": {
        "tr": "İşleme’de yumuşatma ve adım algılamayı ayarlayın; gerektiğinde preset yükleyin veya Geri Al / İleri Al / Sıfırla kullanın.",
        "en": "In Processing, tune smoothing and step detection; load a preset if needed, or use Undo / Redo / Reset.",
    },
    "dash.analysis.tga.workflow_guide.step3": {
        "tr": "Çalıştır’da analizi başlatın; adımlar, DTG, doğrulama ve literatürü sonuç sütununda inceleyin.",
        "en": "In Run, start analysis; review steps, DTG, validation, and literature in the results column.",
    },
    "dash.analysis.tga.workflow_guide.step4": {
        "tr": "Rapor ve dışa aktarma için şekil yakalama ve proje yenilemesi mevcut akışta kalır.",
        "en": "Figure capture and project refresh remain as today for reporting and export.",
    },
    "dash.analysis.tga.raw_quality.card_title": {"tr": "Ham Veri Kalitesi", "en": "Raw Data Quality"},
    "dash.analysis.tga.raw_quality.card_hint": {
        "tr": "Çalıştırmadan önce veri setinin sağlamlığını değerlendirin.",
        "en": "Assess dataset sanity before running analysis.",
    },
    "dash.analysis.tga.raw_quality.empty_missing_series": {
        "tr": "Veri yok veya sıcaklık/sinyal kolonları çıkarılamadı.",
        "en": "No data or temperature/signal columns could not be extracted.",
    },
    "dash.analysis.tga.raw_quality.empty_too_few_points": {
        "tr": "Yeterli veri noktası yok (önizleme).",
        "en": "Not enough data points for a preview.",
    },
    "dash.analysis.tga.raw_quality.pick_dataset": {
        "tr": "Önizleme için bir veri seti seçin.",
        "en": "Select a dataset for the preview.",
    },
    "dash.analysis.tga.raw_quality.load_failed": {
        "tr": "Veri yüklenemedi: {error}",
        "en": "Could not load data: {error}",
    },
    "dash.analysis.tga.raw_quality.stat_points": {"tr": "{n:,} nokta", "en": "{n:,} points"},
    "dash.analysis.tga.raw_quality.stat_temp_range": {
        "tr": "Sıcaklık: {t0:.1f}–{t1:.1f} {u}",
        "en": "Temperature: {t0:.1f}–{t1:.1f} {u}",
    },
    "dash.analysis.tga.raw_quality.stat_mass_range": {
        "tr": "Kütle sinyali: {s0:.4f}–{s1:.4f} {u}",
        "en": "Mass signal: {s0:.4f}–{s1:.4f} {u}",
    },
    "dash.analysis.tga.raw_quality.stat_apparent_change": {
        "tr": "Görünen toplam sinyal değişimi: {chg:.4f} {u}",
        "en": "Apparent total signal span: {chg:.4f} {u}",
    },
    "dash.analysis.tga.raw_quality.grade_label": {"tr": "Sinyal notu (özet):", "en": "Signal grade (summary):"},
    "dash.analysis.tga.raw_quality.grade_good": {"tr": "İyi", "en": "Good"},
    "dash.analysis.tga.raw_quality.grade_fair": {"tr": "Orta", "en": "Fair"},
    "dash.analysis.tga.raw_quality.grade_poor": {"tr": "Zayıf", "en": "Poor"},
    "dash.analysis.tga.raw_quality.hint.temperature_non_monotonic": {
        "tr": "Sıcaklık ekseni genelde monoton değil; soğuma segmenti veya eksen tersliği olabilir.",
        "en": "Temperature axis is not mostly monotonic; cooling segment or inverted axis is possible.",
    },
    "dash.analysis.tga.raw_quality.hint.temperature_mostly_decreasing": {
        "tr": "Sıcaklık çoğunlukla azalıyor; veri yönünü doğrulayın.",
        "en": "Temperature mostly decreases; confirm scan direction.",
    },
    "dash.analysis.tga.raw_quality.hint.mass_trend_increasing": {
        "tr": "Kütle sinyali çoğunlukla artıyor; birim modu veya kalan kütle vs. kayıp yorumunu kontrol edin.",
        "en": "Mass signal mostly increases; check unit mode (remaining mass vs loss).",
    },
    "dash.analysis.tga.raw_quality.hint.mass_trend_decreasing": {
        "tr": "Kütle sinyali çoğunlukla azalıyor (TGA için tipik).",
        "en": "Mass signal mostly decreases (typical for TGA).",
    },
    "dash.analysis.tga.processing.history_title": {"tr": "İşleme geçmişi", "en": "Processing history"},
    "dash.analysis.tga.processing.history_hint": {
        "tr": "Yalnızca yumuşatma ve adım algılama taslağını etkiler; preset adı ayrı tutulur.",
        "en": "Affects smoothing and step-detection draft only; preset name is kept separately.",
    },
    "dash.analysis.tga.processing.undo_btn": {"tr": "Geri al", "en": "Undo"},
    "dash.analysis.tga.processing.redo_btn": {"tr": "İleri al", "en": "Redo"},
    "dash.analysis.tga.processing.reset_btn": {"tr": "Varsayılanlara dön", "en": "Reset to defaults"},
    "dash.analysis.tga.processing.history_status_undo": {"tr": "Önceki işleme taslağı geri yüklendi.", "en": "Restored previous processing draft."},
    "dash.analysis.tga.processing.history_status_redo": {"tr": "Sonraki işleme taslağı geri yüklendi.", "en": "Restored next processing draft."},
    "dash.analysis.tga.processing.history_status_reset": {
        "tr": "İşleme varsayılanlarına dönüldü; preset kirli durumu şablona göre güncellenir.",
        "en": "Processing reset to defaults; preset dirty state updates against your template.",
    },
    "dash.analysis.tga.step_ref.no_midpoint": {"tr": "—", "en": "—"},
    "dash.analysis.tga.step_ref.neutral": {
        "tr": "15 °C içinde bilinen ayrışma referansı yok.",
        "en": "No known decomposition reference within 15 °C.",
    },
    "dash.analysis.tga.step_ref.badge": {"tr": "Ref", "en": "Ref"},
    "dash.analysis.tga.step_ref.line": {
        "tr": "{name} @ {rt:.1f} °C · ΔT {sg}{dv:.1f} °C",
        "en": "{name} @ {rt:.1f} °C · ΔT {sg}{dv:.1f} °C",
    },
    "dash.analysis.tga.summary.atmosphere_label": {"tr": "Atmosfer", "en": "Atmosphere"},
    "dash.analysis.tga.summary.residual_label": {"tr": "Kalıntı kütle @ hedef", "en": "Residual mass @ target"},
    "dash.analysis.tga.summary.residual_item": {
        "tr": "{target} °C: {value}",
        "en": "{target} °C: {value}",
    },
    "dash.analysis.tga.summary.residual_withheld_item": {
        "tr": "{target} °C: saklandı ({reason})",
        "en": "{target} °C: withheld ({reason})",
    },
    "dash.analysis.tga.summary.dtg_per_min_label": {"tr": "DTG %/min", "en": "DTG %/min"},
    "dash.analysis.tga.summary.dtg_per_min_traceable": {
        "tr": "izlenebilir ısıtma hızı ile hesaplandı",
        "en": "computed from traceable heating rate",
    },
    "dash.analysis.tga.summary.dtg_per_min_withheld": {
        "tr": "saklandı ({reason})",
        "en": "withheld ({reason})",
    },
    "dash.analysis.tga.dtg.trace_name_per_min": {"tr": "DTG %/min", "en": "DTG %/min"},
    "dash.analysis.dta.title": {"tr": "DTA analizi", "en": "DTA Analysis"},
    "dash.analysis.dta.caption": {
        "tr": "Numune ile referans arasındaki sıcaklık farkından ısıl olayları bulun.",
        "en": "Find thermal events from the temperature difference between sample and reference.",
    },
    "dash.analysis.dta.run_btn": {"tr": "DTA analizini çalıştır", "en": "Run DTA Analysis"},
    "dash.analysis.dta.empty_import": {"tr": "Önce bir DTA dosyası içe aktarın.", "en": "Import a DTA file first."},
    "dash.analysis.dta.workflow_fallback": {"tr": "DTA analiz iş akışı.", "en": "DTA analysis workflow."},
    "dash.analysis.dta.direction.exo": {"tr": "Ekzo", "en": "Exo"},
    "dash.analysis.dta.direction.endo": {"tr": "Endo", "en": "Endo"},
    "dash.analysis.dta.template.dta.general.label": {"tr": "Genel DTA", "en": "General DTA"},
    "dash.analysis.dta.template.dta.thermal_events.label": {"tr": "Termal olay taraması", "en": "Thermal Event Screening"},
    "dash.analysis.dta.template.dta.general.desc": {
        "tr": "Genel DTA: Savitzky-Golay yumuşatma, ASLS taban çizgisi, çift yönlü tepe algılama (ekzotermik + endotermik).",
        "en": "General DTA: Savitzky-Golay smoothing, ASLS baseline, bidirectional peak detection (exothermic + endothermic).",
    },
    "dash.analysis.dta.template.dta.thermal_events.desc": {
        "tr": "Termal olay taraması: Daha geniş yumuşatma penceresi, karmaşık termal geçmişler için daha toleranslı tepe algılama.",
        "en": "Thermal Event Screening: Wider smoothing window, more permissive peak detection for complex thermal histories.",
    },
    "dash.analysis.dta.tab.setup": {"tr": "Kurulum", "en": "Setup"},
    "dash.analysis.dta.tab.processing": {"tr": "İşleme", "en": "Processing"},
    "dash.analysis.dta.tab.run": {"tr": "Çalıştır", "en": "Run"},
    "dash.analysis.dta.presets.title": {"tr": "İşleme Presetleri", "en": "Processing Presets"},
    "dash.analysis.dta.presets.caption": {
        "tr": "{analysis_type} presetleri: {count}/{max_count}",
        "en": "{analysis_type} presets: {count}/{max_count}",
    },
    "dash.analysis.dta.presets.select_label": {"tr": "Kayıtlı presetler", "en": "Saved Presets"},
    "dash.analysis.dta.presets.select_placeholder": {"tr": "— Preset seçin —", "en": "— Select preset —"},
    "dash.analysis.dta.presets.apply_btn": {"tr": "Preseti uygula", "en": "Apply Preset"},
    "dash.analysis.dta.presets.delete_btn": {"tr": "Preseti sil", "en": "Delete Preset"},
    "dash.analysis.dta.presets.save_name_label": {"tr": "Yeni preset adı", "en": "New Preset Name"},
    "dash.analysis.dta.presets.save_name_placeholder": {"tr": "Preset adı", "en": "Preset name"},
    "dash.analysis.dta.presets.save_btn": {"tr": "Mevcut ayarları kaydet", "en": "Save Current Settings"},
    "dash.analysis.dta.presets.applied": {
        "tr": "'{preset}' presetinin ayarları uygulandı.",
        "en": "Applied preset '{preset}'.",
    },
    "dash.analysis.dta.presets.saved": {
        "tr": "'{preset}' presetine kaydedildi ({template}).",
        "en": "Saved preset '{preset}' ({template}).",
    },
    "dash.analysis.dta.presets.deleted": {
        "tr": "'{preset}' preseti silindi.",
        "en": "Deleted preset '{preset}'.",
    },
    "dash.analysis.dta.presets.save_failed": {
        "tr": "Preset kaydedilemedi: {error}",
        "en": "Could not save preset: {error}",
    },
    "dash.analysis.dta.presets.delete_failed": {
        "tr": "Preset silinemedi: {error}",
        "en": "Could not delete preset: {error}",
    },
    "dash.analysis.dta.presets.apply_failed": {
        "tr": "Preset uygulanamadı: {error}",
        "en": "Could not apply preset: {error}",
    },
    "dash.analysis.dta.presets.list_failed": {
        "tr": "Preset listesi alınamadı: {error}",
        "en": "Could not load presets: {error}",
    },
    "dash.analysis.dta.presets.save_name_required": {
        "tr": "Preset adı gereklidir.",
        "en": "Preset name is required.",
    },
    "dash.analysis.dta.presets.select_required": {
        "tr": "Önce bir preset seçin.",
        "en": "Select a preset first.",
    },
    "dash.analysis.dta.presets.help.overview": {
        "tr": "Mevcut işleme ayarlarını adlandırılmış bir preset olarak kaydedin, ardından yeni veri setlerinde tek tıkla yeniden uygulayın. Analiz türü başına en fazla 10 preset.",
        "en": "Save the current processing settings as a named preset, then re-apply them to new datasets with one click. Up to 10 presets per analysis type.",
    },
    "dash.analysis.dta.summary.card_title": {"tr": "Analiz Özeti", "en": "Analysis Summary"},
    "dash.analysis.dta.summary.dataset_label": {"tr": "Veri Seti", "en": "Dataset"},
    "dash.analysis.dta.summary.sample_label": {"tr": "Numune", "en": "Sample"},
    "dash.analysis.dta.summary.mass_label": {"tr": "Kütle", "en": "Mass"},
    "dash.analysis.dta.summary.heating_rate_label": {"tr": "Isıtma Hızı", "en": "Heating Rate"},
    "dash.analysis.dta.summary.mass_unit": {"tr": "mg", "en": "mg"},
    "dash.analysis.dta.summary.heating_rate_unit": {"tr": "°C/dk", "en": "°C/min"},
    "dash.analysis.dta.summary.empty": {
        "tr": "Sonuç yok — önce analizi çalıştırın.",
        "en": "No results yet — run the analysis first.",
    },
    "dash.analysis.dta.quality.card_title": {"tr": "Doğrulama ve kalite", "en": "Validation and quality"},
    "dash.analysis.dta.quality.status_label": {"tr": "Durum:", "en": "Status:"},
    "dash.analysis.dta.quality.warnings_label": {"tr": "Uyarılar:", "en": "Warnings:"},
    "dash.analysis.dta.quality.issues_label": {"tr": "Sorunlar:", "en": "Issues:"},
    "dash.analysis.dta.quality.empty": {
        "tr": "Sonuç yok — kalite özeti analiz çalıştırıldığında görünür.",
        "en": "No results yet — quality summary appears after you run an analysis.",
    },
    "dash.analysis.dta.raw_metadata.card_title": {"tr": "Ham üst veri (metadata)", "en": "Raw dataset metadata"},
    "dash.analysis.dta.raw_metadata.empty": {
        "tr": "Üst veri yok veya henüz yüklenmedi.",
        "en": "No metadata loaded yet.",
    },
    "dash.analysis.dta.processing.expand_summary": {
        "tr": "Uygulanan işleme özeti",
        "en": "Applied processing summary",
    },
    "dash.analysis.dta.processing.block_smoothing": {"tr": "Yumuşatma parametreleri", "en": "Smoothing parameters"},
    "dash.analysis.dta.processing.block_baseline": {"tr": "Taban çizgisi parametreleri", "en": "Baseline parameters"},
    "dash.analysis.dta.processing.block_peaks": {"tr": "Tepe algılama parametreleri", "en": "Peak detection parameters"},
    "dash.analysis.dta.smoothing.title": {"tr": "Yumuşatma", "en": "Smoothing"},
    "dash.analysis.dta.smoothing.method": {"tr": "Yumuşatma yöntemi", "en": "Smoothing Method"},
    "dash.analysis.dta.smoothing.window": {"tr": "Pencere uzunluğu", "en": "Window Length"},
    "dash.analysis.dta.smoothing.polyorder": {"tr": "Polinom derecesi", "en": "Polynomial Order"},
    "dash.analysis.dta.smoothing.sigma": {"tr": "Sigma", "en": "Sigma"},
    "dash.analysis.dta.smoothing.apply_btn": {"tr": "Yumuşatmayı uygula", "en": "Apply Smoothing"},
    "dash.analysis.dta.smoothing.applied": {"tr": "Uygulandı", "en": "Applied"},
    "dash.analysis.dta.smoothing.help.method": {
        "tr": "Savitzky-Golay tepe şeklini korur; Moving Average basit ve hızlıdır; Gaussian en pürüzsüz eğriyi verir.",
        "en": "Savitzky-Golay preserves peak shape; Moving Average is simple and fast; Gaussian gives the smoothest curve.",
    },
    "dash.analysis.dta.smoothing.help.window": {
        "tr": "Ortalamaya dahil edilen nokta sayısı. Büyük değerler daha fazla yumuşatır ama küçük tepeleri bulanıklaştırır. Tek sayı olmalı; tipik DTA eğrileri için 7-15.",
        "en": "Number of points averaged. Larger values smooth more but can blur small peaks. Must be odd; try 7-15 for typical DTA traces.",
    },
    "dash.analysis.dta.smoothing.help.polyorder": {
        "tr": "Savitzky-Golay için polinom derecesi. Yüksek dereceler keskin tepeleri korur ancak gürültüyü geri getirebilir. Genellikle 2-4.",
        "en": "Polynomial order for Savitzky-Golay. Higher orders preserve sharp peaks but may re-introduce noise. Usually 2-4.",
    },
    "dash.analysis.dta.smoothing.help.sigma": {
        "tr": "Gaussian çekirdek genişliği. Büyük sigma = daha güçlü yumuşatma. 1.0-3.0 ile başlayın, taban hâlâ gürültülüyse artırın.",
        "en": "Gaussian kernel width. Larger sigma = stronger smoothing. Start from 1.0-3.0 and raise if the baseline is still noisy.",
    },
    "dash.analysis.dta.undo_btn": {"tr": "Geri al", "en": "Undo"},
    "dash.analysis.dta.redo_btn": {"tr": "Yinele", "en": "Redo"},
    "dash.analysis.dta.reset_btn": {"tr": "Sıfırla", "en": "Reset"},
    "dash.analysis.dta.processing.history_hint": {
        "tr": "Yalnızca işleme taslağını (yumuşatma, taban çizgisi, tepe algılama) etkiler; preset seçimi ayrı tutulur.",
        "en": "Affects the processing draft (smoothing, baseline, peak detection) only; preset selection is kept separate.",
    },
    "dash.analysis.dta.processing.history_title": {"tr": "İşleme geçmişi", "en": "Processing history"},
    "dash.analysis.dta.processing.undo_btn": {"tr": "Geri al", "en": "Undo"},
    "dash.analysis.dta.processing.redo_btn": {"tr": "İleri al", "en": "Redo"},
    "dash.analysis.dta.processing.reset_btn": {"tr": "Varsayılanlara dön", "en": "Reset to defaults"},
    "dash.analysis.dta.processing.history_status_undo": {
        "tr": "Önceki işleme taslağı geri yüklendi.",
        "en": "Restored previous processing draft.",
    },
    "dash.analysis.dta.processing.history_status_redo": {
        "tr": "Sonraki işleme taslağı geri yüklendi.",
        "en": "Restored next processing draft.",
    },
    "dash.analysis.dta.processing.history_status_reset": {
        "tr": "İşleme varsayılanlarına dönüldü.",
        "en": "Processing reset to defaults.",
    },
    "dash.analysis.dta.baseline.title": {"tr": "Taban çizgisi", "en": "Baseline"},
    "dash.analysis.dta.baseline.method": {"tr": "Taban çizgisi yöntemi", "en": "Baseline Method"},
    "dash.analysis.dta.baseline.lam": {"tr": "Lambda (AsLS / airPLS)", "en": "Lambda (AsLS / airPLS)"},
    "dash.analysis.dta.baseline.p": {"tr": "Asimetri p (asls)", "en": "Asymmetry p (asls)"},
    "dash.analysis.dta.baseline.poly_order": {"tr": "Polinom derecesi", "en": "Polynomial order"},
    "dash.analysis.dta.baseline.max_half_window": {"tr": "Maks. yarım pencere", "en": "Max half-window"},
    "dash.analysis.dta.baseline.n_anchors": {"tr": "Ankraj sayısı", "en": "Anchor count"},
    "dash.analysis.dta.baseline.apply_btn": {"tr": "Taban çizgisini uygula", "en": "Apply Baseline"},
    "dash.analysis.dta.baseline.applied": {"tr": "Uygulandı", "en": "Applied"},
    "dash.analysis.dta.baseline.help.method": {
        "tr": "İki yönlü (otomatik) tabanı yerel pürüzlülüğe göre seçer; endoterm ve ekzotermleri birlikte korur, varsayılan budur. AsLS, airPLS, SNIP, ModPoly/iModPoly ve Rubberband tek yönlüdür: tabanı alttan sararlar ve aşağı bakan endotermlere çökerler — yalnızca tek yönlü olay içeren eğrilerde kullanın. Linear düz çizgi uydurur; Spline ankraj noktalarıyla uyar.",
        "en": "Two-sided (auto), the default, picks baseline points by local roughness and keeps endotherms and exotherms alike. AsLS, airPLS, SNIP, ModPoly/iModPoly and Rubberband are one-sided: they wrap the signal from below and sink into downward endotherms — use them only for curves whose events all point one way. Linear fits a straight line; Spline fits through anchor points.",
    },
    "dash.analysis.dta.baseline.help.lam": {
        "tr": "AsLS / airPLS taban sertliği. Yüksek değerler (1e7+) tabanı düz tutar; düşük değerler (1e4) tepeleri takip etmesine izin verir — gerçek olayları yutma riski vardır.",
        "en": "AsLS / airPLS baseline stiffness. Higher values (1e7+) keep the baseline flat; lower values (1e4) let it follow peaks — risks absorbing real events.",
    },
    "dash.analysis.dta.baseline.help.p": {
        "tr": "AsLS asimetri. Küçük değerler (0.001-0.01) tabanı ekzotermik tepelerin altına iter; endotermlerin üzerinden geçmesi gerekiyorsa 0.1-0.5 kullanın.",
        "en": "AsLS asymmetry. Small values (0.001-0.01) push the baseline below exothermic peaks; use 0.1-0.5 when the baseline should pass above endotherms.",
    },
    "dash.analysis.dta.baseline.help.poly_order": {
        "tr": "ModPoly / iModPoly için polinom derecesi. Daha yüksek dereceler daha karmaşık arka planlara uyar; tipik aralık 3-8.",
        "en": "Polynomial order for ModPoly / iModPoly. Higher orders fit more complex backgrounds; typical range 3-8.",
    },
    "dash.analysis.dta.baseline.help.max_half_window": {
        "tr": "SNIP yarım pencere boyutu. Büyük değerler daha geniş arka plan özelliklerini kırpar; tipik aralık 20-100.",
        "en": "SNIP half-window size. Larger values clip broader background features; typical range 20-100.",
    },
    "dash.analysis.dta.baseline.help.n_anchors": {
        "tr": "Spline tabanı için otomatik seçilen ankraj noktası sayısı. Daha fazla ankraj sinyali daha yakından izler; tipik aralık 4-10.",
        "en": "Number of automatically selected anchor points for the Spline baseline. More anchors follow the signal more closely; typical range 4-10.",
    },
    "dash.analysis.dta.peaks.title": {"tr": "Tepe algılama", "en": "Peak Detection"},
    "dash.analysis.dta.peaks.detect_exo": {"tr": "Ekzotermik algıla", "en": "Detect Exothermic"},
    "dash.analysis.dta.peaks.detect_endo": {"tr": "Endotermik algıla", "en": "Detect Endothermic"},
    "dash.analysis.dta.peaks.prominence": {"tr": "Belirginlik (0 = otomatik)", "en": "Prominence (0 = auto)"},
    "dash.analysis.dta.peaks.distance": {"tr": "Min. mesafe (örnek)", "en": "Min Distance (samples)"},
    "dash.analysis.dta.peaks.apply_btn": {"tr": "Tepeleri uygula", "en": "Apply Peaks"},
    "dash.analysis.dta.peaks.applied": {"tr": "Uygulandı", "en": "Applied"},
    "dash.analysis.dta.peaks.help.detect_exo": {
        "tr": "Ekzotermik tepeleri raporla (ısı salan olaylar: kristalizasyon, oksidasyon vb.).",
        "en": "Report exothermic peaks (heat-releasing events such as crystallization or oxidation).",
    },
    "dash.analysis.dta.peaks.help.detect_endo": {
        "tr": "Endotermik tepeleri raporla (ısı soğuran olaylar: erime, ayrışma vb.).",
        "en": "Report endothermic peaks (heat-absorbing events such as melting or decomposition).",
    },
    "dash.analysis.dta.peaks.help.prominence": {
        "tr": "Bir tepenin çevresine göre minimum göreli yüksekliği. 0 = otomatik eşik (sinyal aralığının ~%5'i). Gürültüyü yok saymak için artırın; küçük olayları yakalamak için düşürün.",
        "en": "Minimum relative height a peak must stand above its surroundings. 0 = auto-threshold (~5% of signal range). Raise to ignore noise; lower to catch subtle events.",
    },
    "dash.analysis.dta.peaks.help.distance": {
        "tr": "Bitişik tepeler arasındaki minimum örnek mesafesi. Yakın olayları tek tepede birleştirmek için artırın; ikili tepeleri ayrı tutmak için düşürün.",
        "en": "Minimum sample separation between adjacent peaks. Raise to merge closely-spaced events into one; lower to keep doublets separate.",
    },
    "dash.analysis.dta.literature.title": {"tr": "Literatür karşılaştırma", "en": "Literature Compare"},
    "dash.analysis.dta.literature.ready": {
        "tr": "Kaydedilmiş DTA sonucunu literatür kaynaklarıyla karşılaştırın.",
        "en": "Compare the saved DTA result to literature sources.",
    },
    "dash.analysis.dta.literature.empty": {
        "tr": "Literatür karşılaştırmasını etkinleştirmek için önce bir DTA analizi çalıştırın.",
        "en": "Run a DTA analysis first to enable literature comparison.",
    },
    "dash.analysis.dta.literature.max_claims": {"tr": "Yorum cümlesi sayısı", "en": "Interpretation claims"},
    "dash.analysis.dta.literature.persist": {"tr": "Projeye kaydet", "en": "Persist to project"},
    "dash.analysis.dta.literature.compare_btn": {"tr": "Karşılaştır", "en": "Compare"},
    "dash.analysis.dta.literature.claims": {"tr": "İddialar", "en": "Claims"},
    "dash.analysis.dta.literature.claims_empty": {"tr": "İddia döndürülmedi.", "en": "No claims returned."},
    "dash.analysis.dta.literature.comparisons": {"tr": "Karşılaştırmalar", "en": "Comparisons"},
    "dash.analysis.dta.literature.comparisons_empty": {"tr": "Karşılaştırma döndürülmedi.", "en": "No comparisons returned."},
    "dash.analysis.dta.literature.citations": {"tr": "Atıflar", "en": "Citations"},
    "dash.analysis.dta.literature.citations_empty": {"tr": "Atıf döndürülmedi.", "en": "No citations returned."},
    "dash.analysis.dta.literature.missing_result": {
        "tr": "Önce bir DTA analizi çalıştırın.",
        "en": "Run a DTA analysis first.",
    },
    "dash.analysis.dta.literature.error": {
        "tr": "Literatür karşılaştırması başarısız: {error}",
        "en": "Literature compare failed: {error}",
    },
    "dash.analysis.dta.literature.success": {
        "tr": "Literatür karşılaştırması alındı.",
        "en": "Literature comparison retrieved.",
    },
    "dash.analysis.dta.literature.status.evidence_found": {
        "tr": "Kalıcı literatür kanıtı bulundu.",
        "en": "Retained literature evidence was found.",
    },
    "dash.analysis.dta.literature.status.evidence_found_detail": {
        "tr": "Kalıcı kaynakları bu yorum için bağlamsal destek olarak kullanın.",
        "en": "Use retained references as contextual support for this interpretation.",
    },
    "dash.analysis.dta.literature.status.limited_evidence": {
        "tr": "Kalıcı literatür kanıtı sınırlı.",
        "en": "Retained literature evidence is limited.",
    },
    "dash.analysis.dta.literature.status.limited_evidence_detail": {
        "tr": "Kalıcı kaynaklar bulundu, ancak kanıtlar temkinli bağlamsal destek olarak yorumlanmalıdır.",
        "en": "Retained references were found, but the evidence should be treated as cautious contextual support.",
    },
    "dash.analysis.dta.literature.status.claims_without_evidence": {
        "tr": "Yorum iddiaları üretildi, ancak kalıcı literatür kanıtı bulunamadı.",
        "en": "Interpretation claims were generated, but no retained literature evidence was found.",
    },
    "dash.analysis.dta.literature.status.no_evidence": {
        "tr": "Kalıcı literatür kanıtı bulunamadı.",
        "en": "No retained literature evidence was found.",
    },
    "dash.analysis.dta.literature.status.reason.provider_unavailable": {
        "tr": "Canlı literatür araması sağlayıcı kullanılamadığı için tamamlanamadı.",
        "en": "Live literature search could not complete because the provider was unavailable.",
    },
    "dash.analysis.dta.literature.status.reason.request_failed": {
        "tr": "Sağlayıcı isteği bu çalıştırma için kullanılabilir bir literatür yanıtı döndürmedi.",
        "en": "The provider request did not return a usable literature response for this run.",
    },
    "dash.analysis.dta.literature.status.reason.not_configured": {
        "tr": "Bu ortamda canlı literatür araması yapılandırılmadı.",
        "en": "Live literature search is not configured in this environment.",
    },
    "dash.analysis.dta.literature.status.not_configured_setup_hint": {
        "tr": "Canlı arama için sunucu ortamına MATERIALSCOPE_OPENALEX_EMAIL (önerilir) veya MATERIALSCOPE_OPENALEX_API_KEY ekleyin; "
        "veya demo için MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK=1 kullanın. Ortam değişkenlerinden sonra uygulamayı yeniden başlatın.",
        "en": "To enable live search, set MATERIALSCOPE_OPENALEX_EMAIL (recommended) or MATERIALSCOPE_OPENALEX_API_KEY in the server environment, "
        "or set MATERIALSCOPE_LITERATURE_FIXTURE_FALLBACK=1 for bundled demo fixtures. Restart the app after changing environment variables.",
    },
    "dash.analysis.dta.literature.status.reason.query_too_narrow": {
        "tr": "Mevcut literatür sorgusu, kullanılabilir kaynakları elde tutmak için çok dardı.",
        "en": "The current literature query was too narrow to retain usable references.",
    },
    "dash.analysis.dta.literature.status.reason.no_retained": {
        "tr": "Bu yorum için mevcut çalıştırmada elde tutulabilir literatür kanıtı bulunamadı.",
        "en": "No retainable literature evidence was found for this interpretation in the current run.",
    },
    "dash.analysis.dta.literature.claims_generated": {
        "tr": "Üretilen yorum iddiaları",
        "en": "Generated interpretation claims",
    },
    "dash.analysis.dta.literature.claims_note": {
        "tr": "Bu iddialar analiz yorumundan üretilir; tek başına kalıcı dış literatür kanıtı sayılmaz.",
        "en": "These claims are generated from the analysis interpretation and are not retained external literature evidence on their own.",
    },
    "dash.analysis.dta.literature.retained_evidence_title": {
        "tr": "Kalıcı literatür kanıtı",
        "en": "Retained literature evidence",
    },
    "dash.analysis.dta.literature.relevant_references": {
        "tr": "İlgili kalıcı kaynaklar",
        "en": "Relevant retained references",
    },
    "dash.analysis.dta.literature.relevant_references_empty": {
        "tr": "İlgili kalıcı kaynak bulunamadı.",
        "en": "No relevant retained references were found.",
    },
    "dash.analysis.dta.literature.alternative_references": {
        "tr": "Alternatif veya doğrulayıcı olmayan kaynaklar",
        "en": "Alternative or non-validating references",
    },
    "dash.analysis.dta.literature.alternative_references_empty": {
        "tr": "Alternatif veya doğrulayıcı olmayan kalıcı kaynak bulunamadı.",
        "en": "No alternative or non-validating references were retained.",
    },
    "dash.analysis.dta.literature.no_evidence_title": {
        "tr": "Kalıcı literatür kanıtı yok",
        "en": "No retained literature evidence",
    },
    "dash.analysis.dta.literature.follow_up.refine_query": {
        "tr": "Kalıcı kanıt kalitesini artırmak için numune/olay ifadesini daha seçici hale getirin.",
        "en": "Try a narrower sample/event phrasing to improve retained evidence quality.",
    },
    "dash.analysis.dta.literature.follow_up.retry_provider": {
        "tr": "Bu ortamda canlı sağlayıcı erişimi hazır olduğunda yeniden deneyin.",
        "en": "Retry when live provider access is available for this environment.",
    },
    "dash.analysis.dta.literature.follow_up.add_accessible_sources": {
        "tr": "Mümkünse kalıcı kanıtı güçlendirmek için erişilebilir destekleyici dokümanlar ekleyin.",
        "en": "If possible, include accessible supporting documents to strengthen retained evidence.",
    },
    "dash.analysis.dta.literature.technical_details_title": {
        "tr": "Teknik arama ayrıntıları",
        "en": "Technical search details",
    },
    "dash.analysis.dta.literature.technical.provider_status": {"tr": "Sağlayıcı durumu", "en": "Provider status"},
    "dash.analysis.dta.literature.technical.no_results_reason": {"tr": "Sonuç alınamama nedeni", "en": "No-results reason"},
    "dash.analysis.dta.literature.technical.source_count": {"tr": "Kaynak sayısı", "en": "Source count"},
    "dash.analysis.dta.literature.technical.citation_count": {"tr": "Atıf sayısı", "en": "Citation count"},
    "dash.analysis.dta.literature.technical.provider_note": {"tr": "Sağlayıcı notu", "en": "Provider note"},
    "dash.analysis.dta.literature.technical.query": {"tr": "Teknik sorgu", "en": "Technical query"},
    "dash.analysis.dta.literature.evidence.provider_prefix": {"tr": "Kaynak: {source}", "en": "Source: {source}"},
    "dash.analysis.dta.literature.evidence.citations_prefix": {"tr": "Bağlı atıflar: {titles}", "en": "Linked citations: {titles}"},
    "dash.analysis.dta.literature.evidence.generic_title": {"tr": "Kalıcı literatür kaynağı", "en": "Retained literature reference"},
    "dash.analysis.ftir.title": {"tr": "FTIR analizi", "en": "FTIR Analysis"},
    "dash.analysis.ftir.caption": {
        "tr": "FTIR spektrumunuzdaki bantları bulun ve kütüphanedeki malzemelerle karşılaştırın.",
        "en": "Find the bands in your FTIR spectrum and compare them with materials in the library.",
    },
    "dash.analysis.ftir.run_btn": {"tr": "FTIR analizini çalıştır", "en": "Run FTIR Analysis"},
    "dash.analysis.ftir.empty_import": {"tr": "Önce bir FTIR dosyası içe aktarın.", "en": "Import an FTIR file first."},
    "dash.analysis.ftir.workflow_fallback": {"tr": "FTIR analiz iş akışı.", "en": "FTIR analysis workflow."},
    "dash.analysis.ftir.template.ftir.general.label": {"tr": "Genel FTIR", "en": "General FTIR"},
    "dash.analysis.ftir.template.ftir.functional_groups.label": {"tr": "Fonksiyonel grup taraması", "en": "Functional Group Screening"},
    "dash.analysis.ftir.template.ftir.general.desc": {
        "tr": "Genel FTIR: hareketli ortalama yumuşatma, doğrusal taban çizgisi, vektör normalizasyonu, tepe algılama, kosinüs/Pearson benzerliği.",
        "en": "General FTIR: Moving-average smoothing, linear baseline, vector normalization, peak detection, cosine/Pearson similarity matching.",
    },
    "dash.analysis.ftir.template.ftir.functional_groups.desc": {
        "tr": "Fonksiyonel grup taraması: daha kısa yumuşatma, daha toleranslı tepe algılama, fonksiyonel grup tanıma için daha geniş benzerlik.",
        "en": "Functional Group Screening: Shorter smoothing window, more permissive peak detection, broader similarity matching for functional group identification.",
    },
    "dash.analysis.ftir.summary.empty": {"tr": "FTIR analiz özeti boş.", "en": "FTIR analysis summary is empty."},
    "dash.analysis.ftir.summary.card_title": {"tr": "Analiz Özeti", "en": "Analysis Summary"},
    "dash.analysis.ftir.summary.instrument_label": {"tr": "Cihaz", "en": "Instrument"},
    "dash.analysis.ftir.summary.vendor_label": {"tr": "Üretici", "en": "Vendor"},
    "dash.analysis.ftir.summary.dataset_label": {"tr": "Veri Seti", "en": "Dataset"},
    "dash.analysis.ftir.summary.sample_label": {"tr": "Numune", "en": "Sample"},
    "dash.analysis.ftir.tab.setup": {"tr": "Kurulum", "en": "Setup"},
    "dash.analysis.ftir.tab.processing": {"tr": "İşleme", "en": "Processing"},
    "dash.analysis.ftir.tab.run": {"tr": "Çalıştır", "en": "Run"},
    "dash.analysis.ftir.presets.title": {"tr": "FTIR presetleri", "en": "FTIR Presets"},
    "dash.analysis.ftir.presets.help.overview": {
        "tr": (
            "İş akışı şablonunu ve tam FTIR işleme taslağını (yumuşatma, taban çizgisi, normalizasyon, "
            "tepe algılama, benzerlik) kaydedin; aynı ada tekrar kaydetmek üzerine yazar. Analiz türü başına en fazla 10 preset."
        ),
        "en": (
            "Save the workflow template and full FTIR processing draft (smoothing, baseline, normalization, "
            "peak detection, similarity matching). Saving again with the same name overwrites that preset. "
            "Up to 10 presets per analysis type."
        ),
    },
    "dash.analysis.ftir.presets.caption": {
        "tr": "{analysis_type} presetleri: {count}/{max_count}",
        "en": "{analysis_type} presets: {count}/{max_count}",
    },
    "dash.analysis.ftir.presets.select_label": {"tr": "Kayıtlı presetler", "en": "Saved presets"},
    "dash.analysis.ftir.presets.load_btn": {"tr": "Yükle", "en": "Load"},
    "dash.analysis.ftir.presets.delete_btn": {"tr": "Sil", "en": "Delete"},
    "dash.analysis.ftir.presets.save_name_label": {"tr": "Preset adı (Save As)", "en": "Preset name (Save As)"},
    "dash.analysis.ftir.presets.save_name_placeholder": {"tr": "Yeni veya mevcut ad", "en": "New or existing name"},
    "dash.analysis.ftir.presets.save_btn": {"tr": "Seçileni kaydet", "en": "Save (selected)"},
    "dash.analysis.ftir.presets.saveas_btn": {"tr": "Farklı kaydet", "en": "Save As"},
    "dash.analysis.ftir.presets.save_hint": {
        "tr": "Seçili presetin üzerine yazmak için Save; ad alanıyla yeni veya başka ada kaydetmek için Save As.",
        "en": "Save overwrites the selected preset. Save As uses the name field to create or overwrite by that name.",
    },
    "dash.analysis.ftir.presets.loaded": {
        "tr": "'{preset}' presetinin ayarları yüklendi.",
        "en": "Loaded preset '{preset}'.",
    },
    "dash.analysis.ftir.presets.loaded_line": {
        "tr": "Yüklü preset: {preset}",
        "en": "Loaded preset: {preset}",
    },
    "dash.analysis.ftir.presets.saved": {
        "tr": "'{preset}' presetine kaydedildi ({template}).",
        "en": "Saved preset '{preset}' ({template}).",
    },
    "dash.analysis.ftir.presets.deleted": {
        "tr": "'{preset}' preseti silindi.",
        "en": "Deleted preset '{preset}'.",
    },
    "dash.analysis.ftir.presets.save_failed": {
        "tr": "Preset kaydedilemedi: {error}",
        "en": "Could not save preset: {error}",
    },
    "dash.analysis.ftir.presets.delete_failed": {
        "tr": "Preset silinemedi: {error}",
        "en": "Could not delete preset: {error}",
    },
    "dash.analysis.ftir.presets.load_failed": {
        "tr": "Preset yüklenemedi: {error}",
        "en": "Could not load preset: {error}",
    },
    "dash.analysis.ftir.presets.list_failed": {
        "tr": "Preset listesi alınamadı: {error}",
        "en": "Could not load presets: {error}",
    },
    "dash.analysis.ftir.presets.save_name_required": {
        "tr": "Save As için bir preset adı girin.",
        "en": "Enter a preset name for Save As.",
    },
    "dash.analysis.ftir.presets.select_required": {
        "tr": "Önce listeden bir preset seçin.",
        "en": "Select a preset from the list first.",
    },
    "dash.analysis.ftir.presets.dirty_no_baseline": {
        "tr": "Kayıtlı preset anlık görüntüsü yok (karşılaştırmak için preset yükleyin veya kaydedin).",
        "en": "No saved preset snapshot yet (load or save a preset to compare).",
    },
    "dash.analysis.ftir.presets.clean": {"tr": "Yüklü preset ile uyumlu", "en": "Matches loaded preset"},
    "dash.analysis.ftir.presets.dirty": {
        "tr": "Yüklü presetten farklı (kaydedilmemiş değişiklikler)",
        "en": "Modified vs loaded preset",
    },
    "dash.analysis.ftir.processing.history_title": {"tr": "İşleme geçmişi", "en": "Processing history"},
    "dash.analysis.ftir.processing.history_hint": {
        "tr": (
            "Yalnızca işleme taslağını etkiler: yumuşatma, taban çizgisi, normalizasyon, tepe algılama ve "
            "benzerlik eşleştirme ayarları; preset adı ayrı tutulur."
        ),
        "en": (
            "Affects the processing draft only: smoothing, baseline, normalization, peak detection, and "
            "similarity-matching settings; the preset name is kept separately."
        ),
    },
    "dash.analysis.ftir.processing.undo_btn": {"tr": "Geri al", "en": "Undo"},
    "dash.analysis.ftir.processing.redo_btn": {"tr": "İleri al", "en": "Redo"},
    "dash.analysis.ftir.processing.reset_btn": {"tr": "Varsayılanlara dön", "en": "Reset to defaults"},
    "dash.analysis.ftir.processing.history_status_undo": {
        "tr": "Önceki işleme taslağı geri yüklendi.",
        "en": "Restored previous processing draft.",
    },
    "dash.analysis.ftir.processing.history_status_redo": {
        "tr": "Sonraki işleme taslağı geri yüklendi.",
        "en": "Restored next processing draft.",
    },
    "dash.analysis.ftir.processing.history_status_reset": {
        "tr": "İşleme varsayılanlarına dönüldü; preset kirli durumu şablona göre güncellenir.",
        "en": "Processing reset to defaults; preset dirty state updates against your template.",
    },
    "dash.analysis.ftir.processing.smoothing_card_title": {"tr": "Yumuşatma", "en": "Smoothing"},
    "dash.analysis.ftir.processing.smoothing_card_hint": {
        "tr": "İçe aktarılan FTIR spektrumu üzerinde uygulanan yumuşatma; presetlere dahildir.",
        "en": "Smoothing applied to the imported FTIR spectrum before baseline correction; included in presets.",
    },
    "dash.analysis.ftir.processing.smooth.method": {"tr": "Yöntem", "en": "Method"},
    "dash.analysis.ftir.processing.smooth.window": {"tr": "Pencere uzunluğu", "en": "Window length"},
    "dash.analysis.ftir.processing.smooth.polyorder": {"tr": "Polinom derecesi", "en": "Polynomial order"},
    "dash.analysis.ftir.processing.smooth.sigma": {"tr": "Sigma", "en": "Sigma"},
    "dash.analysis.ftir.processing.smooth.savgol": {"tr": "Savitzky–Golay", "en": "Savitzky–Golay"},
    "dash.analysis.ftir.processing.smooth.moving_average": {"tr": "Hareketli ortalama", "en": "Moving average"},
    "dash.analysis.ftir.processing.smooth.gaussian": {"tr": "Gauss", "en": "Gaussian"},
    "dash.analysis.ftir.baseline.title": {"tr": "Taban çizgisi", "en": "Baseline"},
    "dash.analysis.ftir.baseline.help.method": {
        "tr": "ASLS çoğu spektrum için uygundur; doğrusal düz ofsetler için; lastik bant düzensiz ofsetler için.",
        "en": "ASLS fits most spectra; linear for gentle offsets; rubberband for uneven offsets.",
    },
    "dash.analysis.ftir.baseline.method": {"tr": "Taban çizgisi yöntemi", "en": "Baseline method"},
    "dash.analysis.ftir.baseline.lam": {"tr": "Lambda (asls)", "en": "Lambda (asls)"},
    "dash.analysis.ftir.baseline.p": {"tr": "Asimetri p (asls)", "en": "Asymmetry p (asls)"},
    "dash.analysis.ftir.baseline.region_section": {
        "tr": "Spektral bölge (dalga sayısı) penceresi",
        "en": "Spectral region (wavenumber) window",
    },
    "dash.analysis.ftir.baseline.help.enable_region": {
        "tr": "İsteğe bağlı: taban çizgisini yalnızca seçilen cm⁻¹ aralığında uyarlamak için etkinleştirin.",
        "en": "Optional: constrain baseline fitting to the selected wavenumber interval (cm^-1).",
    },
    "dash.analysis.ftir.baseline.region_min": {"tr": "Min (cm⁻¹)", "en": "Min (cm^-1)"},
    "dash.analysis.ftir.baseline.region_max": {"tr": "Maks (cm⁻¹)", "en": "Max (cm^-1)"},
    "dash.analysis.ftir.quality.card_title": {"tr": "Doğrulama ve kalite", "en": "Validation and quality"},
    "dash.analysis.ftir.quality.empty": {
        "tr": "Çalıştırma sonrası doğrulama özeti burada görünür.",
        "en": "Validation summary will appear here after a run.",
    },
    "dash.analysis.ftir.quality.status_label": {"tr": "Durum", "en": "Status"},
    "dash.analysis.ftir.quality.warnings_label": {"tr": "Uyarılar", "en": "Warnings"},
    "dash.analysis.ftir.quality.issues_label": {"tr": "Sorunlar", "en": "Issues"},
    "dash.analysis.ftir.quality.badge_warnings": {"tr": "{n} uyarı", "en": "{n} warnings"},
    "dash.analysis.ftir.quality.badge_issues": {"tr": "{n} sorun", "en": "{n} issues"},
    "dash.analysis.ftir.raw_metadata.card_title": {"tr": "Ham meta veri", "en": "Raw metadata"},
    "dash.analysis.ftir.raw_metadata.empty": {
        "tr": "Bu veri seti için ek meta veri yok.",
        "en": "No extra metadata for this dataset.",
    },
    "dash.analysis.ftir.raw_metadata.technical_details": {"tr": "Teknik ayrıntılar", "en": "Technical details"},
    "dash.analysis.ftir.library.reference_title": {"tr": "Referans kütüphanesi", "en": "Reference library"},
    "dash.analysis.ftir.library.not_configured_for_run": {
        "tr": "Bu çalıştırma için referans kütüphanesi yapılandırılmadı.",
        "en": "Reference library not configured for this run.",
    },
    "dash.analysis.ftir.metric.score_not_applicable": {"tr": "—", "en": "—"},
    "dash.analysis.ftir.empty_results_hint": {
        "tr": (
            "Metrikler, doğrulama, kütüphane eşleşmesi, tepeler ve işleme ayrıntıları bir FTIR çalıştırmasından sonra burada görünür."
        ),
        "en": (
            "Metrics, validation, library matching, peaks, and processing details will appear here after you run FTIR analysis."
        ),
    },
    "dash.analysis.ftir.normalization.title": {"tr": "Normalizasyon", "en": "Normalization"},
    "dash.analysis.ftir.normalization.hint": {"tr": "Spektrumu vektör, maksimum veya SNV ile normalize edin.", "en": "Normalize the spectrum using vector, max, or SNV."},
    "dash.analysis.ftir.normalization.method": {"tr": "Normalizasyon yöntemi", "en": "Normalization method"},
    "dash.analysis.ftir.norm.vector": {"tr": "Vektör", "en": "Vector"},
    "dash.analysis.ftir.norm.max": {"tr": "Maksimum", "en": "Max"},
    "dash.analysis.ftir.norm.snv": {"tr": "SNV", "en": "SNV"},
    "dash.analysis.ftir.peaks.title": {"tr": "Spektral Tepeler", "en": "Spectral Peaks"},
    "dash.analysis.ftir.peaks.hint": {"tr": "Belirginlik, mesafe ve maksimum tepe sayısı ile tepe algılama ayarları.", "en": "Peak detection settings using prominence, distance, and max peak count."},
    "dash.analysis.ftir.peaks.prominence": {"tr": "Belirginlik", "en": "Prominence"},
    "dash.analysis.ftir.peaks.distance": {"tr": "Mesafe", "en": "Distance"},
    "dash.analysis.ftir.peaks.max_peaks": {"tr": "Maksimum tepe", "en": "Max peaks"},
    "dash.analysis.ftir.peaks.truncation_note": {"tr": "{shown}/{total} tepe gösteriliyor. Tam liste tabloda.", "en": "Showing {shown}/{total} peaks. See full table below."},
    "dash.analysis.ftir.similarity.title": {"tr": "Benzerlik Eşleştirme", "en": "Similarity Matching"},
    "dash.analysis.ftir.similarity.hint": {"tr": "Kütüphane araması için en iyi aday sayısı, metrik ve minimum skor.", "en": "Metric, top candidate count, and minimum score for library search."},
    "dash.analysis.ftir.similarity.metric": {"tr": "Benzerlik metriği", "en": "Similarity metric"},
    "dash.analysis.ftir.similarity.metric.cosine": {"tr": "Kosinüs", "en": "Cosine"},
    "dash.analysis.ftir.similarity.metric.pearson": {"tr": "Pearson", "en": "Pearson"},
    "dash.analysis.ftir.similarity.top_n": {"tr": "En iyi N", "en": "Top N"},
    "dash.analysis.ftir.similarity.minimum_score": {"tr": "Minimum skor", "en": "Minimum score"},
    "dash.analysis.ftir.depth.title": {"tr": "Spektral Derinlik", "en": "Spectral Depth"},
    "dash.analysis.ftir.depth.hint": {"tr": "Eksen dönüşümü, %T→A dönüşümü ve bölge (bant alanı) entegrasyonu.", "en": "Axis conversion, %T→A conversion, and region (band-area) integration."},
    "dash.analysis.ftir.depth.axis_target": {"tr": "Eksen hedefi", "en": "Axis target"},
    "dash.analysis.ftir.depth.axis_target.as_is": {"tr": "Olduğu gibi", "en": "As imported"},
    "dash.analysis.ftir.depth.axis_target.wavenumber": {"tr": "Dalga sayısı (cm⁻¹)", "en": "Wavenumber (cm⁻¹)"},
    "dash.analysis.ftir.depth.axis_target.wavelength_um": {"tr": "Dalga boyu (µm)", "en": "Wavelength (µm)"},
    "dash.analysis.ftir.depth.axis_target.wavelength_nm": {"tr": "Dalga boyu (nm)", "en": "Wavelength (nm)"},
    "dash.analysis.ftir.depth.axis_source": {"tr": "Kaynak eksen birimi", "en": "Source axis unit"},
    "dash.analysis.ftir.depth.axis_source.auto": {"tr": "Veri setinden (bildirilen)", "en": "From dataset (declared)"},
    "dash.analysis.ftir.depth.axis_source.cm1": {"tr": "cm⁻¹", "en": "cm⁻¹"},
    "dash.analysis.ftir.depth.axis_source.um": {"tr": "µm", "en": "µm"},
    "dash.analysis.ftir.depth.axis_source.nm": {"tr": "nm", "en": "nm"},
    "dash.analysis.ftir.depth.absorbance_toggle": {"tr": "Geçirgenliği absorbansa çevir (A = −log₁₀ T)", "en": "Convert transmittance to absorbance (A = −log₁₀ T)"},
    "dash.analysis.ftir.depth.regions_label": {"tr": "Entegrasyon bölgeleri", "en": "Integration regions"},
    "dash.analysis.ftir.depth.regions_hint": {"tr": "Satır başına bir bölge: 'alt üst etiket' (eksen birimleri).", "en": "One region per line: 'low high label' (axis units)."},
    "dash.analysis.ftir.depth.summary_axis": {"tr": "Eksen", "en": "Effective axis"},
    "dash.analysis.ftir.depth.summary_signal_basis": {"tr": "Sinyal temeli", "en": "Signal basis"},
    "dash.analysis.ftir.depth.summary_absorbance": {"tr": "Absorbans (%T'den dönüştürüldü)", "en": "Absorbance (converted from %T)"},
    "dash.analysis.ftir.depth.summary_regions": {"tr": "Bölge alanları", "en": "Region areas"},
    "dash.analysis.ftir.top_match.title": {"tr": "En İyi Eşleşme", "en": "Top Match"},
    "dash.analysis.ftir.figure.section_title": {"tr": "FTIR Spektrumu", "en": "FTIR Spectrum"},
    "dash.analysis.ftir.figure.run_summary": {"tr": "Tepeler: {peaks} | En iyi: {match} | Durum: {status} | Benzerlik bandı: {confidence}", "en": "Peaks: {peaks} | Top: {match} | Status: {status} | Similarity band: {confidence}"},
    "dash.analysis.ftir.legend_normalized_spectrum": {"tr": "Normalize spektrum", "en": "Normalized Spectrum"},
    "dash.analysis.ftir.raw_quality.card_title": {"tr": "Ham Veri Kalitesi", "en": "Raw Data Quality"},
    "dash.analysis.ftir.raw_quality.card_hint": {"tr": "Çalıştırmadan önce veri setinin sağlamlığını değerlendirin.", "en": "Assess dataset sanity before running analysis."},
    "dash.analysis.ftir.raw_quality.pick_dataset": {"tr": "Kalite bilgisi için bir veri seti seçin.", "en": "Select a dataset to see quality information."},
    "dash.analysis.ftir.raw_quality.load_failed": {"tr": "Kalite yüklenemedi: {error}", "en": "Failed to load quality: {error}"},
    "dash.analysis.ftir.raw_quality.stat_points": {"tr": "Nokta sayısı: {n:,}", "en": "Points: {n:,}"},
    "dash.analysis.ftir.raw_quality.stat_axis_range": {"tr": "Dalga sayısı aralığı: {a0:.1f} – {a1:.1f} cm⁻¹", "en": "Wavenumber range: {a0:.1f} – {a1:.1f} cm^-1"},
    "dash.analysis.ftir.raw_quality.stat_signal_range": {"tr": "Sinyal aralığı: {s0:.4f} – {s1:.4f} {u}", "en": "Signal range: {s0:.4f} – {s1:.4f} {u}"},
    "dash.analysis.ftir.raw_quality.stat_missing": {"tr": "Eksik/geçersiz nokta: {n}", "en": "Missing/invalid points: {n}"},
    "dash.analysis.ftir.raw_quality.stat_baseline_drift": {"tr": "Taban çizgisi kayması: {drift}", "en": "Baseline drift: {drift}"},
    "dash.analysis.ftir.raw_quality.stat_spacing_cv": {"tr": "Aralık düzensizliği (CV): {cv}", "en": "Spacing irregularity (CV): {cv}"},
    "dash.analysis.ftir.raw_quality.empty_missing_series": {"tr": "Veri eksik.", "en": "Data missing."},
    "dash.analysis.ftir.raw_quality.empty_too_few_points": {"tr": "Çok az nokta.", "en": "Too few points."},
    "dash.analysis.ftir.raw_quality.hint.axis_non_monotonic": {"tr": "Dalga sayısı ekseni tek yönlü değil; spektral sıralamayı gözden geçirin.", "en": "Wavenumber axis is not monotonic; review spectral ordering."},
    "dash.analysis.ftir.raw_quality.hint.axis_mostly_decreasing": {"tr": "Dalga sayısı azalan; bu FTIR için yaygındır.", "en": "Wavenumber is decreasing; this is common for FTIR."},
    "dash.analysis.ftir.raw_quality.hint.axis_mostly_increasing": {"tr": "Dalga sayısı artan; azalan eksen bekleniyordu.", "en": "Wavenumber is increasing; decreasing axis expected."},
    "dash.analysis.ftir.raw_quality.hint.strong_baseline_drift": {"tr": "Güçlü taban çizgisi kayması; taban düzeltmesi önerilir.", "en": "Strong baseline drift; baseline correction recommended."},
    "dash.analysis.ftir.raw_quality.hint.moderate_baseline_drift": {"tr": "Orta düzey taban çizgisi kayması.", "en": "Moderate baseline drift."},
    "dash.analysis.ftir.raw_quality.hint.irregular_spacing": {"tr": "Aralık düzensizliği yüksek; örnekleme tutarsızlığı olabilir.", "en": "High spacing irregularity; sampling inconsistency possible."},
    "dash.analysis.ftir.raw_quality.hint.somewhat_irregular_spacing": {"tr": "Aralık düzensizliği hafif.", "en": "Slight spacing irregularity."},
    "dash.analysis.ftir.workflow_guide.title": {"tr": "İş Akışı Rehberi", "en": "Workflow Guide"},
    "dash.analysis.ftir.workflow_guide.intro": {"tr": "FTIR analizi için standart adımlar:", "en": "Standard steps for FTIR analysis:"},
    "dash.analysis.ftir.workflow_guide.step1": {"tr": "Bir FTIR veri seti seçin.", "en": "Select an FTIR dataset."},
    "dash.analysis.ftir.workflow_guide.step2": {"tr": "İş akışı şablonu ve ön işleme parametrelerini ayarlayın.", "en": "Choose a workflow template and tuning parameters."},
    "dash.analysis.ftir.workflow_guide.step3": {"tr": "Analizi çalıştırın ve spektral tepeleri inceleyin.", "en": "Run analysis and inspect spectral peaks."},
    "dash.analysis.ftir.workflow_guide.step4": {"tr": "Kütüphane eşleştirmesini ve literatür karşılaştırmasını inceleyin.", "en": "Review library matches and literature comparison."},
    "dash.analysis.dsc.workflow_guide.title": {"tr": "İş Akışı Rehberi", "en": "Workflow Guide"},
    "dash.analysis.dsc.workflow_guide.intro": {"tr": "DSC analizi için standart adımlar:", "en": "Standard steps for DSC analysis:"},
    "dash.analysis.dsc.workflow_guide.step1": {"tr": "Bir DSC veri seti seçin ve ham veri özetini doğrulayın.", "en": "Select a DSC dataset and verify the raw data summary."},
    "dash.analysis.dsc.workflow_guide.step2": {"tr": "İş akışı şablonunu ve normalizasyon ayarını seçin.", "en": "Choose the workflow template and normalization setting."},
    "dash.analysis.dsc.workflow_guide.step3": {"tr": "İşleme sekmesinde yumuşatma, baseline, pik ve Tg ayarlarını gözden geçirin.", "en": "Review smoothing, baseline, peak, and Tg settings in Processing."},
    "dash.analysis.dsc.workflow_guide.step4": {"tr": "Analizi çalıştırın; metrikleri, grafiği, kalite kartını ve literatür karşılaştırmasını inceleyin.", "en": "Run analysis; review metrics, figure, quality card, and literature comparison."},
    "dash.analysis.dsc.raw_quality.card_title": {"tr": "Ham Veri Kalitesi", "en": "Raw Data Quality"},
    "dash.analysis.dsc.raw_quality.card_hint": {"tr": "Çalıştırmadan önce veri setinin sağlamlığını değerlendirin.", "en": "Assess dataset sanity before running analysis."},
    "dash.analysis.dsc.raw_quality.pick_dataset": {"tr": "Kalite bilgisi için bir veri seti seçin.", "en": "Select a dataset to see quality information."},
    "dash.analysis.dsc.raw_quality.load_failed": {"tr": "Kalite yüklenemedi: {error}", "en": "Failed to load quality: {error}"},
    "dash.analysis.dsc.raw_quality.empty_missing_series": {"tr": "Veri yok veya sıcaklık/sinyal kolonları çıkarılamadı.", "en": "No data or temperature/signal columns could not be extracted."},
    "dash.analysis.dsc.raw_quality.empty_too_few_points": {"tr": "Kalite bilgisi için yeterli veri noktası yok.", "en": "Not enough data points for quality information."},
    "dash.analysis.dsc.raw_quality.stat_points": {"tr": "Nokta sayısı: {n:,}", "en": "Points: {n:,}"},
    "dash.analysis.dsc.raw_quality.stat_axis_range": {"tr": "Sıcaklık aralığı: {a0:.1f} – {a1:.1f} {u}", "en": "Temperature range: {a0:.1f} – {a1:.1f} {u}"},
    "dash.analysis.dsc.raw_quality.stat_signal_range": {"tr": "Sinyal aralığı: {s0:.4f} – {s1:.4f} {u}", "en": "Signal range: {s0:.4f} – {s1:.4f} {u}"},
    "dash.analysis.dsc.raw_quality.stat_missing": {"tr": "Eksik/geçersiz nokta: {n}", "en": "Missing/invalid points: {n}"},
    "dash.analysis.dsc.raw_quality.stat_spacing_cv": {"tr": "Aralık düzensizliği (CV): {cv}", "en": "Spacing irregularity (CV): {cv}"},
    "dash.analysis.dsc.raw_quality.stat_edge_drift": {"tr": "Kenar kayması: {drift}", "en": "Edge drift: {drift}"},
    "dash.analysis.dsc.raw_quality.hint.axis_non_monotonic": {"tr": "Sıcaklık ekseni tek yönlü değil; sıralamayı gözden geçirin.", "en": "Temperature axis is not monotonic; review ordering."},
    "dash.analysis.dsc.raw_quality.hint.axis_mostly_decreasing": {"tr": "Sıcaklık ekseni azalan sırada.", "en": "Temperature axis is decreasing."},
    "dash.analysis.dsc.raw_quality.hint.irregular_spacing": {"tr": "Aralık düzensizliği yüksek; örnekleme tutarsızlığı olabilir.", "en": "High spacing irregularity; sampling inconsistency possible."},
    "dash.analysis.dsc.raw_quality.hint.somewhat_irregular_spacing": {"tr": "Aralık düzensizliği hafif.", "en": "Slight spacing irregularity."},
    "dash.analysis.dsc.raw_quality.hint.strong_edge_drift": {"tr": "Güçlü kenar kayması var; baseline ayarlarını kontrol edin.", "en": "Strong edge drift; check baseline settings."},
    "dash.analysis.dsc.raw_quality.hint.moderate_edge_drift": {"tr": "Orta düzey kenar kayması var.", "en": "Moderate edge drift."},
    "dash.analysis.dta.workflow_guide.title": {"tr": "İş Akışı Rehberi", "en": "Workflow Guide"},
    "dash.analysis.dta.workflow_guide.intro": {"tr": "DTA analizi için standart adımlar:", "en": "Standard steps for DTA analysis:"},
    "dash.analysis.dta.workflow_guide.step1": {"tr": "Bir DTA veri seti seçin.", "en": "Select a DTA dataset."},
    "dash.analysis.dta.workflow_guide.step2": {"tr": "İş akışı şablonunu seçin ve önerilen açıklamayı kontrol edin.", "en": "Choose a workflow template and check the recommended description."},
    "dash.analysis.dta.workflow_guide.step3": {"tr": "İşleme sekmesinde yumuşatma, baseline ve pik algılama ayarlarını düzenleyin.", "en": "Tune smoothing, baseline, and peak detection in Processing."},
    "dash.analysis.dta.workflow_guide.step4": {"tr": "Analizi çalıştırın; olay kartları, tablo, grafik ve kalite çıktısını inceleyin.", "en": "Run analysis; review event cards, table, figure, and quality output."},
    "dash.analysis.dta.raw_quality.card_title": {"tr": "Ham Veri Kalitesi", "en": "Raw Data Quality"},
    "dash.analysis.dta.raw_quality.card_hint": {"tr": "Çalıştırmadan önce veri setinin sağlamlığını değerlendirin.", "en": "Assess dataset sanity before running analysis."},
    "dash.analysis.dta.raw_quality.pick_dataset": {"tr": "Kalite bilgisi için bir veri seti seçin.", "en": "Select a dataset to see quality information."},
    "dash.analysis.dta.raw_quality.load_failed": {"tr": "Kalite yüklenemedi: {error}", "en": "Failed to load quality: {error}"},
    "dash.analysis.dta.raw_quality.empty_missing_series": {"tr": "Veri yok veya sıcaklık/sinyal kolonları çıkarılamadı.", "en": "No data or temperature/signal columns could not be extracted."},
    "dash.analysis.dta.raw_quality.empty_too_few_points": {"tr": "Kalite bilgisi için yeterli veri noktası yok.", "en": "Not enough data points for quality information."},
    "dash.analysis.dta.raw_quality.stat_points": {"tr": "Nokta sayısı: {n:,}", "en": "Points: {n:,}"},
    "dash.analysis.dta.raw_quality.stat_axis_range": {"tr": "Sıcaklık aralığı: {a0:.1f} – {a1:.1f} {u}", "en": "Temperature range: {a0:.1f} – {a1:.1f} {u}"},
    "dash.analysis.dta.raw_quality.stat_signal_range": {"tr": "Sinyal aralığı: {s0:.4f} – {s1:.4f} {u}", "en": "Signal range: {s0:.4f} – {s1:.4f} {u}"},
    "dash.analysis.dta.raw_quality.stat_missing": {"tr": "Eksik/geçersiz nokta: {n}", "en": "Missing/invalid points: {n}"},
    "dash.analysis.dta.raw_quality.stat_spacing_cv": {"tr": "Aralık düzensizliği (CV): {cv}", "en": "Spacing irregularity (CV): {cv}"},
    "dash.analysis.dta.raw_quality.stat_edge_drift": {"tr": "Kenar kayması: {drift}", "en": "Edge drift: {drift}"},
    "dash.analysis.dta.raw_quality.hint.axis_non_monotonic": {"tr": "Sıcaklık ekseni tek yönlü değil; sıralamayı gözden geçirin.", "en": "Temperature axis is not monotonic; review ordering."},
    "dash.analysis.dta.raw_quality.hint.axis_mostly_decreasing": {"tr": "Sıcaklık ekseni azalan sırada.", "en": "Temperature axis is decreasing."},
    "dash.analysis.dta.raw_quality.hint.irregular_spacing": {"tr": "Aralık düzensizliği yüksek; örnekleme tutarsızlığı olabilir.", "en": "High spacing irregularity; sampling inconsistency possible."},
    "dash.analysis.dta.raw_quality.hint.somewhat_irregular_spacing": {"tr": "Aralık düzensizliği hafif.", "en": "Slight spacing irregularity."},
    "dash.analysis.dta.raw_quality.hint.strong_edge_drift": {"tr": "Güçlü kenar kayması var; baseline ayarlarını kontrol edin.", "en": "Strong edge drift; check baseline settings."},
    "dash.analysis.dta.raw_quality.hint.moderate_edge_drift": {"tr": "Orta düzey kenar kayması var.", "en": "Moderate edge drift."},
    "dash.analysis.label.position": {"tr": "Pozisyon (cm⁻¹)", "en": "Position (cm^-1)"},
    "dash.analysis.label.position_in_unit": {"tr": "Pozisyon ({unit})", "en": "Position ({unit})"},
    "dash.analysis.label.intensity": {"tr": "Yoğunluk", "en": "Intensity"},
    "dash.analysis.raman.title": {"tr": "Raman analizi", "en": "RAMAN Analysis"},
    "dash.analysis.raman.caption": {
        "tr": "Raman spektrumunuzdaki pikleri bulun ve kütüphanedeki malzemelerle karşılaştırın.",
        "en": "Find the peaks in your Raman spectrum and compare them with materials in the library.",
    },
    "dash.analysis.raman.run_btn": {"tr": "Raman analizini çalıştır", "en": "Run RAMAN Analysis"},
    "dash.analysis.raman.empty_import": {"tr": "Önce bir Raman dosyası içe aktarın.", "en": "Import a RAMAN file first."},
    "dash.analysis.raman.workflow_fallback": {"tr": "Raman analiz iş akışı.", "en": "RAMAN analysis workflow."},
    "dash.analysis.raman.template.raman.general.label": {"tr": "Genel Raman", "en": "General Raman"},
    "dash.analysis.raman.template.raman.polymorph_screening.label": {"tr": "Polimorf taraması", "en": "Polymorph Screening"},
    "dash.analysis.raman.template.raman.general.desc": {
        "tr": "Genel Raman: hareketli ortalama yumuşatma, doğrusal taban çizgisi, SNV normalizasyonu, kosinüs benzerliği eşlemesi.",
        "en": "General Raman: Moving-average smoothing, linear baseline, SNV normalization, cosine similarity matching.",
    },
    "dash.analysis.raman.template.raman.polymorph_screening.desc": {
        "tr": "Polimorf taraması: daha kısa yumuşatma, daha sık tepe çıkarma, Pearson odaklı eşleştirme.",
        "en": "Polymorph Screening: Shorter smoothing window, denser peak extraction, Pearson-focused matching.",
    },
    "dash.analysis.xrd.title": {"tr": "XRD analizi", "en": "XRD Analysis"},
    "dash.analysis.xrd.caption": {
        "tr": "XRD deseninizdeki pikleri bulun ve numunenizde hangi kristal fazların olabileceğini görün.",
        "en": "Find the peaks in your XRD pattern and see which crystalline phases your sample may contain.",
    },
    "dash.analysis.xrd.run_btn": {"tr": "XRD analizini çalıştır", "en": "Run XRD Analysis"},
    "dash.analysis.xrd.empty_import": {"tr": "Önce bir XRD dosyası içe aktarın.", "en": "Import an XRD file first."},
    "dash.analysis.xrd.workflow_fallback": {"tr": "XRD analiz iş akışı.", "en": "XRD analysis workflow."},
    "dash.analysis.xrd.template.xrd.general.label": {"tr": "Genel XRD", "en": "General XRD"},
    "dash.analysis.xrd.template.xrd.phase_screening.label": {"tr": "Faz taraması", "en": "Phase Screening"},
    "dash.analysis.xrd.template.xrd.general.desc": {
        "tr": "Genel XRD: eksen normalizasyonu, yumuşatma, taban çizgisi düzeltmesi ve ağırlıklı tepe örtüşmesi taraması.",
        "en": "General XRD: axis normalization, smoothing, baseline correction, and weighted peak-overlap screening.",
    },
    "dash.analysis.xrd.template.xrd.phase_screening.desc": {
        "tr": "Faz taraması: daha sıkı tepe filtreleri ve nitel üst-N aday incelemesi.",
        "en": "Phase Screening: tighter peak filters and qualitative top-N candidate review.",
    },
    "dash.analysis.xrd.candidate_unknown": {"tr": "Bilinmeyen aday", "en": "Unknown Candidate"},
    "dash.analysis.xrd.match_detail_line": {
        "tr": "Ağırlıklı örtüşme: {overlap}; kapsam: {coverage}; ortalama delta 2θ: {delta}",
        "en": "Weighted overlap: {overlap}; coverage: {coverage}; mean delta 2theta: {delta}",
    },
    "dash.analysis.xrd.match_shift_line": {
        "tr": "Eşleşme için ortak 2θ kayması uygulandı: {shift}° ({count} peak) — sıfır hatası veya numune yüksekliği kayması olabilir.",
        "en": "Matched after a common 2θ offset of {shift}° ({count} peaks) — likely zero error or sample displacement.",
    },
    "dash.analysis.id_label": {"tr": "Kimlik: {id}", "en": "ID: {id}"},
    "dash.analysis.unknown_candidate": {"tr": "Bilinmiyor", "en": "Unknown"},
    "about.title": {
        "tr": "Hakkında",
        "en": "About",
    },
    "about.caption": {
        "tr": "AxisBench’in neyi çözdüğünü, bugün hangi kapsamın kararlı olduğunu ve ürün yönünü tek sayfada özetle.",
        "en": "Summarize what AxisBench solves, which scope is stable today, and the current product direction in one page.",
    },
    "about.hero_badge": {
        "tr": "Ürün Bağlamı",
        "en": "Product Context",
    },
    "dash.about.header.title": {"tr": "AxisBench Hakkında", "en": "About AxisBench"},
    "dash.about.header.subtitle": {"tr": "Her pik, kaynağına kadar izlenebilir.", "en": "Every peak, traced to its source."},
    "dash.about.header.badge": {"tr": "HAKKINDA", "en": "ABOUT"},
    "dash.about.intro": {"tr": "AxisBench; termal, spektral ve difraksiyon verisini tek projede toplayan bir malzeme karakterizasyon çalışma alanıdır. Dosyanı yüklersin, analiz edersin, karşılaştırırsın ve dayandığı kaynakları gösteren bir rapor alırsın.", "en": "AxisBench is a materials characterization workbench that keeps thermal, spectral and diffraction data in one project. Import your files, analyze and compare them, and export a report that shows what every result relies on."},
    "dash.about.pillar.project.title": {"tr": "Tek proje, altı teknik", "en": "One project, six techniques"},
    "dash.about.pillar.project.copy": {"tr": "DSC, TGA, DTA, FTIR, Raman ve XRD yan yana. Cihaz yazılımı, Excel ve çizim araçları arasında gidip gelmek yok.", "en": "DSC, TGA, DTA, FTIR, Raman and XRD side by side. No more hopping between vendor software, spreadsheets and plotting tools."},
    "dash.about.pillar.trail.title": {"tr": "Her sayının bir izi var", "en": "Every number has a trail"},
    "dash.about.pillar.trail.copy": {"tr": "Kaynak dosya, işleme adımları ve parametreler her sonuçla birlikte saklanır. Bir değerin nasıl üretildiğini her zaman görebilirsin.", "en": "The source file, processing choices and parameters are saved with every result, so you can always see how a value was produced."},
    "dash.about.pillar.open.title": {"tr": "Açık kaynak ve açık veri", "en": "Open source and open data"},
    "dash.about.pillar.open.copy": {"tr": "AxisBench, MIT lisansı altında açık kaynaklıdır. Referans spektrumlar, kristal yapılar ve literatür açık bilimsel projelerden gelir.", "en": "AxisBench is open source under the MIT License. Reference spectra, crystal structures and literature come from open scientific projects."},
    "dash.about.tech.eyebrow": {"tr": "Bugün neler yapabilirsin", "en": "What you can do today"},
    "dash.about.tech.title": {"tr": "Her tekniğe kendi iş akışı", "en": "A dedicated workflow for each technique"},
    "dash.about.tech.family.thermal": {"tr": "Termal", "en": "Thermal"},
    "dash.about.tech.family.spectral": {"tr": "Spektral", "en": "Spectral"},
    "dash.about.tech.family.diffraction": {"tr": "Difraksiyon", "en": "Diffraction"},
    "dash.about.tech.dsc": {"tr": "Tg, onset/endset, pik sıcaklığı ve entalpi", "en": "Tg, onset/endset, peak temperature and enthalpy"},
    "dash.about.tech.tga": {"tr": "Kütle kaybı basamakları, kalıntı kütle ve DTG", "en": "Mass-loss steps, residual mass and DTG"},
    "dash.about.tech.dta": {"tr": "Termal olaylar ve pik sıcaklıkları", "en": "Thermal events and peak temperatures"},
    "dash.about.tech.ftir": {"tr": "Baseline, bant tespiti ve kütüphane eşleştirme", "en": "Baselines, band picking and library matching"},
    "dash.about.tech.raman": {"tr": "Raman kaymasına duyarlı işleme ve kütüphane eşleştirme", "en": "Shift-aware processing and library matching"},
    "dash.about.tech.xrd": {"tr": "Pik bulma, faz adayları ve Scherrer kristalit boyutu", "en": "Peak finding, phase candidates and Scherrer crystallite size"},
    "dash.about.tech.also_label": {"tr": "Ayrıca:", "en": "Also:"},
    "dash.about.tech.also": {"tr": "Kissinger, Ozawa-Flynn-Wall, KAS, Friedman ve Vyazovkin kinetiği · pik dekonvolüsyonu · çoklu koşu karşılaştırması.", "en": "Kissinger, Ozawa-Flynn-Wall, KAS, Friedman and Vyazovkin kinetics · peak deconvolution · multi-run comparison."},
    "dash.about.flow.eyebrow": {"tr": "Nasıl çalışır", "en": "How it works"},
    "dash.about.flow.title": {"tr": "Dosyadan rapora beş adım", "en": "From file to report in five steps"},
    "dash.about.step.import.title": {"tr": "İçe aktar", "en": "Import"},
    "dash.about.step.import.copy": {"tr": "CSV, TXT, Excel, JCAMP-DX veya XY. Sütunlar ve uyarılar hesaplamadan önce gösterilir.", "en": "CSV, TXT, Excel, JCAMP-DX or XY. Columns and warnings are shown before anything is computed."},
    "dash.about.step.process.title": {"tr": "İşle", "en": "Process"},
    "dash.about.step.process.copy": {"tr": "Yumuşatma, baseline, normalizasyon. Her adım adı ve parametreleriyle kaydedilir.", "en": "Smoothing, baselines, normalization. Every step is saved with its name and parameters."},
    "dash.about.step.analyze.title": {"tr": "Analiz et", "en": "Analyze"},
    "dash.about.step.analyze.copy": {"tr": "Genel eğri uydurma değil, tekniğe özgü sonuç tabloları.", "en": "Technique-specific result tables, not generic curve fitting."},
    "dash.about.step.compare.title": {"tr": "Karşılaştır", "en": "Compare"},
    "dash.about.step.compare.copy": {"tr": "Koşuları ortak eksenlerde üst üste koy; her eğri kaynağına bağlı kalır.", "en": "Overlay runs on shared axes; every curve stays linked to its source."},
    "dash.about.step.report.title": {"tr": "Raporla", "en": "Report"},
    "dash.about.step.report.copy": {"tr": "CSV, XLSX, PNG, DOCX, PDF ve sonra tekrar açabileceğin bir proje arşivi.", "en": "CSV, XLSX, PNG, DOCX, PDF, plus a project archive you can reopen later."},
    "dash.about.roadmap.eyebrow": {"tr": "Durum ve yön", "en": "Status and direction"},
    "dash.about.roadmap.title": {"tr": "Bugün neredeyiz, sırada ne var", "en": "Where we are, and what comes next"},
    "dash.about.roadmap.now.label": {"tr": "Şu an kullanılabilir", "en": "Available now"},
    "dash.about.roadmap.now.techniques": {"tr": "Altı teknik, tam sonuç tablolarıyla", "en": "Six techniques with full result tables"},
    "dash.about.roadmap.now.libraries": {"tr": "Açık referans kütüphaneleriyle eşleştirme", "en": "Matching against open reference libraries"},
    "dash.about.roadmap.now.literature": {"tr": "OpenAlex ile literatür araması ve raporda atıf", "en": "Literature search via OpenAlex, cited in reports"},
    "dash.about.roadmap.now.reports": {"tr": "DOCX/PDF raporlar ve tekrar açılabilir proje arşivi", "en": "DOCX/PDF reports and reopenable project archives"},
    "dash.about.roadmap.now.private": {"tr": "Yerel kullanım veya isteğe bağlı Google OAuth ile kendi sunucunda barındırma", "en": "Local execution or optional self-hosted deployment with Google OAuth"},
    "dash.about.roadmap.now.lab": {"tr": "Ortak lab çalışma alanı ve lab markalı raporlar", "en": "Shared lab workspace and lab-branded reports"},
    "dash.about.roadmap.next.label": {"tr": "İsteğe bağlı ve deneysel", "en": "Optional and experimental"},
    "dash.about.roadmap.next.ai": {"tr": "Kaynağa dayalı AI rapor taslakları (kendi Anthropic API anahtarınla açılabilir)", "en": "Source-grounded AI report drafts (opt-in with your own Anthropic API key)"},
    "dash.about.roadmap.next.depth": {"tr": "Kinetik (Kissinger, OFW, KAS, Friedman, Vyazovkin) ve pik dekonvolüsyonu önizleme modülleri", "en": "Kinetics (Kissinger, OFW, KAS, Friedman, Vyazovkin) and peak deconvolution preview modules"},
    "dash.about.sources.eyebrow": {"tr": "Açık veri", "en": "Open data"},
    "dash.about.sources.title": {"tr": "Referans veriler nereden geliyor", "en": "Where the reference data comes from"},
    "dash.about.sources.copy": {"tr": "Her kaydın kendi lisansı ve atfı, eşleşmelerde ve dışa aktarılan raporlarda korunur.", "en": "Each source keeps its own license and attribution in matches and exported reports."},
    "dash.about.sources.use.ftir_raman": {"tr": "FTIR · Raman", "en": "FTIR · Raman"},
    "dash.about.sources.use.raman": {"tr": "Raman", "en": "Raman"},
    "dash.about.sources.use.xrd": {"tr": "XRD", "en": "XRD"},
    "dash.about.sources.use.literature": {"tr": "Literatür", "en": "Literature"},
    "dash.about.notice.title": {"tr": "Yorum sende kalır", "en": "Interpretation stays yours"},
    "dash.about.notice.copy": {"tr": "AxisBench araştırma ve kalite kontrol iş akışlarını destekler. Sertifikalı cihazların, doğrulanmış mevzuat yazılımlarının veya uzman değerlendirmesinin yerini tutmaz; özellikle spektral ve XRD tanımlamalarında.", "en": "AxisBench supports research and QC workflows. It does not replace certified instruments, validated regulatory software or expert judgement, especially for spectral and XRD identifications."},
    "dash.about.links.github": {"tr": "GitHub", "en": "GitHub"},
    "dash.about.links.license": {"tr": "MIT Lisansı", "en": "MIT License"},
    "sidebar.project": {
        "tr": "Proje",
        "en": "Project",
    },
    "sidebar.project.caption": {
        "tr": "Mevcut çalışma alanını .axisbench arşivi olarak kaydet veya yükle.",
        "en": "Save or load the current workspace as a reusable .axisbench archive.",
    },
    "sidebar.project.new": {
        "tr": "Yeni Proje",
        "en": "New Project",
    },
    "sidebar.project.prepare": {
        "tr": "Proje Dosyasını Hazırla",
        "en": "Prepare Project File",
    },
    "sidebar.project.download": {
        "tr": "Proje Dosyasını İndir",
        "en": "Download Project File",
    },
    "sidebar.project.load": {
        "tr": "Projeyi Yükle",
        "en": "Load Project",
    },
    "sidebar.project.load_selected": {
        "tr": "Seçili Projeyi Aç",
        "en": "Load Selected Project",
    },
    "sidebar.pipeline": {
        "tr": "Analiz Geçmişi",
        "en": "Analysis Pipeline",
    },
    "sidebar.about": {
        "tr": "AxisBench Hakkında",
        "en": "About AxisBench",
    },
    "home.title": {
        "tr": "Veri Al",
        "en": "Import Runs",
    },
    "home.caption": {
        "tr": "Termal analiz koşularını içe aktar, metadatasını düzenle ve karşılaştırma ya da analize geç.",
        "en": "Import thermal runs, normalize metadata, and continue into comparison or analysis.",
    },
    "home.hero_badge": {
        "tr": "Çalışma Başlangıcı",
        "en": "Workspace Entry",
    },
    "compare.title": {
        "tr": "Karşılaştırma Alanı",
        "en": "Compare Workspace",
    },
    "compare.caption": {
        "tr": "Kararlı modaliteleri üst üste koy, normalize metadata’yı gör ve rapora girecek overlay’i hazırla.",
        "en": "Overlay stable-modality runs, review normalized metadata, and prepare a report-ready comparison figure.",
    },
    "compare.hero_badge": {
        "tr": "Çoklu Koşu Overlay",
        "en": "Multi-Run Overlay",
    },
    "report.title": {
        "tr": "Rapor Merkezi",
        "en": "Report Center",
    },
    "report.caption": {
        "tr": "Normalize sonuçları dışa aktar, markalı raporu önizle ve müşteri sunumuna uygun çıktı üret.",
        "en": "Export normalized results, preview the branded report package, and generate customer-ready outputs.",
    },
    "report.hero_badge": {
        "tr": "Teslimat Katmanı",
        "en": "Delivery Layer",
    },
    "project.title": {
        "tr": "Proje Alanı",
        "en": "Project Workspace",
    },
    "project.caption": {
        "tr": "Bu projedeki dosyalarınızı ve kaydettiğiniz sonuçları tek yerde görün.",
        "en": "See the files and saved results in this project in one place.",
    },
    "project.hero_badge": {
        "tr": "Oturum Yönetimi",
        "en": "Session Management",
    },
    "project.sidebar_hint": {
        "tr": "`Proje İşlemleri` sekmesinden `Yeni Proje`, `Proje Dosyasını Hazırla`, `Projeyi Yükle` ve `Seçili Projeyi Aç` eylemlerini kullan.",
        "en": "Use the `Project Actions` tab for `New Project`, `Prepare Project File`, `Load Project`, and `Load Selected Project` actions.",
    },
    "license.title": {
        "tr": "Lisans ve Marka",
        "en": "License & Branding",
    },
    "license.caption": {
        "tr": "Ticari aktivasyonu test et ve raporların şirket markasıyla çıkmasını yapılandır.",
        "en": "Test commercial activation and configure company branding for reports.",
    },
    "license.hero_badge": {
        "tr": "Ticari Katman",
        "en": "Commercial Layer",
    },
    "dsc.title": {
        "tr": "DSC Analizi",
        "en": "DSC Analysis",
    },
    "dsc.caption": {
        "tr": "Diferansiyel Taramalı Kalorimetri (DSC) koşularında ham sinyal, Tg, baseline ve pik karakterizasyonunu tek kararlı iş akışında yönet.",
        "en": "Run Differential Scanning Calorimetry (DSC) from raw signal through Tg, baseline, and peak characterization in one stable workflow.",
    },
    "dsc.hero_badge": {
        "tr": "Diferansiyel Taramalı Kalorimetri İş Akışı",
        "en": "Differential Scanning Calorimetry Workflow",
    },
    "tga.title": {
        "tr": "TGA Analizi",
        "en": "TGA Analysis",
    },
    "tga.caption": {
        "tr": "Termogravimetrik Analiz (TGA) koşularında kütle kaybı adımlarını, DTG eğrisini ve kalıntı metriklerini tek kararlı iş akışında çıkar.",
        "en": "Extract mass-loss steps, DTG curves, and residue metrics for Thermogravimetric Analysis (TGA) in one stable workflow.",
    },
    "tga.hero_badge": {
        "tr": "Termogravimetrik Analiz İş Akışı",
        "en": "Thermogravimetric Analysis Workflow",
    },
    "dta.title": {
        "tr": "DTA Analizi",
        "en": "DTA Analysis",
    },
    "dta.caption": {
        "tr": "Diferansiyel Termal Analiz (DTA) sinyalini yumuşatma, baseline düzeltme ve pik yorumu ile aynı kararlı rapor akışında işle.",
        "en": "Process Differential Thermal Analysis (DTA) signals with smoothing, baseline correction, and peak interpretation inside the same stable reporting flow.",
    },
    "dta.hero_badge": {
        "tr": "Diferansiyel Termal Analiz İş Akışı",
        "en": "Differential Thermal Analysis Workflow",
    },
    "xrd.title": {
        "tr": "XRD Analizi",
        "en": "XRD Analysis",
    },
    "xrd.caption": {
        "tr": "X-Işını Difraksiyonu (XRD) desenlerinde ön işleme, pik çıkarımı ve nitel faz adayı eşlemesini kararlı akışta çalıştır.",
        "en": "Run stable preprocessing, peak extraction, and qualitative phase-candidate matching for X-Ray Diffraction (XRD).",
    },
    "xrd.hero_badge": {
        "tr": "X-Işını Difraksiyonu İş Akışı",
        "en": "X-Ray Diffraction Workflow",
    },
    "ftir.title": {
        "tr": "FTIR Analizi",
        "en": "FTIR Analysis",
    },
    "ftir.caption": {
        "tr": "Fourier Dönüşümlü Kızılötesi (FTIR) spektrumlarında ön işleme, pik çıkarımı ve nitel benzerlik adayı sıralamasını kararlı akışta çalıştır.",
        "en": "Run stable preprocessing, peak extraction, and qualitative similarity-candidate ranking for Fourier Transform Infrared (FTIR) spectra.",
    },
    "ftir.hero_badge": {
        "tr": "Fourier Dönüşümlü Kızılötesi İş Akışı",
        "en": "Fourier Transform Infrared Workflow",
    },
    "raman.title": {
        "tr": "Raman Analizi",
        "en": "Raman Analysis",
    },
    "raman.caption": {
        "tr": "Raman Spektroskopisi spektrumlarında ön işleme, pik çıkarımı ve nitel benzerlik adayı sıralamasını kararlı akışta çalıştır.",
        "en": "Run stable preprocessing, peak extraction, and qualitative similarity-candidate ranking for Raman Spectroscopy spectra.",
    },
    "raman.hero_badge": {
        "tr": "Raman Spektroskopisi İş Akışı",
        "en": "Raman Spectroscopy Workflow",
    },
    # Dash Project workspace page (explicit locale via translate_ui; keep in sync with Streamlit where noted)
    "project.dash.guidance_title": {
        "tr": "Bu sayfa ne yapar?",
        "en": "What this page does",
    },
    "project.dash.guidance_body": {
        "tr": (
            "Bu sayfayı çalışma alanı kontrol noktası olarak kullanın: yüklenen koşuları doğrulayın, kaydedilmiş "
            "sonuçları gözden geçirin, karşılaştırma durumunu inceleyin ve AxisBench .axisbench arşivi "
            "kaydetme/yükleme işlemlerini yönetin."
        ),
        "en": (
            "Use this page as the workspace checkpoint: verify loaded runs, review saved results, inspect compare "
            "state, and manage AxisBench project archive (.axisbench) save/load."
        ),
    },
    "project.dash.workflow_title": {
        "tr": "Tipik iş akışı",
        "en": "Typical workflow",
    },
    "project.dash.workflow_step1": {
        "tr": "Koşuları Veri Al sayfasında içe aktarın.",
        "en": "Import runs on the Import Runs page.",
    },
    "project.dash.workflow_step2": {
        "tr": "Proje Alanı’nda veri seti ve kayıtlı sonuç sayılarını doğrulayın.",
        "en": "Use Project Workspace to verify dataset and saved-result counts.",
    },
    "project.dash.workflow_step3": {
        "tr": "Çalışma alanı özeti hazır olduğunda Karşılaştırma ve Rapor’a geçin.",
        "en": "Proceed to Compare Workspace and Report Center when the workspace summary is ready.",
    },
    "project.dash.quick_actions": {
        "tr": "Hızlı işlemler",
        "en": "Quick Actions",
    },
    "project.dash.start_new_workspace": {
        "tr": "Yeni çalışma alanı başlat",
        "en": "Start New Workspace",
    },
    "project.dash.prepare_and_download": {
        "tr": "Arşivi hazırla ve indir (.axisbench)",
        "en": "Prepare & Download Archive (.axisbench)",
    },
    "project.dash.upload_cta": {
        "tr": "Proje arşivi yükle (.axisbench, .scopezip veya .thermozip)",
        "en": "Upload a project archive (.axisbench, .scopezip or .thermozip)",
    },
    "project.dash.selected_archive_prefix": {
        "tr": "Seçilen arşiv:",
        "en": "Selected archive:",
    },
    "project.dash.invalid_archive_extension": {
        "tr": "Yalnızca AxisBench proje arşivleri kabul edilir: .axisbench veya eski .scopezip / .thermozip.",
        "en": "Only AxisBench project archives are accepted: .axisbench, or older .scopezip / .thermozip files.",
    },
    "project.dash.metric_datasets": {
        "tr": "Veri setleri",
        "en": "Datasets",
    },
    "project.dash.metric_saved_results": {
        "tr": "Kayıtlı sonuçlar",
        "en": "Saved Results",
    },
    "project.dash.metric_figures": {
        "tr": "Görseller",
        "en": "Figures",
    },
    "project.dash.metric_history_steps": {
        "tr": "Geçmiş adımları",
        "en": "History Steps",
    },
    "project.dash.active_dataset": {
        "tr": "Etkin veri seti: {name}",
        "en": "Active dataset: {name}",
    },
    "project.dash.compare_workspace_status": {
        "tr": "Karşılaştırma alanı: {state}",
        "en": "Compare workspace: {state}",
    },
    "project.dash.compare_ready": {
        "tr": "Hazır",
        "en": "Ready",
    },
    "project.dash.compare_empty": {
        "tr": "Boş",
        "en": "Empty",
    },
    "project.dash.archive_status": {
        "tr": "Arşiv durumu: {detail}",
        "en": "Archive status: {detail}",
    },
    "project.dash.archive_ready_detail": {
        "tr": "Hazırlanabilir (en az bir kayıtlı sonuç, görsel veya geçmiş adımı)",
        "en": "Ready to prepare (at least one saved result, figure, or history step)",
    },
    "project.dash.archive_needs_detail": {
        "tr": "En az bir kayıtlı sonuç, görsel veya geçmiş adımı gerekir",
        "en": "Needs at least one saved result, figure, or history step",
    },
    "project.dash.next_step_import": {
        "tr": "Önce {import_nav} sayfasından koşu yükleyin.",
        "en": "Start by loading runs from {import_nav}.",
    },
    "project.dash.next_step_results": {
        "tr": "Sıradaki adım: analiz sayfalarından en az bir sonucu kaydedin.",
        "en": "Next step: save at least one analysis result.",
    },
    "project.dash.next_step_compare": {
        "tr": "Sıradaki adım: {compare_nav} içinde koşuları eşleştirin.",
        "en": "Next step: align runs in {compare_nav}.",
    },
    "project.dash.next_step_report": {
        "tr": "Sıradaki adım: {report_nav} içinde çıktı paketini hazırlayın.",
        "en": "Next step: prepare the output package in {report_nav}.",
    },
    "project.dash.workspace_required_title": {
        "tr": "Çalışma alanı gerekli",
        "en": "Workspace required",
    },
    "project.dash.workspace_required_body": {
        "tr": (
            "Etkin çalışma alanı yok. Koşuları yüklemek için Veri Al’a gidin veya buradaki Hızlı İşlemler ile "
            "yeni bir çalışma alanı başlatın / arşiv yükleyin."
        ),
        "en": (
            "No active workspace. Go to Import Runs to load runs, or use Quick Actions here to start or load a "
            "workspace."
        ),
    },
    "project.dash.error_prefix": {
        "tr": "Hata:",
        "en": "Error:",
    },
    "project.dash.loaded_runs": {
        "tr": "Yüklenen koşular",
        "en": "Loaded Runs",
    },
    "project.dash.no_loaded_runs_title": {
        "tr": "Yüklenen koşu yok",
        "en": "No loaded runs",
    },
    "project.dash.no_loaded_runs_body": {
        "tr": "Veri seti yok. Bu çalışma alanını doldurmak için önce koşuları içe aktarın.",
        "en": "No datasets loaded. Import runs first to populate this workspace.",
    },
    "project.dash.saved_result_records": {
        "tr": "Kayıtlı sonuç kayıtları",
        "en": "Saved Result Records",
    },
    "project.dash.results_incomplete_hint": {
        "tr": "Bazı sonuç kayıtları eksik; dışa aktarmada dışlanır.",
        "en": "Some result records are incomplete and are excluded from exports.",
    },
    "project.dash.no_saved_results_title": {
        "tr": "Kayıtlı sonuç yok",
        "en": "No saved results",
    },
    "project.dash.no_saved_results_body": {
        "tr": "Henüz kayıtlı sonuç yok. Analizleri çalıştırın, ardından sonuç kayıtlarını burada doğrulayın.",
        "en": "No saved results yet. Run analyses, then return here to confirm result records.",
    },
    "project.dash.compare_workspace": {
        "tr": "Karşılaştırma alanı",
        "en": "Compare Workspace",
    },
    "project.dash.analysis_type": {
        "tr": "Analiz türü:",
        "en": "Analysis Type:",
    },
    "project.dash.selected_runs": {
        "tr": "Seçili koşular:",
        "en": "Selected Runs:",
    },
    "project.dash.saved_figure": {
        "tr": "Kaydedilen görsel:",
        "en": "Saved Figure:",
    },
    "project.dash.no_compare_notes": {
        "tr": "Henüz karşılaştırma notu yok.",
        "en": "No compare notes yet.",
    },
    "project.dash.none_label": {
        "tr": "Yok",
        "en": "None",
    },
    "project.dash.na_label": {
        "tr": "Yok",
        "en": "N/A",
    },
    "project.dash.choose_archive_first": {
        "tr": "Önce bir AxisBench proje arşivi seçin (.axisbench).",
        "en": "Choose an AxisBench project archive first (.axisbench).",
    },
    "project.dash.clear_workspace_warning": {
        "tr": "Yeni, boş bir proje mevcut projenin yerini alacak. Saklamak istiyorsanız önce mevcut projenin arşivini indirin.",
        "en": "A new, empty project will replace the current one. Download the current project archive first if you want to keep it.",
    },
    "project.dash.clear_workspace_confirm": {
        "tr": "Yeni bir proje başlatmayı onaylayın.",
        "en": "Confirm to start a new project.",
    },
    "project.dash.load_replace_warning": {
        "tr": "Arşiv mevcut projenin yerini alacak. Saklamak istiyorsanız önce mevcut projenin arşivini indirin, sonra onaylayın.",
        "en": "The archive will replace the current project. Download the current project archive first if you want to keep it, then confirm.",
    },
    "project.dash.load_confirm_simple": {
        "tr": "Seçilen AxisBench arşivini yüklemeyi onaylayın.",
        "en": "Confirm to load the selected archive.",
    },
    "project.dash.confirm_clear": {
        "tr": "Yeni proje başlat",
        "en": "Start new project",
    },
    "project.dash.confirm_generic": {
        "tr": "Onayla",
        "en": "Confirm",
    },
    "project.dash.continue_loading": {
        "tr": "Yüklemeye devam et",
        "en": "Continue loading",
    },
    "project.dash.prepare_archive_first": {
        "tr": "Önce arşivi hazırla",
        "en": "Prepare archive first",
    },
    "project.dash.cancel": {
        "tr": "İptal",
        "en": "Cancel",
    },
    "project.dash.action_cancelled": {
        "tr": "Proje eylemi iptal edildi.",
        "en": "Project action cancelled.",
    },
    "project.dash.workspace_cleared": {
        "tr": "Yeni bir çalışma alanı başlatıldı.",
        "en": "Started a fresh workspace.",
    },
    "project.dash.project_loaded": {
        "tr": "Proje yüklendi: {datasets} veri seti, {results} sonuç.",
        "en": "Project loaded: {datasets} datasets, {results} results.",
    },
    "project.dash.archive_eligibility_warning": {
        "tr": "Arşiv, en az bir kayıtlı sonuç, görsel veya geçmiş adımından sonra hazırlanabilir.",
        "en": "Archive preparation is enabled after at least one saved result, figure, or history step.",
    },
    "project.dash.archive_downloading": {
        "tr": "Arşiv hazırlandı. AxisBench proje arşivi (.axisbench) indiriliyor…",
        "en": "Archive prepared. Downloading the AxisBench project archive (.axisbench)…",
    },
    "project.dash.save_failed": {
        "tr": "Kaydetme başarısız: {error}",
        "en": "Save failed: {error}",
    },
    "project.dash.no_workspace_save_title": {
        "tr": "Çalışma alanı gerekli",
        "en": "Workspace required",
    },
    "project.dash.no_workspace_save_body": {
        "tr": "Kaydedilecek etkin çalışma alanı yok. Önce veri içe aktarın veya bir .axisbench proje arşivi yükleyin.",
        "en": "No active workspace to save. Import data or load an AxisBench project archive (.axisbench) first.",
    },
    "project.dash.presets.title": {
        "tr": "Preset taşınabilirliği",
        "en": "Preset portability",
    },
    "project.dash.presets.help": {
        "tr": "Presetleri JSON olarak dışa/içe aktarın; presetler .axisbench proje arşivleriyle de taşınır.",
        "en": "Export/import presets as JSON; presets also travel inside .axisbench project archives.",
    },
    "project.dash.presets.export_type_label": {
        "tr": "Analiz tipi",
        "en": "Analysis type",
    },
    "project.dash.presets.export_name_label": {
        "tr": "Dışa aktarılacak preset",
        "en": "Preset to export",
    },
    "project.dash.presets.export_btn": {
        "tr": "Preset JSON'u dışa aktar",
        "en": "Export preset JSON",
    },
    "project.dash.presets.import_title": {
        "tr": "Preset içe aktar",
        "en": "Import preset",
    },
    "project.dash.presets.upload_caption": {
        "tr": "Bir preset .json dosyası bırakın veya seçmek için tıklayın",
        "en": "Drop a preset .json file or click to select",
    },
    "project.dash.presets.exported": {
        "tr": "Preset dışa aktarıldı: {preset}",
        "en": "Preset exported: {preset}",
    },
    "project.dash.presets.export_failed": {
        "tr": "Preset dışa aktarılamadı: {error}",
        "en": "Preset export failed: {error}",
    },
    "project.dash.presets.imported": {
        "tr": "Preset içe aktarıldı: {preset}",
        "en": "Preset imported: {preset}",
    },
    "project.dash.presets.imported_renamed": {
        "tr": "İçe aktarıldı: '{requested}' adı kullanımda olduğundan '{preset}' olarak kaydedildi.",
        "en": "Imported as '{preset}' — the name '{requested}' was already in use.",
    },
    "project.dash.presets.import_failed": {
        "tr": "Preset içe aktarılamadı: {error}",
        "en": "Preset import failed: {error}",
    },
    "project.dash.presets.import_invalid": {
        "tr": "Geçersiz preset dosyası: {error}",
        "en": "Invalid preset file: {error}",
    },
    "project.dash.presets.import_not_json": {
        "tr": "Lütfen bir preset .json dosyası seçin.",
        "en": "Please choose a preset .json file.",
    },
    "project.dash.presets.restored": {
        "tr": "Arşivden {count} preset geri yüklendi.",
        "en": "{count} preset(s) restored from the archive.",
    },
    "project.dash.presets.renamed": {
        "tr": "Ad çakışması nedeniyle yeniden adlandırıldı: {names}",
        "en": "Renamed due to name collisions: {names}",
    },

    # --- Preview modules navigation + kinetics page ---
    "nav.preview_badge": {
        "tr": "Önizleme",
        "en": "Preview",
    },
    "nav.collapse_sidebar": {
        "tr": "Kenar çubuğunu gizle",
        "en": "Hide sidebar",
    },
    "nav.expand_sidebar": {
        "tr": "Kenar çubuğunu göster",
        "en": "Show sidebar",
    },
    "nav.kinetics": {
        "tr": "Kinetik Analiz",
        "en": "Kinetic Analysis",
    },
    "dash.kinetics.title": {
        "tr": "Kinetik Analiz",
        "en": "Kinetic Analysis",
    },
    "dash.kinetics.caption": {
        "tr": "Farklı ısıtma hızlarındaki ölçümlerden bir reaksiyonun aktivasyon enerjisini hesaplayın.",
        "en": "Calculate the activation energy of a reaction from runs at different heating rates.",
    },
    "dash.kinetics.badge": {
        "tr": "Önizleme Modülü",
        "en": "Preview Module",
    },
    "dash.kinetics.guidance_what_title": {
        "tr": "Bu sayfa ne yapar?",
        "en": "What does this page do?",
    },
    "dash.kinetics.guidance_what_body": {
        "tr": "Çoklu ısıtma hızı deneylerinden aktivasyon enerjisi (Ea) hesaplar. Kissinger tepe sıcaklığı kaymasını, OFW, KAS, Friedman ve Vyazovkin ise dönüşüm seviyelerinde izokonversiyonel analizi kullanır.",
        "en": "Computes activation energy (Ea) from multi-heating-rate experiments. Kissinger uses the peak-temperature shift; OFW, KAS, Friedman, and Vyazovkin use isoconversional analysis across conversion levels.",
    },
    "dash.kinetics.workflow_step1": {
        "tr": "En az iki farklı ısıtma hızında DSC veya TGA veri seti içe aktarın.",
        "en": "Import at least two DSC or TGA datasets measured at different heating rates.",
    },
    "dash.kinetics.workflow_step2": {
        "tr": "DSC için önce DSC sayfasında baz çizgisi düzeltmesi çalıştırın; ısıtma hızlarını doğrulayın veya girin.",
        "en": "For DSC, run baseline correction on the DSC page first; verify or enter heating rates.",
    },
    "dash.kinetics.workflow_step3": {
        "tr": "Yöntemi seçin, parametreleri girin ve analizi çalıştırın.",
        "en": "Choose the method, enter parameters, and run the analysis.",
    },
    "dash.kinetics.usage_title": {
        "tr": "Bilimsel dürüstlük notları",
        "en": "Scientific honesty notes",
    },
    "dash.kinetics.usage_bullet1": {
        "tr": "Isıtma hızları yalnızca izlenebilir kaynaklardan kullanılır (dosyadan ayrıştırılmış veya açıkça girilmiş); eksik değerler varsayılan olarak doldurulmaz.",
        "en": "Heating rates are only used when traceable (parsed from the file or explicitly entered); missing values are never filled with a default.",
    },
    "dash.kinetics.usage_bullet2": {
        "tr": "Kissinger tepe sıcaklıkları siz girersiniz ya da kayıtlı DSC analizinin tepe tablosundan alınır; hiçbir zaman uydurulmaz.",
        "en": "Kissinger peak temperatures come from your input or a saved DSC analysis peak table; they are never invented.",
    },
    "dash.kinetics.next_step_body": {
        "tr": "Sonuç, çalışma alanına kaydedilir ve Rapor Merkezi ile proje arşivine dahil edilir.",
        "en": "The result is saved to the workspace and flows into Report Center and the project archive.",
    },
    "dash.kinetics.setup_title": {
        "tr": "Kurulum",
        "en": "Setup",
    },
    "dash.kinetics.label_method": {
        "tr": "Kinetik yöntem",
        "en": "Kinetic method",
    },
    "dash.kinetics.method.kissinger": {
        "tr": "Kissinger (tepe kayması)",
        "en": "Kissinger (peak shift)",
    },
    "dash.kinetics.method.ofw": {
        "tr": "Ozawa-Flynn-Wall (izokonversiyonel)",
        "en": "Ozawa-Flynn-Wall (isoconversional)",
    },
    "dash.kinetics.method.friedman": {
        "tr": "Friedman (diferansiyel izokonversiyonel)",
        "en": "Friedman (differential isoconversional)",
    },
    "dash.kinetics.method.kas": {
        "tr": "Kissinger-Akahira-Sunose (izokonversiyonel, OFW'den doğru)",
        "en": "Kissinger-Akahira-Sunose (isoconversional, more accurate than OFW)",
    },
    "dash.kinetics.method.vyazovkin": {
        "tr": "Vyazovkin (gelişmiş, ICTAC önerisi; güven aralığı yok)",
        "en": "Vyazovkin (advanced, ICTAC-recommended; no confidence interval)",
    },
    "dash.kinetics.label_input_mode": {
        "tr": "Girdi kaynağı",
        "en": "Input source",
    },
    "dash.kinetics.mode.datasets": {
        "tr": "Çalışma alanı veri setleri",
        "en": "Workspace datasets",
    },
    "dash.kinetics.mode.manual": {
        "tr": "Elle (β, Tp) girişi",
        "en": "Manual (β, Tp) entry",
    },
    "dash.kinetics.label_datasets": {
        "tr": "Veri setleri (en az iki, aynı mod)",
        "en": "Datasets (at least two, same modality)",
    },
    "dash.kinetics.no_eligible": {
        "tr": "Uygun veri seti yok. Önce en az iki DSC veya TGA veri seti içe aktarın.",
        "en": "No eligible datasets. Import at least two DSC or TGA datasets first.",
    },
    "dash.kinetics.rate_label": {
        "tr": "β (°C/min)",
        "en": "β (°C/min)",
    },
    "dash.kinetics.rate_hint_metadata": {
        "tr": "İzlenebilir değer: {value} °C/min ({source}). Boş bırakılırsa bu değer kullanılır.",
        "en": "Traceable value: {value} °C/min ({source}). Leave blank to use it.",
    },
    "dash.kinetics.rate_hint_missing": {
        "tr": "İzlenebilir ısıtma hızı yok — açıkça bir değer girin (kullanıcı beyanı olarak kaydedilir).",
        "en": "No traceable heating rate — enter a value explicitly (recorded as user-declared).",
    },
    "dash.kinetics.rate_hint_user": {
        "tr": "Boş bırakılırsa çalışma engellenir; varsayılan değer kullanılmaz.",
        "en": "If left blank the run is blocked; no default value is used.",
    },
    "dash.kinetics.event_window_label": {
        "tr": "Olay penceresi (°C)",
        "en": "Event window (°C)",
    },
    "dash.kinetics.event_window_hint": {
        "tr": "Dönüşüm (α) tek bir olayı tanımlamalı. Boş bırakılırsa veri setinde tek olay varsa o kullanılır; birden fazla olay (ör. erime + kür, nem + bozunma) varsa pencereyi girin.",
        "en": "Conversion (α) must describe one event. Left blank, the dataset's only event is used; with several events (e.g. melt + cure, moisture + decomposition) enter its window.",
    },
    "dash.kinetics.tp_label": {
        "tr": "Tepe sıcaklığı Tp (°C)",
        "en": "Peak temperature Tp (°C)",
    },
    "dash.kinetics.tp_hint_single": {
        "tr": "Kayıtlı DSC analizinde tek tepe bulundu ({value} °C); boş bırakılırsa o kullanılır.",
        "en": "Saved DSC analysis has one detected peak ({value} °C); leave blank to reuse it.",
    },
    "dash.kinetics.tp_hint_multi": {
        "tr": "Kayıtlı DSC analizinde {count} tepe var; tepeyi açıkça girin (°C).",
        "en": "Saved DSC analysis detected {count} peaks; enter the peak temperature explicitly (°C).",
    },
    "dash.kinetics.tp_hint_required": {
        "tr": "Gerekli — tepe sıcaklığı sizin girdiniz veya kayıtlı bir analiz sonucu olmalıdır.",
        "en": "Required — the peak temperature must be your input or a traceable saved analysis result.",
    },
    "dash.kinetics.params_title": {
        "tr": "Parametreler",
        "en": "Parameters",
    },
    "dash.kinetics.label_alpha_min": {
        "tr": "α min",
        "en": "α min",
    },
    "dash.kinetics.label_alpha_max": {
        "tr": "α max",
        "en": "α max",
    },
    "dash.kinetics.label_alpha_step": {
        "tr": "α adımı",
        "en": "α step",
    },
    "dash.kinetics.label_confidence": {
        "tr": "Güven düzeyi",
        "en": "Confidence level",
    },
    "dash.kinetics.manual_table_help": {
        "tr": "Her satıra ısıtma hızı (°C/min) ve tepe sıcaklığı (°C) girin. En az iki farklı pozitif ısıtma hızı gerekir.",
        "en": "Enter one heating rate (°C/min) and peak temperature (°C) per row. At least two distinct positive heating rates are required.",
    },
    "dash.kinetics.col_heating_rate": {
        "tr": "β (°C/min)",
        "en": "β (°C/min)",
    },
    "dash.kinetics.col_peak_temp": {
        "tr": "Tp (°C)",
        "en": "Tp (°C)",
    },
    "dash.kinetics.btn_add_point": {
        "tr": "Nokta ekle",
        "en": "Add point",
    },
    "dash.kinetics.run_title": {
        "tr": "Çalıştır",
        "en": "Run",
    },
    "dash.kinetics.btn_run": {
        "tr": "Kinetik analizi çalıştır",
        "en": "Run kinetic analysis",
    },
    "dash.kinetics.run_failed": {
        "tr": "Analiz engellendi veya başarısız: {error}",
        "en": "Analysis blocked or failed: {error}",
    },
    "dash.kinetics.run_saved": {
        "tr": "Sonuç çalışma alanına kaydedildi: {rid}",
        "en": "Result saved to the workspace: {rid}",
    },
    "dash.kinetics.empty_result": {
        "tr": "Henüz sonuç yok. Analizi çalıştırın.",
        "en": "No result yet. Run the analysis.",
    },
    "dash.kinetics.result_title": {
        "tr": "Sonuçlar",
        "en": "Results",
    },
    "dash.kinetics.metric.ea": {
        "tr": "Aktivasyon enerjisi Ea",
        "en": "Activation energy Ea",
    },
    "dash.kinetics.metric.ea_range": {
        "tr": "Ea aralığı",
        "en": "Ea range",
    },
    "dash.kinetics.metric.ea_mean": {
        "tr": "Ortalama Ea",
        "en": "Mean Ea",
    },
    "dash.kinetics.metric.r2": {
        "tr": "R²",
        "en": "R²",
    },
    "dash.kinetics.metric.points": {
        "tr": "Nokta sayısı",
        "en": "Fitted points",
    },
    "dash.kinetics.metric.conversion_points": {
        "tr": "Dönüşüm seviyesi",
        "en": "Conversion levels",
    },
    "dash.kinetics.ci_label": {
        "tr": "{level} Ea güven aralığı",
        "en": "{level} Ea confidence interval",
    },
    "dash.kinetics.ci_withheld": {
        "tr": "Ea güven aralığı saklandı: {reason}",
        "en": "Ea confidence interval withheld: {reason}",
    },
    "dash.kinetics.intercept_label": {
        "tr": "Regresyon kesim noktası ln(A·R/Ea)",
        "en": "Regression intercept ln(A·R/Ea)",
    },
    "dash.kinetics.ln_a_label": {
        "tr": "Türetilmiş ln(A) [min⁻¹]",
        "en": "Derived ln(A) [min⁻¹]",
    },
    "dash.kinetics.intercept_semantics_title": {
        "tr": "Kesim noktası anlamı",
        "en": "Intercept semantics",
    },
    "dash.kinetics.table.alpha": {
        "tr": "α",
        "en": "α",
    },
    "dash.kinetics.table.ea": {
        "tr": "Ea (kJ/mol)",
        "en": "Ea (kJ/mol)",
    },
    "dash.kinetics.table.ci_low": {
        "tr": "GA alt (kJ/mol)",
        "en": "CI low (kJ/mol)",
    },
    "dash.kinetics.table.ci_high": {
        "tr": "GA üst (kJ/mol)",
        "en": "CI high (kJ/mol)",
    },
    "dash.kinetics.table.r2": {
        "tr": "R²",
        "en": "R²",
    },
    "dash.kinetics.table.n": {
        "tr": "Nokta",
        "en": "Points",
    },
    "dash.kinetics.table.ci_status": {
        "tr": "GA durumu",
        "en": "CI status",
    },
    "dash.kinetics.ea_vs_alpha_title": {
        "tr": "Aktivasyon enerjisi — dönüşüm ilişkisi",
        "en": "Activation energy vs conversion",
    },
    "dash.kinetics.regression_plot_title": {
        "tr": "{method} doğrusallaştırması",
        "en": "{method} linearization",
    },
    "dash.kinetics.limitations_title": {
        "tr": "Sınırlamalar ve GA kapsamı",
        "en": "Limitations & CI scope",
    },
    "dash.kinetics.provenance_title": {
        "tr": "İşlem ve köken",
        "en": "Processing & provenance",
    },
    "dash.kinetics.prereq_workspace_body": {
        "tr": "Önce bir çalışma alanı gerekir. Veri içe aktarın veya bir .axisbench proje arşivi yükleyin.",
        "en": "A workspace is required first. Import data or load a .axisbench project archive.",
    },
    "dash.kinetics.select_datasets_hint": {
        "tr": "En az iki veri seti seçin; her biri için izlenebilir ısıtma hızı gerekir.",
        "en": "Select at least two datasets; each needs a traceable heating rate.",
    },
    "dash.kinetics.series_observed": {
        "tr": "Gözlenen noktalar",
        "en": "Observed points",
    },
    "dash.kinetics.series_fit": {
        "tr": "Regresyon doğrusu",
        "en": "Fitted line",
    },
    # --- Peak Deconvolution (preview module) ---
    "nav.deconvolution": {
        "tr": "Pik Dekonvolüsyonu",
        "en": "Peak Deconvolution",
    },
    "dash.deconvolution.title": {
        "tr": "Pik Dekonvolüsyonu",
        "en": "Peak Deconvolution",
    },
    "dash.deconvolution.caption": {
        "tr": "İç içe geçmiş pikleri ayrı ayrı pikler olarak ayırın.",
        "en": "Split overlapping peaks into separate peaks.",
    },
    "dash.deconvolution.badge": {
        "tr": "Önizleme Modülü",
        "en": "Preview Module",
    },
    "dash.deconvolution.guidance_what_title": {
        "tr": "Bu sayfa ne yapar?",
        "en": "What this page does",
    },
    "dash.deconvolution.guidance_what_body": {
        "tr": "Kaydedilmiş analiz durumundan bir sinyal tabanı seçer ve sunucu tarafında lmfit ile en küçük kareler uydurması yapar. Bileşen sayısı sizin seçiminizdir; fiziksel olarak kaç geçiş/bant/faz olduğunun kanıtı değildir.",
        "en": "Fits a non-linear least-squares model with lmfit on the server, using a signal basis from the saved analysis state. The component count is your modelling choice; it is not evidence of how many physical transitions, bands, or phases exist.",
    },
    "dash.deconvolution.workflow_step1": {
        "tr": "Veri setini ve sinyal tabanını seçin. Var olmayan bir taban engellenir; sessizce ham veriye düşülmez.",
        "en": "Pick a dataset and a signal basis. A missing basis is blocked; there is no silent fallback to raw.",
    },
    "dash.deconvolution.workflow_step2": {
        "tr": "Bileşen sayısını, pik şeklini ve isteğe bağlı eksen aralığını belirleyin. Başlangıç tahminlerini boş bırakırsanız otomatik tahmin kullanılır.",
        "en": "Choose the component count, peak shape, and an optional axis window. Leave the initial guesses blank to use the automatic estimate.",
    },
    "dash.deconvolution.workflow_step3": {
        "tr": "Çalıştırın; metrikler, bileşen tablosu, artık grafiği ve kaynak bilgisi kaydedilen sonuçtan yeniden oluşturulur.",
        "en": "Run it; metrics, the component table, the residual plot, and provenance are re-rendered from the saved result.",
    },
    "dash.deconvolution.usage_title": {
        "tr": "Sınırlar",
        "en": "Limits",
    },
    "dash.deconvolution.usage_bullet1": {
        "tr": "Güçlü çakışmada parametreler yüksek korelasyonludur ve genişlik/alan değerleri modele bağlıdır.",
        "en": "Strongly overlapping components give highly correlated parameters; widths and areas depend on the model choice.",
    },
    "dash.deconvolution.usage_bullet2": {
        "tr": "lmfit 'amplitude' değeri entegre alan parametresidir, tepe yüksekliği değildir. Yükseklik ve FWHM ayrı sütunlarda verilir.",
        "en": "lmfit's 'amplitude' is an integrated area parameter, not a peak height. Height and FWHM are reported separately.",
    },
    "dash.deconvolution.usage_bullet3": {
        "tr": "SSE/serbestlik derecesi ağırlıksız bir istatistiktir; ölçüm belirsizliğiyle ağırlıklandırılmış indirgenmiş χ² değildir.",
        "en": "SSE per degree of freedom is unweighted; it is not a measurement-uncertainty-weighted reduced χ².",
    },
    "dash.deconvolution.next_step_body": {
        "tr": "Sonuçları Proje sayfasından inceleyin, Rapor Merkezi'ne ekleyin veya .axisbench arşivine kaydedin.",
        "en": "Review the result on the Project page, include it in the Report Center, or save the .axisbench archive.",
    },
    "dash.deconvolution.setup_title": {
        "tr": "Veri ve sinyal tabanı",
        "en": "Data and signal basis",
    },
    "dash.deconvolution.label_dataset": {
        "tr": "Veri seti",
        "en": "Dataset",
    },
    "dash.deconvolution.label_basis": {
        "tr": "Sinyal tabanı",
        "en": "Signal basis",
    },
    "dash.deconvolution.no_dataset_hint": {
        "tr": "Dekonvolüsyon için uygun veri seti yok. Önce Veri içe aktarın (DSC, DTA, TGA, FTIR, Raman veya XRD).",
        "en": "No dataset eligible for deconvolution. Import data first (DSC, DTA, TGA, FTIR, Raman, or XRD).",
    },
    "dash.deconvolution.basis.raw": {
        "tr": "Ham sinyal (kaydedildiği gibi)",
        "en": "Raw signal (as stored)",
    },
    "dash.deconvolution.basis.smoothed": {
        "tr": "Yumuşatılmış",
        "en": "Smoothed",
    },
    "dash.deconvolution.basis.corrected": {
        "tr": "Baz çizgisi düzeltilmiş",
        "en": "Baseline-corrected",
    },
    "dash.deconvolution.basis.normalized": {
        "tr": "Normalize edilmiş",
        "en": "Normalized",
    },
    "dash.deconvolution.reason.no_usable_samples": {
        "tr": "içe aktarılan veri setinde sonlu eksen/sinyal örnekleri yok",
        "en": "the imported dataset has no finite axis/signal samples",
    },
    "dash.deconvolution.reason.no_saved_analysis_state": {
        "tr": "bu veri seti için henüz kaydedilmiş bir modalite analizi yok",
        "en": "no saved modality analysis exists for this dataset yet",
    },
    "dash.deconvolution.reason.raw_signal_not_aligned_with_effective_axis": {
        "tr": "ham veri yalnızca özgün içe aktarma ekseninde var; kaydedilen analiz durumu dönüştürülmüş bir eksen kullanıyor",
        "en": "the raw data exists only on the original imported axis while the saved analysis state uses a converted effective axis",
    },
    "dash.deconvolution.reason.no_saved_smoothed_curve": {
        "tr": "kaydedilmiş yumuşatılmış eğri yok",
        "en": "no smoothed curve was saved",
    },
    "dash.deconvolution.reason.no_saved_corrected_curve": {
        "tr": "kaydedilmiş baz çizgisi düzeltilmiş eğri yok",
        "en": "no baseline-corrected curve was saved",
    },
    "dash.deconvolution.reason.no_saved_normalized_curve": {
        "tr": "kaydedilmiş normalize eğri yok",
        "en": "no normalized curve was saved",
    },
    "dash.deconvolution.basis_ready": {
        "tr": "Geçerli eksen: {x_label} — {axis_role}; sinyal: {y_label} ({signal_role}). Aralık: {domain}.",
        "en": "Effective axis: {x_label} — {axis_role}; signal: {y_label} ({signal_role}). Domain: {domain}.",
    },
    "dash.deconvolution.basis_ready_no_analysis": {
        "tr": "Bu veri setinde kaydedilmiş analiz durumu yok; yalnızca ham sinyal kullanılabilir ve eksen içe aktarıldığı gibidir.",
        "en": "This dataset has no saved analysis state, so only the raw signal is available and the axis is the imported one.",
    },
    "dash.deconvolution.basis_unavailable": {
        "tr": "'{basis}' tabanı kullanılamıyor: {reason}. Yedek taban kullanılmaz.",
        "en": "The '{basis}' basis is unavailable: {reason}. No fallback basis is substituted.",
    },
    "dash.deconvolution.fit_title": {
        "tr": "Uydurma ayarları",
        "en": "Fit configuration",
    },
    "dash.deconvolution.label_n_peaks": {
        "tr": "Bileşen sayısı (1–10)",
        "en": "Number of components (1–10)",
    },
    "dash.deconvolution.label_peak_shape": {
        "tr": "Pik şekli",
        "en": "Peak shape",
    },
    "dash.deconvolution.shape.gaussian": {
        "tr": "Gaussian",
        "en": "Gaussian",
    },
    "dash.deconvolution.shape.lorentzian": {
        "tr": "Lorentzian",
        "en": "Lorentzian",
    },
    "dash.deconvolution.shape.pseudo_voigt": {
        "tr": "Pseudo-Voigt",
        "en": "Pseudo-Voigt",
    },
    "dash.deconvolution.label_use_range": {
        "tr": "Eksen aralığını sınırla",
        "en": "Restrict the axis range",
    },
    "dash.deconvolution.label_range_min": {
        "tr": "Aralık başlangıcı ({unit})",
        "en": "Range start ({unit})",
    },
    "dash.deconvolution.label_range_max": {
        "tr": "Aralık sonu ({unit})",
        "en": "Range end ({unit})",
    },
    "dash.deconvolution.label_invert": {
        "tr": "Uydurma için sinyali ters çevir",
        "en": "Invert signal for fitting",
    },
    "dash.deconvolution.invert_help": {
        "tr": "Kapalıyken sinyal kaydedildiği gibi uydurulur. Açıkken yalnızca bu çalıştırma için y ile -1 çarpılır ve bu dönüşüm kaynak bilgisine yazılır. Otomatik ters çevirme yoktur.",
        "en": "When off, the signal is fitted exactly as stored. When on, y is multiplied by -1 for this run only and the transform is recorded in provenance. There is no automatic inversion.",
    },
    "dash.deconvolution.label_use_guesses": {
        "tr": "Başlangıç tahminleri ver",
        "en": "Provide initial guesses",
    },
    "dash.deconvolution.guesses_help": {
        "tr": "Boş bırakılan her alan otomatik tahminden gelir ve kaynak bilgisinde 'auto' olarak kaydedilir. Sizden gelmeyen değerler sizin girmiş gibi kaydedilmez.",
        "en": "Every blank field comes from the automatic estimate and is recorded as 'auto' in provenance. Values you did not enter are never recorded as yours.",
    },
    "dash.deconvolution.guess_center": {
        "tr": "Merkez",
        "en": "Center",
    },
    "dash.deconvolution.guess_amplitude": {
        "tr": "Entegre genlik / alan parametresi",
        "en": "Integrated amplitude / area parameter",
    },
    "dash.deconvolution.guess_sigma": {
        "tr": "Sigma",
        "en": "Sigma",
    },
    "dash.deconvolution.field_auto_placeholder": {
        "tr": "otomatik",
        "en": "auto",
    },
    "dash.deconvolution.guess_hint": {
        "tr": "Boş alan = otomatik tahmin",
        "en": "Blank field = automatic estimate",
    },
    "dash.deconvolution.component_title": {
        "tr": "Bileşen {index}",
        "en": "Component {index}",
    },
    "dash.deconvolution.run_title": {
        "tr": "Çalıştır",
        "en": "Run",
    },
    "dash.deconvolution.btn_run": {
        "tr": "Dekonvolüsyonu çalıştır",
        "en": "Run deconvolution",
    },
    "dash.deconvolution.run_saved": {
        "tr": "Sonuç çalışma alanına kaydedildi: {rid}",
        "en": "Result saved to the workspace: {rid}",
    },
    "dash.deconvolution.run_failed": {
        "tr": "Uydurma engellendi veya başarısız: {error}",
        "en": "Fit blocked or failed: {error}",
    },
    "dash.deconvolution.result_title": {
        "tr": "Sonuç",
        "en": "Result",
    },
    "dash.deconvolution.table_title": {
        "tr": "Bileşen parametreleri",
        "en": "Component parameters",
    },
    "dash.deconvolution.table.peak": {
        "tr": "Bileşen",
        "en": "Component",
    },
    "dash.deconvolution.table.center": {
        "tr": "Merkez",
        "en": "Center",
    },
    "dash.deconvolution.table.amplitude": {
        "tr": "Entegre genlik / alan parametresi",
        "en": "Integrated amplitude / area parameter",
    },
    "dash.deconvolution.table.sigma": {
        "tr": "Sigma",
        "en": "Sigma",
    },
    "dash.deconvolution.table.fwhm": {
        "tr": "FWHM",
        "en": "FWHM",
    },
    "dash.deconvolution.table.height": {
        "tr": "Yükseklik",
        "en": "Height",
    },
    "dash.deconvolution.table.fraction": {
        "tr": "Lorentzian oranı (PV)",
        "en": "Lorentzian fraction (PV)",
    },
    "dash.deconvolution.amplitude_note": {
        "tr": "'Entegre genlik / alan parametresi' lmfit 'amplitude' değeridir ve tepe yüksekliği değildir. Yükseklik ayrı sütunda verilir.",
        "en": "'Integrated amplitude / area parameter' is lmfit's 'amplitude' and is not a peak height. Height is reported in its own column.",
    },
    "dash.deconvolution.residual_title": {
        "tr": "Artıklar (ölçülen − uydurulan)",
        "en": "Residuals (measured − fitted)",
    },
    "dash.deconvolution.metric.r2": {
        "tr": "R²",
        "en": "R²",
    },
    "dash.deconvolution.metric.rmse": {
        "tr": "RMSE",
        "en": "RMSE",
    },
    "dash.deconvolution.metric.mae": {
        "tr": "MAE",
        "en": "MAE",
    },
    "dash.deconvolution.metric.max_residual": {
        "tr": "Maks |artık|",
        "en": "Max |residual|",
    },
    "dash.deconvolution.metric.sse_per_dof": {
        "tr": "Ağırlıksız SSE / SD",
        "en": "Unweighted SSE / DoF",
    },
    "dash.deconvolution.metric.dof": {
        "tr": "Serbestlik derecesi",
        "en": "Degrees of freedom",
    },
    "dash.deconvolution.fit_quality_note": {
        "tr": "Ağırlıksız SSE/SD, ölçüm belirsizliğiyle ağırlıklandırılmış indirgenmiş χ² değildir.",
        "en": "Unweighted SSE/DoF is not a measurement-uncertainty-weighted reduced χ².",
    },
    "dash.deconvolution.series_input": {
        "tr": "Uydurulan girdi",
        "en": "Fitted input",
    },
    "dash.deconvolution.series_total": {
        "tr": "Toplam uydurma",
        "en": "Total fit",
    },
    "dash.deconvolution.series_component": {
        "tr": "Bileşen {index}",
        "en": "Component {index}",
    },
    "dash.deconvolution.series_zero": {
        "tr": "Sıfır referansı",
        "en": "Zero reference",
    },
    "dash.deconvolution.series_residual": {
        "tr": "Artık (ölçülen − uydurulan)",
        "en": "Residual (measured − fitted)",
    },
    "dash.deconvolution.warnings_title": {
        "tr": "Uyarılar",
        "en": "Warnings",
    },
    "dash.deconvolution.inversion_note": {
        "tr": "Bu uydurma, kullanıcı isteğiyle -1 ile çarpılmış sinyal üzerinde yapıldı; bileşenler bu bildirilen uydurma tabanını tanımlar.",
        "en": "This fit used the signal multiplied by -1 at explicit user request; the components describe that declared fitting basis.",
    },
    "dash.deconvolution.limitations_title": {
        "tr": "Uydurma sınırları",
        "en": "Fit limitations",
    },
    "dash.deconvolution.provenance_title": {
        "tr": "İşleme ve kaynak bilgisi",
        "en": "Processing and provenance",
    },
    "dash.deconvolution.unit_unspecified": {
        "tr": "birim belirtilmemiş",
        "en": "unit unspecified",
    },
}


def normalize_ui_locale(locale: str | None) -> str:
    """Normalize a UI locale string to a supported language code (tr/en)."""
    loc = (locale or "en").lower().split("-", 1)[0]
    return loc if loc in SUPPORTED_LANGUAGES else "en"



# Shared lab workspace (settings page, self-hosted multi-user mode).
TRANSLATIONS.update(
    {
        'settings.lab_title': {"tr": 'Lab', "en": 'Lab'},
        'settings.lab_note': {"tr": "Paylaşılan lab çalışma alanı, üyeler ve lab markalı raporlar.", "en": 'Shared lab workspace, members and lab-branded reports.'},
        'settings.lab_create_label': {"tr": 'Lab adı', "en": 'Lab name'},
        'settings.lab_create': {"tr": 'Lab oluştur', "en": 'Create lab'},
        'settings.lab_role_owner': {"tr": 'Sahip', "en": 'Owner'},
        'settings.lab_role_member': {"tr": 'Üye', "en": 'Member'},
        'settings.lab_invite_label': {"tr": 'E-posta ile üye davet et', "en": 'Invite a member by email'},
        'settings.lab_invite': {"tr": 'Davet et', "en": 'Invite'},
        'settings.lab_members': {"tr": 'Üyeler', "en": 'Members'},
        'settings.lab_member_invited': {"tr": 'Davet edildi', "en": 'Invited'},
        'settings.lab_member_active': {"tr": 'Aktif', "en": 'Active'},
        'settings.lab_remove': {"tr": 'Çıkar', "en": 'Remove'},
        'settings.lab_branding': {"tr": 'Rapor markası', "en": 'Report branding'},
        'settings.lab_branding_note': {"tr": 'Lab üyelerinin tüm DOCX ve PDF raporlarında kapak, sayfa başlığı ve altbilgi olarak kullanılır.', "en": "Used on the cover, running header and footer of every lab member's DOCX and PDF report."},
        'settings.lab_brand_name': {"tr": 'Raporda görünen lab adı', "en": 'Lab name on reports'},
        'settings.lab_brand_institution': {"tr": 'Kurum', "en": 'Institution'},
        'settings.lab_brand_color': {"tr": 'Vurgu rengi', "en": 'Accent colour'},
        'settings.lab_brand_footer': {"tr": 'Altbilgi metni', "en": 'Footer text'},
        'settings.lab_brand_save': {"tr": 'Markayı kaydet', "en": 'Save branding'},
        'settings.lab_projects': {"tr": 'Paylaşılan projeler', "en": 'Shared projects'},
        'settings.lab_projects_empty': {"tr": 'Henüz paylaşılan proje yok.', "en": 'No shared projects yet.'},
        'settings.lab_project_line': {"tr": '{datasets} veri seti, {results} sonuç', "en": '{datasets} datasets, {results} results'},
        'settings.lab_shared_by': {"tr": 'Paylaşan: {name}', "en": 'Shared by {name}'},
        'settings.lab_open': {"tr": 'Aç', "en": 'Open'},
        'settings.lab_share_current': {"tr": 'Açık projeyi lab ile paylaş', "en": 'Share the open project with the lab'},
        'settings.lab_shared_ok': {"tr": "Proje lab çalışma alanına taşındı.", "en": 'Project moved to the lab workspace.'},
        'settings.lab_opened': {"tr": 'Lab projesi açıldı.', "en": 'Lab project opened.'},
        'settings.lab_done': {"tr": 'Kaydedildi.', "en": 'Saved.'},
        'settings.lab_error': {"tr": 'İşlem yapılamadı: {detail}', "en": 'Could not complete that: {detail}'},
    }
)


def translate_ui(locale: str | None, key: str, /, **kwargs) -> str:
    """Translate a UI key using explicit locale (Dash and other non-Streamlit callers).

    Does not read Streamlit session state. Falls back to English when a key or language is missing.
    ``locale``/``key`` are positional-only so catalog placeholders such as ``{key}`` can be
    passed as format kwargs (``key=...``) without colliding with the signature.
    """
    lang = normalize_ui_locale(locale)
    entry = TRANSLATIONS.get(key)
    if entry is None:
        text = key
    else:
        text = entry.get(lang) or entry.get("en") or key
    if kwargs:
        return text.format(**kwargs)
    return text


def get_language() -> str:
    """Return the active UI language."""
    lang = st.session_state.get("ui_language", "tr")
    if lang not in SUPPORTED_LANGUAGES:
        lang = "tr"
        st.session_state["ui_language"] = lang
    return lang


def t(key: str, /, **kwargs) -> str:
    """Translate a UI key using the current session language."""
    lang = get_language()
    entry = TRANSLATIONS.get(key)
    if entry is None:
        text = key
    else:
        text = entry.get(lang) or entry.get("en") or key
    if kwargs:
        return text.format(**kwargs)
    return text


def tx(tr: str, en: str, **kwargs) -> str:
    """Translate inline text using the current session language."""
    text = tr if get_language() == "tr" else en
    if kwargs:
        return text.format(**kwargs)
    return text


# First sign-in survey (dash_app.components.onboarding).
TRANSLATIONS.update(
    {
        'onboarding.title': {"tr": "AxisBench'e hoş geldin", "en": 'Welcome to AxisBench'},
        'onboarding.intro': {"tr": "Başlamadan önce üç kısa soru. Cevaplar yalnızca AxisBench'i kimlerin kullandığını anlamamız için.", "en": 'Three quick questions before you start. Your answers only help us understand who uses AxisBench.'},
        'onboarding.role_label': {"tr": 'Rolün', "en": 'Your role'},
        'onboarding.sector_label': {"tr": 'Çalıştığın sektör', "en": 'Where you work'},
        'onboarding.material_label': {"tr": 'Ağırlıklı çalıştığın malzeme', "en": 'Main material family'},
        'onboarding.select': {"tr": 'Seç...', "en": 'Select...'},
        'onboarding.submit': {"tr": 'Devam et', "en": 'Continue'},
        'onboarding.missing': {"tr": 'Lütfen üç soruyu da cevapla.', "en": 'Please answer all three questions.'},
        'onboarding.save_failed': {"tr": 'Cevaplar kaydedilemedi, tekrar dene.', "en": 'Your answers could not be saved. Please try again.'},
        'onboarding.role.undergrad': {"tr": 'Lisans öğrencisi', "en": 'Undergraduate student'},
        'onboarding.role.masters': {"tr": 'Yüksek lisans öğrencisi', "en": "Master's student"},
        'onboarding.role.phd': {"tr": 'Doktora öğrencisi', "en": 'PhD student'},
        'onboarding.role.postdoc': {"tr": 'Doktora sonrası araştırmacı', "en": 'Postdoctoral researcher'},
        'onboarding.role.faculty_pi': {"tr": 'Öğretim üyesi / proje yürütücüsü', "en": 'Faculty / principal investigator'},
        'onboarding.role.research_scientist': {"tr": 'Araştırmacı / bilim insanı', "en": 'Research scientist'},
        'onboarding.role.lab_manager': {"tr": 'Laboratuvar sorumlusu / teknisyen', "en": 'Lab manager / technician'},
        'onboarding.role.rd_engineer': {"tr": 'Ar-Ge mühendisi', "en": 'R&D engineer'},
        'onboarding.role.qc_analyst': {"tr": 'Kalite kontrol analisti', "en": 'Quality control analyst'},
        'onboarding.role.process_engineer': {"tr": 'Proses / üretim mühendisi', "en": 'Process / production engineer'},
        'onboarding.role.consultant': {"tr": 'Danışman', "en": 'Consultant'},
        'onboarding.role.other': {"tr": 'Diğer', "en": 'Other'},
        'onboarding.sector.academia': {"tr": 'Üniversite / akademi', "en": 'University / academia'},
        'onboarding.sector.government_lab': {"tr": 'Kamu / ulusal laboratuvar', "en": 'Government / national lab'},
        'onboarding.sector.research_institute': {"tr": 'Bağımsız araştırma enstitüsü', "en": 'Independent research institute'},
        'onboarding.sector.industry_rd': {"tr": 'Endüstri — Ar-Ge', "en": 'Industry — R&D'},
        'onboarding.sector.industry_qc': {"tr": 'Endüstri — kalite / üretim', "en": 'Industry — quality / production'},
        'onboarding.sector.contract_lab': {"tr": 'Test / analiz laboratuvarı', "en": 'Contract testing lab'},
        'onboarding.sector.startup': {"tr": 'Girişim', "en": 'Startup'},
        'onboarding.sector.other': {"tr": 'Diğer', "en": 'Other'},
        'onboarding.material.polymers': {"tr": 'Polimerler / plastikler', "en": 'Polymers / plastics'},
        'onboarding.material.metals': {"tr": 'Metaller / alaşımlar', "en": 'Metals / alloys'},
        'onboarding.material.ceramics_glass': {"tr": 'Seramik / cam', "en": 'Ceramics / glass'},
        'onboarding.material.composites': {"tr": 'Kompozitler', "en": 'Composites'},
        'onboarding.material.pharma': {"tr": 'İlaç / biyomalzeme', "en": 'Pharmaceuticals / biomaterials'},
        'onboarding.material.energy': {"tr": 'Enerji / batarya', "en": 'Energy / batteries'},
        'onboarding.material.semiconductors': {"tr": 'Yarı iletken / elektronik', "en": 'Semiconductors / electronics'},
        'onboarding.material.chemicals': {"tr": 'Kimyasallar / katalizör', "en": 'Chemicals / catalysts'},
        'onboarding.material.minerals': {"tr": 'Mineraller / jeoloji', "en": 'Minerals / geology'},
        'onboarding.material.food': {"tr": 'Gıda / tarım', "en": 'Food / agriculture'},
        'onboarding.material.other': {"tr": 'Diğer', "en": 'Other'},
    }
)


# Personal project list (self-hosted account mode).
TRANSLATIONS.update(
    {
        'projects.title': {"tr": 'Projelerim', "en": 'Your projects'},
        'projects.note': {"tr": 'Hesabınıza kaydedilen tüm projeler.', "en": 'Every project saved to your account.'},
        'projects.empty_name': {"tr": 'Boş proje', "en": 'Empty project'},
        'projects.meta': {"tr": 'Veri seti: {datasets}, sonuç: {results}', "en": 'Datasets: {datasets}, results: {results}'},
        'projects.current': {"tr": 'Açık', "en": 'Open now'},
        'projects.open': {"tr": 'Aç', "en": 'Open'},
        'projects.load_error': {"tr": 'Projeler yüklenemedi: {detail}', "en": 'Projects could not be loaded: {detail}'},
    }
)


# Admin panel (operators listed in MATERIALSCOPE_ADMIN_EMAILS).
TRANSLATIONS.update(
    {
        'nav.admin': {"tr": 'Yönetim', "en": 'Admin'},
        'admin.page_title': {"tr": 'Yönetim paneli', "en": 'Admin panel'},
        'admin.page_caption': {"tr": 'Kullanıcılar, kayıtlar ve etkinlik özeti', "en": 'Users, sign-ups and activity overview'},
        'admin.not_found': {"tr": 'Sayfa bulunamadı', "en": 'Page not found'},
        'admin.metrics_title': {"tr": 'Özet', "en": 'Overview'},
        'admin.total_users': {"tr": 'Toplam kullanıcı', "en": 'Total users'},
        'admin.signups_7d': {"tr": 'Kayıt, son 7 gün', "en": 'Sign-ups, last 7 days'},
        'admin.signups_30d': {"tr": 'Kayıt, son 30 gün', "en": 'Sign-ups, last 30 days'},
        'admin.active_7d': {"tr": 'Aktif, son 7 gün', "en": 'Active, last 7 days'},
        'admin.active_30d': {"tr": 'Aktif, son 30 gün', "en": 'Active, last 30 days'},
        'admin.by_role': {"tr": 'Rol', "en": 'Role'},
        'admin.by_sector': {"tr": 'Sektör', "en": 'Sector'},
        'admin.by_material': {"tr": 'Malzeme', "en": 'Material'},
        'admin.unanswered': {"tr": 'Cevaplanmadı', "en": 'Not answered'},
        'admin.users_title': {"tr": 'Kullanıcılar', "en": 'Users'},
        'admin.users_note': {"tr": 'Bu kurulumda kayıtlı hesaplar ve son giriş zamanları.', "en": 'Registered accounts and recent sign-ins on this deployment.'},
        'admin.col_user': {"tr": 'Kullanıcı', "en": 'User'},
        'admin.col_signed_up': {"tr": 'Kayıt', "en": 'Signed up'},
        'admin.col_last_login': {"tr": 'Son giriş', "en": 'Last sign-in'},
        'admin.col_survey': {"tr": 'Profil', "en": 'Profile'},
        'admin.col_ai': {"tr": 'AI harcaması', "en": 'AI spend'},
        'admin.audit_title': {"tr": 'Değişiklik kaydı', "en": 'Audit log'},
        'admin.audit_empty': {"tr": 'Henüz kayıt yok.', "en": 'No entries yet.'},
    }
)


# Literature search controls (dash_app/components/literature_compare_ui.py).
TRANSLATIONS.update(
    {
        'dash.analysis.ftir.literature.max_claims': {"tr": 'Yorum cümlesi sayısı', "en": 'Interpretation claims'},
        'dash.analysis.raman.literature.max_claims': {"tr": 'Yorum cümlesi sayısı', "en": 'Interpretation claims'},
        'literature.plan.top_k': {"tr": 'Sonuç sayısı (en fazla {n})', "en": 'Results (up to {n})'},
        'literature.plan.years': {"tr": 'Yayın yılı', "en": 'Publication year'},
        'literature.plan.oa_only': {"tr": 'Yalnızca açık erişim', "en": 'Open access only'},
    }
)


# Plain-language page intros, first-run welcome, post-import next step and
# readable import warnings (dash_app/components/page_guidance.py,
# onboarding.py, import_messages.py). Written for someone who has never used a
# characterization workbench.
TRANSLATIONS.update(
    {
        'dash.page_intro.title': {"tr": 'Bu sayfa ne işe yarar?', "en": 'What is this page for?'},
        'dash.page_intro.how_title': {"tr": 'Nasıl kullanılır', "en": 'How to use it'},

        'dash.page_intro.import.what': {
            "tr": "AxisBench'te her şey bir ölçüm dosyasıyla başlar. Cihazınızdan aldığınız dosyayı (CSV, TXT, XLSX, XY…) burada sisteme tanıtırsınız: hangi teknikle ölçüldüğünü seçer, hangi sütunun ne olduğunu onaylarsınız. Yüklediğiniz dosya projenizde saklanır, sonra analiz sayfalarında kullanılır.",
            "en": "Everything in AxisBench starts with a measurement file. Here you bring in the file from your instrument (CSV, TXT, XLSX, XY…): you pick the technique it was measured with and confirm which column is which. The file is kept in your project and used on the analysis pages.",
        },
        'dash.page_intro.import.step1': {"tr": 'Ölçüm tekniğini seçin (DSC, TGA, XRD…).', "en": 'Pick the measurement technique (DSC, TGA, XRD…).'},
        'dash.page_intro.import.step2': {"tr": 'Dosyanızı sürükleyip bırakın; ilk satırları önizlemede görürsünüz.', "en": 'Drag and drop your file; you will see its first rows in a preview.'},
        'dash.page_intro.import.step3': {"tr": 'Sütunları kontrol edip içe aktarın, ardından açılan düğmeyle analize geçin.', "en": 'Check the columns and import, then use the button that appears to go to the analysis.'},

        'dash.page_intro.project.what': {
            "tr": "Projenizi bir klasör gibi düşünebilirsiniz: yüklediğiniz dosyalar, çalıştırdığınız analizler ve kaydettiğiniz sonuçlar burada bir arada durur. Buradan neyin hazır olduğunu görebilir, projeyi bilgisayarınıza yedekleyebilir ya da daha önce yedeklediğiniz bir projeyi geri açabilirsiniz.",
            "en": "Think of your project as a folder: the files you uploaded, the analyses you ran and the results you saved all live here together. You can see what is ready, back the project up to your computer, or open a project you backed up earlier.",
        },
        'dash.page_intro.project.step1': {"tr": 'Yüklenen dosyalarınıza ve kaydedilmiş sonuçlarınıza göz atın.', "en": 'Look over your uploaded files and saved results.'},
        'dash.page_intro.project.step2': {"tr": 'Bir şey eksikse İçe Aktarma veya analiz sayfasına dönün.', "en": 'If something is missing, go back to Import or the analysis page.'},
        'dash.page_intro.project.step3': {"tr": 'İsterseniz projeyi .axisbench dosyası olarak indirip saklayın.', "en": 'If you like, download the project as a .axisbench file to keep it.'},

        'dash.page_intro.report.what': {
            "tr": "Analizini bitirdiğiniz sonuçları paylaşılabilir bir rapora dönüştürdüğünüz yer. Rapora hangi sonuçların gireceğini siz seçersiniz; isterseniz laboratuvar adı, analist adı ve logo da eklersiniz. Ham veriyi ya da sonuç tablolarını Excel/CSV olarak da indirebilirsiniz.",
            "en": "This is where finished results become a report you can share. You choose which results go in, and can add your lab name, analyst name and logo. You can also download raw data or result tables as Excel/CSV.",
        },
        'dash.page_intro.report.step1': {"tr": 'Rapora girecek sonuçları seçin.', "en": 'Choose the results that go into the report.'},
        'dash.page_intro.report.step2': {"tr": 'Başlık, laboratuvar adı ve logo gibi bilgileri ekleyin (isteğe bağlı).', "en": 'Add a title, lab name and logo if you want (optional).'},
        'dash.page_intro.report.step3': {"tr": 'Word, PDF ya da tablo olarak indirin.', "en": 'Download as Word, PDF or a table.'},
        'dash.page_intro.report.note': {"tr": 'Burada bir sonuç göremiyorsanız önce bir analiz sayfasında analizi çalıştırıp sonucu kaydedin.', "en": 'If you see no results here, first run an analysis on an analysis page and save the result.'},

        'dash.page_intro.compare.what': {
            "tr": "Birden fazla ölçümü aynı grafikte üst üste görmek için kullanılır. Örneğin iki farklı polimerin DSC eğrilerini ya da aynı numunenin işlemden önceki ve sonraki XRD desenlerini tek grafikte karşılaştırabilirsiniz.",
            "en": "Use this to see several measurements on top of each other in one chart. For example, compare the DSC curves of two polymers, or the XRD patterns of one sample before and after treatment.",
        },
        'dash.page_intro.compare.step1': {"tr": 'Tekniği seçin (ör. DSC).', "en": 'Pick the technique (e.g. DSC).'},
        'dash.page_intro.compare.step2': {"tr": 'Karşılaştırmak istediğiniz dosyaları işaretleyin.', "en": 'Tick the files you want to compare.'},
        'dash.page_intro.compare.step3': {"tr": 'Grafiği inceleyin; notunuzu yazıp karşılaştırmayı kaydedin.', "en": 'Look at the chart, add a note and save the comparison.'},

        'dash.page_intro.dsc.what': {
            "tr": "DSC, numune ısıtılırken ya da soğutulurken ne kadar ısı aldığını veya verdiğini ölçer. Bu sayfa eğrinizdeki tepeleri ve basamakları bulur: erime ve kristalleşme sıcaklıkları, camsı geçiş sıcaklığı (Tg) ve bu olayların enerjisi (J/g).",
            "en": "DSC measures how much heat a sample takes in or gives off while it is heated or cooled. This page finds the peaks and steps in your curve: melting and crystallization temperatures, the glass transition (Tg) and the energy of each event (J/g).",
        },
        'dash.page_intro.dsc.step1': {"tr": 'Analiz edilecek DSC dosyasını seçin.', "en": 'Pick the DSC file to analyse.'},
        'dash.page_intro.dsc.step2': {"tr": 'Hazır ayarlardan birini seçin; emin değilseniz varsayılan iyi bir başlangıçtır.', "en": 'Choose a preset; if unsure, the default is a good start.'},
        'dash.page_intro.dsc.step3': {"tr": 'Çalıştır sekmesinden analizi başlatın, sonucu inceleyip kaydedin.', "en": 'Start the analysis from the Run tab, check the result and save it.'},

        'dash.page_intro.tga.what': {
            "tr": "TGA, numune ısıtılırken kütlesinin nasıl değiştiğini ölçer. Bu sayfa kütle kaybının hangi sıcaklıklarda olduğunu, her basamakta yüzde kaç kütle kaybedildiğini ve sonunda ne kadar kalıntı kaldığını (ör. kül veya dolgu) hesaplar.",
            "en": "TGA measures how a sample's mass changes while it is heated. This page finds the temperatures where mass is lost, how many percent is lost in each step and how much residue is left at the end (e.g. ash or filler).",
        },
        'dash.page_intro.tga.step1': {"tr": 'Analiz edilecek TGA dosyasını seçin.', "en": 'Pick the TGA file to analyse.'},
        'dash.page_intro.tga.step2': {"tr": 'Hazır ayarlardan birini seçin; emin değilseniz varsayılan iyi bir başlangıçtır.', "en": 'Choose a preset; if unsure, the default is a good start.'},
        'dash.page_intro.tga.step3': {"tr": 'Çalıştır sekmesinden analizi başlatın, sonucu inceleyip kaydedin.', "en": 'Start the analysis from the Run tab, check the result and save it.'},

        'dash.page_intro.dta.what': {
            "tr": "DTA, numune ile referans malzeme birlikte ısıtılırken aralarındaki sıcaklık farkını ölçer. Bu sayfa erime, kristalleşme ya da faz değişimi gibi olayların nerede başladığını ve tepe yaptığını bulur.",
            "en": "DTA measures the temperature difference between a sample and a reference heated together. This page finds where events such as melting, crystallization or a phase change start and peak.",
        },
        'dash.page_intro.dta.step1': {"tr": 'Analiz edilecek DTA dosyasını seçin.', "en": 'Pick the DTA file to analyse.'},
        'dash.page_intro.dta.step2': {"tr": 'Hazır ayarlardan birini seçin; emin değilseniz varsayılan iyi bir başlangıçtır.', "en": 'Choose a preset; if unsure, the default is a good start.'},
        'dash.page_intro.dta.step3': {"tr": 'Çalıştır sekmesinden analizi başlatın, sonucu inceleyip kaydedin.', "en": 'Start the analysis from the Run tab, check the result and save it.'},

        'dash.page_intro.ftir.what': {
            "tr": "FTIR spektrumu, malzemenin kızılötesi ışığı hangi dalga sayılarında soğurduğunu gösterir; bu da içinde hangi kimyasal bağların ve grupların olduğunu anlatır. Bu sayfa spektrumunuzdaki bantları bulur ve referans kütüphanesindeki en çok benzeyen malzemeleri listeler.",
            "en": "An FTIR spectrum shows at which wavenumbers a material absorbs infrared light, which tells you which chemical bonds and groups it contains. This page finds the bands in your spectrum and lists the most similar materials in the reference library.",
        },
        'dash.page_intro.ftir.step1': {"tr": 'Analiz edilecek FTIR dosyasını seçin.', "en": 'Pick the FTIR file to analyse.'},
        'dash.page_intro.ftir.step2': {"tr": 'Hazır ayarlardan birini seçin; emin değilseniz varsayılan iyi bir başlangıçtır.', "en": 'Choose a preset; if unsure, the default is a good start.'},
        'dash.page_intro.ftir.step3': {"tr": 'Çalıştır sekmesinden analizi başlatın; bulunan bantlara ve benzer malzemelere bakın.', "en": 'Start the analysis from the Run tab; look at the bands found and the similar materials.'},
        'dash.page_intro.ftir.note': {"tr": 'Kütüphane eşleşmesi bir öneridir, kesin tanı değildir; sonucu kendi bilginizle değerlendirin.', "en": 'A library match is a suggestion, not a final identification; judge it with your own knowledge.'},

        'dash.page_intro.raman.what': {
            "tr": "Raman spektrumu, malzemeye lazer gönderildiğinde saçılan ışıktaki kaymaları gösterir ve malzemenin parmak izi gibidir. Bu sayfa spektrumunuzdaki pikleri bulur ve referans kütüphanesindeki en çok benzeyen malzemeleri listeler.",
            "en": "A Raman spectrum shows the shifts in light scattered when a laser hits the material, and works like a fingerprint. This page finds the peaks in your spectrum and lists the most similar materials in the reference library.",
        },
        'dash.page_intro.raman.step1': {"tr": 'Analiz edilecek Raman dosyasını seçin.', "en": 'Pick the Raman file to analyse.'},
        'dash.page_intro.raman.step2': {"tr": 'Hazır ayarlardan birini seçin; emin değilseniz varsayılan iyi bir başlangıçtır.', "en": 'Choose a preset; if unsure, the default is a good start.'},
        'dash.page_intro.raman.step3': {"tr": 'Çalıştır sekmesinden analizi başlatın; bulunan piklere ve benzer malzemelere bakın.', "en": 'Start the analysis from the Run tab; look at the peaks found and the similar materials.'},
        'dash.page_intro.raman.note': {"tr": 'Kütüphane eşleşmesi bir öneridir, kesin tanı değildir; sonucu kendi bilginizle değerlendirin.', "en": 'A library match is a suggestion, not a final identification; judge it with your own knowledge.'},

        'dash.page_intro.xrd.what': {
            "tr": "XRD, X-ışınlarının numunedeki kristallerden hangi açılarda yansıdığını ölçer. Her kristal fazın kendine özgü bir pik deseni vardır. Bu sayfa desenizdeki pikleri bulur ve referans veritabanıyla karşılaştırarak numunenizde hangi fazların olabileceğini listeler.",
            "en": "XRD measures the angles at which X-rays reflect off the crystals in your sample. Every crystalline phase has its own peak pattern. This page finds the peaks in your pattern and compares them with a reference database to list the phases your sample may contain.",
        },
        'dash.page_intro.xrd.step1': {"tr": 'Analiz edilecek XRD dosyasını seçin.', "en": 'Pick the XRD file to analyse.'},
        'dash.page_intro.xrd.step2': {"tr": 'Cihazınızın X-ışını tüpünü kontrol edin (çoğu cihazda Cu Kα1, 1.5406 Å).', "en": "Check your instrument's X-ray tube (on most instruments Cu Kα1, 1.5406 Å)."},
        'dash.page_intro.xrd.step3': {"tr": 'Çalıştır sekmesinden analizi başlatın; bulunan piklere ve olası fazlara bakın.', "en": 'Start the analysis from the Run tab; look at the peaks found and the possible phases.'},
        'dash.page_intro.xrd.note': {"tr": 'Faz listesi bir ön taramadır; kesin faz tayini için sonucu uzman gözüyle değerlendirin.', "en": 'The phase list is a first screening; a final phase identification needs expert judgement.'},

        'dash.page_intro.kinetics.what': {
            "tr": "Bir reaksiyonun (bozunma, kürlenme vb.) başlaması için gereken enerjiye aktivasyon enerjisi denir. Bunu bulmak için aynı numuneyi en az üç farklı ısıtma hızında (ör. 5, 10 ve 20 °C/dk) ölçmüş olmanız gerekir. Bu sayfa bu ölçümleri birlikte değerlendirip aktivasyon enerjisini hesaplar.",
            "en": "The energy a reaction (decomposition, curing, etc.) needs to get going is called the activation energy. To find it you need the same sample measured at three or more heating rates (e.g. 5, 10 and 20 °C/min). This page evaluates those runs together and calculates the activation energy.",
        },
        'dash.page_intro.kinetics.step1': {"tr": 'Aynı numunenin farklı ısıtma hızlarındaki DSC veya TGA dosyalarını yükleyin; ısıtma hızını içe aktarırken girin.', "en": 'Upload DSC or TGA files of the same sample at different heating rates; enter the heating rate while importing.'},
        'dash.page_intro.kinetics.step2': {"tr": 'Bu sayfada o dosyaları ve bir hesaplama yöntemi seçin.', "en": 'Select those files and a calculation method on this page.'},
        'dash.page_intro.kinetics.step3': {"tr": '"Kinetik analizi çalıştır" düğmesine basın ve bulunan aktivasyon enerjisine bakın.', "en": 'Press "Run kinetic analysis" and look at the activation energy found.'},

        'dash.page_intro.deconvolution.what': {
            "tr": "Bazen iki ya da daha fazla pik birbirine karışır ve tek bir geniş pik gibi görünür. Bu sayfa o bölgeyi, seçtiğiniz sayıda ayrı pikin toplamı olarak modeller; böylece her pikin yerini, genişliğini ve alanını ayrı ayrı görürsünüz.",
            "en": "Sometimes two or more peaks overlap and look like one broad peak. This page models that region as the sum of a number of separate peaks you choose, so you can see each peak's position, width and area on its own.",
        },
        'dash.page_intro.deconvolution.step1': {"tr": 'Önce bir analiz sayfasında analizi çalıştırıp kaydedin, sonra burada o sonucu seçin.', "en": 'First run and save an analysis on an analysis page, then pick that result here.'},
        'dash.page_intro.deconvolution.step2': {"tr": 'İncelemek istediğiniz aralığı ve kaç pik olacağını belirleyin.', "en": 'Set the range you want to study and how many peaks to use.'},
        'dash.page_intro.deconvolution.step3': {"tr": '"Dekonvolüsyonu çalıştır" düğmesine basın; her pikin ayrı değerlerini tabloda görün.', "en": "Press \"Run deconvolution\" and read each peak's values in the table."},
        'dash.page_intro.deconvolution.note': {"tr": 'Kaç pik kullanılacağına siz karar verirsiniz; bu sayı tek başına numunede o kadar olay ya da faz olduğunu kanıtlamaz.', "en": 'You decide how many peaks to use; that number alone does not prove the sample has that many events or phases.'},

        'dash.page_intro.settings.what': {
            "tr": "Dil, renk teması, hesabınız ve planınızla ilgili ayarlar burada. Yaptığınız seçimler hesabınıza kaydedilir, başka bir bilgisayardan girdiğinizde de aynı kalır.",
            "en": "Settings for language, colour theme, your account and your plan live here. Your choices are saved to your account and stay the same when you sign in from another computer.",
        },
        'dash.page_intro.settings.step1': {"tr": 'Dili ve temayı seçin.', "en": 'Choose your language and theme.'},
        'dash.page_intro.settings.step2': {"tr": 'Planınızı ve kullanım limitlerinizi kontrol edin.', "en": 'Check your plan and usage limits.'},
        'dash.page_intro.settings.step3': {"tr": 'Değişiklikleri kaydedin.', "en": 'Save your changes.'},

        # First-run welcome, shown once right after the three survey questions.
        'onboarding.welcome_title': {"tr": "AxisBench'e hoş geldiniz", "en": 'Welcome to AxisBench'},
        'onboarding.welcome_intro': {
            "tr": 'Ölçüm dosyanızdan rapora üç adımda gidersiniz:',
            "en": 'You go from a measurement file to a report in three steps:',
        },
        'onboarding.welcome_step1_title': {"tr": 'Dosyanızı yükleyin', "en": 'Upload your file'},
        'onboarding.welcome_step1_body': {
            "tr": 'İçe Aktarma sayfasında tekniği seçip cihazınızdan aldığınız dosyayı bırakın.',
            "en": 'On the Import page, pick the technique and drop the file from your instrument.',
        },
        'onboarding.welcome_step2_title': {"tr": 'Analizi çalıştırın', "en": 'Run the analysis'},
        'onboarding.welcome_step2_body': {
            "tr": 'İçe aktarınca çıkan düğmeyle tekniğin sayfasına geçin ve Çalıştır sekmesinden başlatın.',
            "en": "After importing, use the button that appears to open the technique's page and start it from the Run tab.",
        },
        'onboarding.welcome_step3_title': {"tr": 'Raporunuzu alın', "en": 'Get your report'},
        'onboarding.welcome_step3_body': {
            "tr": 'Sonucu kaydedin; Rapor Merkezi\'nden Word veya PDF olarak indirin.',
            "en": 'Save the result, then download it as Word or PDF from the Report Center.',
        },
        'onboarding.welcome_hint': {
            "tr": 'Her sayfanın üstünde "Bu sayfa ne işe yarar?" kutusu var; takıldığınızda oraya bakın.',
            "en": 'Every page has a "What is this page for?" box at the top; look there whenever you are stuck.',
        },
        'onboarding.welcome_start': {"tr": 'İlk dosyamı yükle', "en": 'Upload my first file'},
        'onboarding.welcome_later': {"tr": 'Önce etrafa bakayım', "en": 'Let me look around first'},
        'onboarding.intro_short': {
            "tr": 'Başlamadan önce üç kısa soru. Cevaplarınız yalnızca AxisBench\'i kimlerin kullandığını anlamamıza yardımcı olur.',
            "en": 'Three quick questions before you start. Your answers only help us understand who uses AxisBench.',
        },

        # Post-import next step on the Import page.
        'dash.home.import_done_title': {"tr": '"{name}" yüklendi.', "en": '"{name}" is imported.'},
        'dash.home.import_done_next': {
            "tr": 'Sıradaki adım: {technique} analizini çalıştırmak.',
            "en": 'Next step: run the {technique} analysis.',
        },
        'dash.home.import_done_cta': {"tr": '{technique} analizine git', "en": 'Go to {technique} analysis'},
        'dash.home.datasets_col.display_name': {"tr": 'Dosya', "en": 'File'},
        'dash.home.datasets_col.data_type': {"tr": 'Teknik', "en": 'Technique'},
        'dash.home.datasets_col.sample_name': {"tr": 'Numune', "en": 'Sample'},
        'dash.home.datasets_col.points': {"tr": 'Veri noktası', "en": 'Data points'},
        'dash.home.datasets_col.validation_status': {"tr": 'Durum', "en": 'Status'},
        'dash.home.datasets_col.vendor': {"tr": 'Cihaz markası', "en": 'Instrument maker'},
        'dash.home.datasets_col.key': {"tr": 'Kimlik', "en": 'ID'},
        'dash.home.import_done_notes': {"tr": 'Dosyayla ilgili notlar:', "en": 'Notes about the file:'},
        'dash.home.import_wavelength_assumed': {
            "tr": 'Dosyada X-ışını dalga boyu yazmıyordu; seçtiğiniz {value} Å kullanılacak. Farklı bir tüp kullandıysanız XRD sayfasında değiştirebilirsiniz.',
            "en": 'The file did not state an X-ray wavelength; the {value} Å you chose will be used. If your tube differs, change it on the XRD page.',
        },
        'dash.home.confidence_value.high': {"tr": 'yüksek', "en": 'high'},
        'dash.home.confidence_value.medium': {"tr": 'orta', "en": 'medium'},
        'dash.home.confidence_value.review': {"tr": 'kontrol edin', "en": 'please check'},
        'dash.home.validation_status_ready': {"tr": 'Analize hazır', "en": 'Ready to analyse'},
        'dash.home.validation_status_check': {"tr": 'Göz atın', "en": 'Worth a look'},
        'dash.home.validation_status_problem': {"tr": 'Sorun var', "en": 'Has a problem'},

        # Readable versions of the most common import / dataset warnings.
        'import_msg.wavelength_missing': {
            "tr": 'Dosyada X-ışını dalga boyu yazmıyor. Faz eşleştirmeden önce cihazınızın tüpünü seçin (çoğu cihazda Cu Kα1, 1.5406 Å).',
            "en": "The file does not state an X-ray wavelength. Pick your instrument's tube before phase matching (on most instruments Cu Kα1, 1.5406 Å).",
        },
        'import_msg.mass_missing': {
            "tr": 'Numune kütlesi girilmedi; kütleye göre hesaplanan değerler (ör. J/g) gösterilemeyebilir.',
            "en": 'Sample mass was not entered; values per mass (e.g. J/g) may not be shown.',
        },
        'import_msg.rate_missing': {
            "tr": 'Isıtma hızı girilmedi; kinetik analiz ve bazı karşılaştırmalar yapılamaz.',
            "en": 'Heating rate was not entered; kinetic analysis and some comparisons are not possible.',
        },
        'import_msg.metadata_missing': {
            "tr": 'Raporda boş kalacak: {fields}. İçe aktarırken yazabilirsiniz.',
            "en": 'Blank in the report: {fields}. You can type it in while importing.',
        },
        'import_msg.field.sample_name': {"tr": 'numune adı', "en": 'sample name'},
        'import_msg.review_required': {
            "tr": 'Dosya biçimi tam tanınamadı; sütunların doğru eşlendiğini kontrol edin.',
            "en": 'The file format was not fully recognised; check that the columns are mapped correctly.',
        },
        'import_msg.signal_column_unsure': {
            "tr": "Ölçüm sinyali sütunundan emin olamadık ('{column}'); doğru sütunu seçtiğinizi kontrol edin.",
            "en": "We were not sure about the signal column ('{column}'); check that you picked the right one.",
        },
        'import_msg.not_run_yet': {
            "tr": 'Bu dosyada henüz analiz çalıştırılmadı.',
            "en": 'No analysis has been run on this file yet.',
        },
    }
)

# In-app feedback button and form (dash_app.components.feedback).
TRANSLATIONS.update(
    {
        'feedback.open': {"tr": 'Geri bildirim', "en": 'Feedback'},
        'feedback.open_title': {"tr": 'Hata, yanlış sonuç ya da öneri bildir', "en": 'Report a bug, a wrong result or an idea'},
        'feedback.title': {"tr": 'Geri bildirim gönder', "en": 'Send feedback'},
        'feedback.intro': {
            "tr": 'Bir şey yanlış mı, eksik mi, daha iyi olabilir mi? Kurulum yöneticisine iletilir.',
            "en": 'Something wrong, missing or could be better? This is saved for the deployment operator.',
        },
        'feedback.category_label': {"tr": 'Ne hakkında?', "en": 'What is it about?'},
        'feedback.category.bug': {"tr": 'Hata', "en": 'Bug'},
        'feedback.category.wrong_result': {"tr": 'Yanlış sonuç', "en": 'Wrong result'},
        'feedback.category.missing_feature': {"tr": 'Eksik özellik', "en": 'Missing feature'},
        'feedback.category.suggestion': {"tr": 'Öneri', "en": 'Suggestion'},
        'feedback.category.other': {"tr": 'Diğer', "en": 'Other'},
        'feedback.message_label': {"tr": 'Ne oldu?', "en": 'What happened?'},
        'feedback.message_placeholder': {
            "tr": 'Ne yaptın, ne bekliyordun, ne oldu? Yanlış sonuçsa hangi dosya ve hangi tepe/faz olduğunu yaz.',
            "en": 'What did you do, what did you expect, what happened? For a wrong result, name the file and the peak or phase.',
        },
        'feedback.attach_label': {"tr": 'Ekran görüntüsü (isteğe bağlı)', "en": 'Screenshots (optional)'},
        'feedback.attach_drop': {
            "tr": 'Görsel seç ya da buraya sürükle; panodan Ctrl+V ile de yapıştırabilirsin.',
            "en": 'Choose or drop images here, or paste one with Ctrl+V.',
        },
        'feedback.attach_limits': {
            "tr": 'PNG, JPEG veya WebP; en fazla {count} görsel, her biri {size} MB altında.',
            "en": 'PNG, JPEG or WebP; up to {count} images, each under {size} MB.',
        },
        'feedback.attach_remove': {"tr": 'Kaldır', "en": 'Remove'},
        'feedback.context_label': {
            "tr": 'Çalışma alanı bilgilerini ekle (aktif dosya adı, son sonuç özeti ve son işlemler; ölçüm verisi gönderilmez)',
            "en": 'Include my workspace details (active file name, latest result summary and recent steps; no measured data)',
        },
        'feedback.privacy_note': {
            "tr": 'Hesap e-postan, bulunduğun sayfa, uygulama sürümü ve dil bilgisiyle birlikte kaydedilir.',
            "en": 'Saved with your account email, the page you are on, the app version and language.',
        },
        'feedback.cancel': {"tr": 'Kapat', "en": 'Close'},
        'feedback.submit': {"tr": 'Gönder', "en": 'Send'},
        'feedback.sent': {
            "tr": 'Teşekkürler, geri bildirimin kaydedildi.',
            "en": 'Thanks, your feedback has been recorded.',
        },
        'feedback.error.category': {"tr": 'Bir kategori seç.', "en": 'Pick a category.'},
        'feedback.error.message_empty': {"tr": 'Kısaca ne olduğunu yaz.', "en": 'Describe the problem or idea in a few words.'},
        'feedback.error.message_too_long': {
            "tr": 'Mesaj {max} karakteri geçmesin.',
            "en": 'Keep the message under {max} characters.',
        },
        'feedback.error.too_many_images': {"tr": 'En fazla {count} görsel ekleyebilirsin.', "en": 'You can attach at most {count} images.'},
        'feedback.error.image_type': {"tr": 'Yalnızca PNG, JPEG ve WebP görseller eklenebilir.', "en": 'Only PNG, JPEG and WebP images can be attached.'},
        'feedback.error.image_too_large': {"tr": 'Her görsel {size} MB altında olmalı.', "en": 'Each image must be under {size} MB.'},
        'feedback.error.images_too_large': {"tr": 'Görsellerin toplamı {size} MB altında olmalı.', "en": 'Images together must be under {size} MB.'},
        'feedback.error.rate_limited': {
            "tr": 'Kısa sürede çok fazla bildirim gönderdin, biraz sonra tekrar dene.',
            "en": 'Too many reports in a short time. Please try again a little later.',
        },
        'feedback.error.send_failed': {
            "tr": 'Gönderilemedi, tekrar dene. Sorun sürerse GitHub üzerinden issue açabilirsin.',
            "en": 'Could not send it. Please try again, or open an issue on GitHub.',
        },
    }
)
