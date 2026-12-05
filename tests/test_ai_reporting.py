"""Optional LLM call layer, usage ledger, and source-grounded report drafts.

The provider is always a fake here: no network, no spend.
"""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from backend.ai_credits import CreditLedger
from backend.ai_reporting import build_facts, validate_sentences
from backend.llm import LLMRefused, LLMResult, LLMUsage, cost_usd, estimate_max_cost_usd, set_llm_client_for_tests
from backend.principal import mint_principal_token, principal_for_identity
from dash_app.auth.config import AuthConfig
from dash_app.server import create_combined_app

SECRET = "ai-test-secret"
ALICE = principal_for_identity("mock", "alice", email="alice@example.test", name="Alice")
BOB = principal_for_identity("mock", "bob", email="bob@example.test", name="Bob")


def _as(principal) -> dict[str, str]:
    return {"X-MaterialScope-Principal": mint_principal_token(principal, SECRET)}


class FakeLLM:
    def __init__(self, sentences=None, refuse=False):
        self.calls: list[dict] = []
        self.sentences = sentences
        self.refuse = refuse

    def complete_json(self, *, system, user, schema, max_tokens):
        self.calls.append({"system": system, "user": user, "schema": schema, "max_tokens": max_tokens})
        usage = LLMUsage(input_tokens=2000, output_tokens=600)
        result = LLMResult(data={}, model="claude-opus-5", usage=usage, cost_usd=cost_usd("claude-opus-5", usage))
        if self.refuse:
            raise LLMRefused(result)
        sentences = self.sentences if self.sentences is not None else [
            {"text": "Two thermal events were detected.", "sources": ["S2"]},
            {"text": "The main exotherm peaks near 188 °C.", "sources": ["R1"]},
            {"text": "An invented reference supports this.", "sources": ["C99"]},
            {"text": "This sentence has no source.", "sources": []},
        ]
        result.data = {"sentences": sentences}
        return result


@pytest.fixture()
def fake_llm(monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_LLM_ENABLED", "1")
    fake = FakeLLM()
    set_llm_client_for_tests(fake)
    yield fake
    set_llm_client_for_tests(None)


@pytest.fixture()
def client() -> TestClient:
    config = AuthConfig(provider="mock", session_secret=SECRET, session_ttl_seconds=3600, cookie_secure=False)
    return TestClient(create_combined_app(auth_config=config))


def _result(client: TestClient, principal, thermal_dataset) -> tuple[str, str]:
    pid = client.post("/workspace/new", headers=_as(principal)).json()["project_id"]
    csv_bytes = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    key = client.post(
        "/dataset/import",
        headers=_as(principal),
        json={"project_id": pid, "file_name": "a.csv", "file_base64": base64.b64encode(csv_bytes).decode("ascii"),
              "data_type": "DSC", "metadata": dict(thermal_dataset.metadata or {})},
    ).json()["dataset"]["key"]
    run = client.post(
        "/analysis/run",
        headers=_as(principal),
        json={"project_id": pid, "dataset_key": key, "analysis_type": "DSC", "workflow_template_id": "dsc.general"},
    )
    assert run.status_code == 200, run.text
    return pid, run.json()["result_id"]


def _draft(client, principal, pid, rid, **body):
    return client.post(f"/workspace/{pid}/results/{rid}/ai-draft", headers=_as(principal), json=body or {})


# --- pure helpers ---------------------------------------------------------------


def test_cost_matches_published_opus_rates():
    usage = LLMUsage(input_tokens=1_000_000, output_tokens=100_000, cache_write_tokens=0, cache_read_tokens=0)
    assert cost_usd("claude-opus-5", usage) == pytest.approx(5.0 + 2.5)
    cached = LLMUsage(cache_write_tokens=1_000_000, cache_read_tokens=1_000_000)
    assert cost_usd("claude-opus-5", cached) == pytest.approx(5.0 * 1.25 + 5.0 * 0.10)
    # Unknown models are never under-charged.
    assert cost_usd("some-future-model", usage) >= cost_usd("claude-opus-5", usage)
    assert estimate_max_cost_usd("claude-opus-5", 30_000, 8000) == pytest.approx((10_000 * 5 + 8000 * 25) / 1e6)


def test_validate_sentences_drops_unsupported_claims():
    kept, dropped = validate_sentences(
        {"sentences": [
            {"text": "Supported.", "sources": ["R1"]},
            {"text": "Made up.", "sources": ["C9"]},
            {"text": "Unsourced.", "sources": []},
            {"text": "", "sources": ["R1"]},
        ]},
        {"R1", "S1"},
    )
    assert kept == [{"text": "Supported.", "sources": ["R1"]}]
    assert dropped == 3


def test_build_facts_covers_rows_validation_and_citations():
    record = {
        "analysis_type": "DSC",
        "summary": {"peak_count": 1, "sample_name": "PET", "sign_convention": {"x": 1}},
        "rows": [{"peak_type": "endotherm", "peak_temperature": 252.41234, "onset_temperature": 246.1}],
        "validation": {"status": "warn", "warnings": ["Heating rate missing."], "issues": []},
        "citations": [{"citation_id": "ref1", "title": "Melting of PET", "authors": ["A. Author"], "year": 2019,
                       "journal": "Polymer", "doi": "10.1000/xyz"}],
    }
    facts = {f["id"]: f["text"] for f in build_facts(record)}
    assert "peak temperature: 252.4" in facts["R1"]
    assert "Heating rate missing." in facts["V2"]
    assert "Melting of PET" in facts["C1"] and "10.1000/xyz" in facts["C1"]
    assert "sign convention" not in facts["S2"]  # nested structures are not facts


# --- feature toggle and spend cap -----------------------------------------------


def test_disabled_by_default_returns_503(client, thermal_dataset):
    pid, rid = _result(client, ALICE, thermal_dataset)
    resp = _draft(client, ALICE, pid, rid)
    assert resp.status_code == 503
    assert "not enabled" in resp.json()["detail"]


def test_draft_keeps_only_grounded_sentences_and_records_spend(client, thermal_dataset, fake_llm):
    pid, rid = _result(client, ALICE, thermal_dataset)
    resp = _draft(client, ALICE, pid, rid, language="tr")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [s["sources"] for s in body["sentences"]] == [["S2"], ["R1"]]
    assert body["dropped_unsupported"] == 2
    assert body["model"] == "claude-opus-5"

    expected = cost_usd("claude-opus-5", LLMUsage(input_tokens=2000, output_tokens=600))
    assert body["cost_usd"] == pytest.approx(expected)
    assert CreditLedger().spent_usd(ALICE.user_id) == pytest.approx(expected)

    call = fake_llm.calls[0]
    assert "Turkish" in call["user"] and "R1:" in call["user"]
    assert call["schema"]["required"] == ["sentences"]


def test_lab_members_record_usage_under_lab_bucket(client, thermal_dataset, fake_llm):
    lab = client.post("/lab", headers=_as(ALICE), json={"name": "Polymer Lab"}).json()
    client.post("/lab/members", headers=_as(ALICE), json={"email": "bob@example.test"})

    pid, rid = _result(client, BOB, thermal_dataset)
    resp = _draft(client, BOB, pid, rid)
    assert resp.status_code == 200, resp.text
    assert CreditLedger().spent_usd(lab["lab_id"]) > 0
    assert CreditLedger().spent_usd(BOB.user_id) == 0


def test_refusal_is_recorded_and_reported(client, thermal_dataset, fake_llm):
    fake_llm.refuse = True
    pid, rid = _result(client, ALICE, thermal_dataset)
    resp = _draft(client, ALICE, pid, rid)
    assert resp.status_code == 422
    assert CreditLedger().spent_usd(ALICE.user_id) > 0


def test_organisation_budget_cap_pauses_ai(client, thermal_dataset, fake_llm, monkeypatch):
    monkeypatch.setenv("MATERIALSCOPE_LLM_MONTHLY_BUDGET_USD", "0.01")
    pid, rid = _result(client, ALICE, thermal_dataset)
    resp = _draft(client, ALICE, pid, rid)
    assert resp.status_code == 503
    assert "paused" in resp.json()["detail"]
    assert fake_llm.calls == []


# --- the real client, with the SDK call stubbed (no network) -------------------


class _Usage:
    input_tokens = 1500
    output_tokens = 400
    cache_creation_input_tokens = 1200
    cache_read_input_tokens = 0


class _Text:
    type = "text"
    text = '{"sentences": [{"text": "Grounded.", "sources": ["R1"]}]}'


class _Response:
    model = "claude-opus-5-5"
    stop_reason = "end_turn"
    usage = _Usage()
    content = [_Text()]
    _request_id = "req_test"


def test_anthropic_client_request_shape_and_parsing(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-used")
    from backend.llm import AnthropicLLMClient

    client = AnthropicLLMClient()
    sent: dict = {}

    def fake_create(**kwargs):
        sent.update(kwargs)
        return _Response()

    monkeypatch.setattr(client._client.beta.messages, "create", fake_create)
    result = client.complete_json(system="rules", user="facts", schema={"type": "object"}, max_tokens=4000)

    assert sent["model"] == "claude-opus-5-5"
    assert sent["fallbacks"] == "default" and sent["betas"] == ["server-side-fallback-2026-07-01"]
    assert sent["output_config"]["format"] == {"type": "json_schema", "schema": {"type": "object"}}
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert result.data == {"sentences": [{"text": "Grounded.", "sources": ["R1"]}]}
    assert result.request_id == "req_test"
    assert result.cost_usd == pytest.approx((1500 * 4 + 1200 * 4 * 1.25 + 400 * 20) / 1e6)


def test_anthropic_client_raises_on_refusal(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-used")
    from backend.llm import AnthropicLLMClient

    client = AnthropicLLMClient()

    class _Refused(_Response):
        stop_reason = "refusal"

    monkeypatch.setattr(client._client.beta.messages, "create", lambda **_: _Refused())
    with pytest.raises(LLMRefused) as info:
        client.complete_json(system="s", user="u", schema={}, max_tokens=1024)
    assert info.value.args[0].cost_usd > 0
