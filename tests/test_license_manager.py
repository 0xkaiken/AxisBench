from datetime import UTC, datetime, timedelta

from utils.license_manager import (
    APP_VERSION,
    activate_license_key,
    create_signed_license,
    encode_license_key,
    license_allows_write,
    load_license_state,
    start_trial,
)


def test_activate_license_key_persists_and_loads(tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))

    payload = create_signed_license(
        customer_name="Ada Lovelace",
        company_name="Acme Lab",
        sku="PROFESSIONAL",
        seat_count=1,
        issued_at=datetime(2026, 3, 7, tzinfo=UTC),
        expires_at=datetime(2027, 3, 7, tzinfo=UTC),
        allowed_major_version=2,
    )
    key = encode_license_key(payload)

    state = activate_license_key(key, app_version=APP_VERSION)
    loaded = load_license_state(app_version=APP_VERSION)

    assert state["status"] == "activated"
    assert loaded["status"] == "activated"
    assert loaded["license"]["company_name"] == "Acme Lab"
    assert loaded["license"]["customer_name"] == "Ada Lovelace"


def test_expired_trial_still_allows_write_in_open_source_build(tmp_path, monkeypatch):
    from utils.license_manager import commercial_mode_enabled, license_is_read_only

    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    monkeypatch.setenv("MATERIALSCOPE_COMMERCIAL_MODE", "1")

    start_at = datetime(2026, 3, 7, tzinfo=UTC)
    start_trial(app_version=APP_VERSION, now=start_at)

    expired = load_license_state(
        app_version=APP_VERSION,
        now=start_at + timedelta(days=15),
    )

    assert commercial_mode_enabled() is False
    assert license_allows_write(expired) is True
    assert license_is_read_only(expired) is False


def test_open_source_build_is_fully_writable_even_if_commercial_env_set(tmp_path, monkeypatch):
    from utils.license_manager import commercial_mode_enabled, license_is_read_only

    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    monkeypatch.setenv("MATERIALSCOPE_COMMERCIAL_MODE", "1")

    state = load_license_state(app_version=APP_VERSION)

    assert commercial_mode_enabled() is False
    assert state["status"] == "development"
    assert license_allows_write(state) is True
    assert license_is_read_only(state) is False


def _professional_payload(**overrides):
    fields = {
        "customer_name": "Ada Lovelace",
        "company_name": "Acme Lab",
        "sku": "PROFESSIONAL",
        "seat_count": 1,
        "issued_at": datetime(2026, 3, 7, tzinfo=UTC),
        "expires_at": datetime(2027, 3, 7, tzinfo=UTC),
        "allowed_major_version": 2,
    }
    fields.update(overrides)
    return create_signed_license(**fields)


def _clear_secret_env(monkeypatch):
    monkeypatch.delenv("MATERIALSCOPE_LICENSE_SECRET", raising=False)
    monkeypatch.delenv("THERMOANALYZER_LICENSE_SECRET", raising=False)


def test_env_secret_sign_verify_roundtrip(monkeypatch):
    from utils.license_manager import validate_license_payload

    _clear_secret_env(monkeypatch)
    monkeypatch.setenv("MATERIALSCOPE_LICENSE_SECRET", "test-secret-a")
    state = validate_license_payload(_professional_payload())
    assert state["status"] == "activated"


def test_rotated_env_secret_invalidates_old_payload(monkeypatch):
    from utils.license_manager import validate_license_payload

    _clear_secret_env(monkeypatch)
    monkeypatch.setenv("MATERIALSCOPE_LICENSE_SECRET", "test-secret-a")
    payload = _professional_payload()
    monkeypatch.setenv("MATERIALSCOPE_LICENSE_SECRET", "test-secret-b")
    state = validate_license_payload(payload)
    assert state["status"] == "unlicensed"
    assert "signature is invalid" in state["message"]


def test_default_secret_roundtrip_preserved(monkeypatch):
    from utils.license_manager import validate_license_payload

    _clear_secret_env(monkeypatch)
    state = validate_license_payload(_professional_payload())
    assert state["status"] == "activated"


def test_explicit_secret_beats_env(monkeypatch):
    from utils.license_manager import validate_license_payload

    _clear_secret_env(monkeypatch)
    monkeypatch.setenv("MATERIALSCOPE_LICENSE_SECRET", "test-secret-a")
    payload = _professional_payload(secret="explicit-secret")
    assert validate_license_payload(payload, secret="explicit-secret")["status"] == "activated"
    assert validate_license_payload(payload)["status"] == "unlicensed"
