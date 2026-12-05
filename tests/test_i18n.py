"""Regression coverage for bilingual UI helpers."""

from utils import i18n


def test_tx_returns_turkish_when_language_is_tr(monkeypatch):
    monkeypatch.setattr(i18n, "get_language", lambda: "tr")

    assert i18n.tx("Merhaba {name}", "Hello {name}", name="Dunya") == "Merhaba Dunya"


