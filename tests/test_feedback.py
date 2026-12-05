"""In-app feedback: ``POST /feedback``, its store, the Graph mailer and the form helpers.

Failure modes covered: a non-image or oversized file getting stored or
mailed; a spammer (or a stuck retry loop) bypassing the per-user limit; a
mail outage losing the report; one report being emailed twice; another
user's workspace leaking into a report's context; the Graph request being
malformed (wrong auth, attachments not base64, over the 4 MB cap).
"""

from __future__ import annotations

import base64
import io
import json
import random
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import feedback as fb
from backend.feedback import FeedbackRateLimited, FeedbackStore, deliver, deliver_unsent
from backend.mailer import GraphMailConfig, GraphMailer, MailAttachment, MailError
from backend.principal import mint_principal_token, principal_for_identity
from dash_app.auth.config import AuthConfig
from dash_app.server import create_combined_app

SECRET = "feedback-test-secret"
ALICE = principal_for_identity("mock", "alice", email="alice@example.test", name="Alice")
BOB = principal_for_identity("mock", "bob", email="bob@example.test", name="Bob")


def _as(principal) -> dict[str, str]:
    return {"X-MaterialScope-Principal": mint_principal_token(principal, SECRET)}


def _png(size=(40, 30), noise=False) -> bytes:
    if noise:
        image = Image.frombytes("RGB", size, random.Random(sum(size)).randbytes(size[0] * size[1] * 3))
    else:
        image = Image.new("RGBA", size, (200, 30, 30, 128))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def _data_url(data: bytes, mime: str = "image/png") -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


class FakeMailer:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.sent: list[dict] = []

    def send(self, **mail) -> None:
        if self.fail:
            raise self.fail
        self.sent.append(mail)


@pytest.fixture()
def mailer(monkeypatch) -> FakeMailer:
    fake = FakeMailer()
    monkeypatch.setattr("backend.feedback.default_mailer", lambda: fake)
    monkeypatch.setenv("MATERIALSCOPE_FEEDBACK_TO", "team@example.test")
    return fake


@pytest.fixture()
def client() -> TestClient:
    config = AuthConfig(provider="mock", session_secret=SECRET, session_ttl_seconds=3600, cookie_secure=False)
    return TestClient(create_combined_app(auth_config=config))


def _body(**overrides) -> dict:
    body = {"category": "wrong_result", "message": "Quartz reported for a calcite pattern.", "page_path": "/app/xrd",
            "locale": "tr"}
    body.update(overrides)
    return body


# ----------------------------------------------------------------------
# Route: validation
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"category": "praise"}, "category"),
        ({"message": "   "}, "message_empty"),
        ({"message": "x" * (fb.MAX_MESSAGE_LENGTH + 1)}, "message_too_long"),
        # A GIF renamed to .png: the bytes decide, not the name or the data: prefix.
        ({"images": [{"filename": "a.png", "content": _data_url(b"GIF89a" + b"\0" * 40)}]}, "image_type"),
        ({"images": [{"filename": "a.png", "content": "data:image/png;base64,@@@not-base64"}]}, "image_type"),
        ({"images": [{"filename": f"{i}.png", "content": _data_url(_png())} for i in range(fb.MAX_IMAGES + 1)]},
         "too_many_images"),
    ],
)
def test_invalid_reports_are_refused_and_not_stored(client, mailer, overrides, code):
    r = client.post("/feedback", headers=_as(ALICE), json=_body(**overrides))
    assert r.status_code == 400, r.text
    assert r.json()["detail"]["code"] == code
    assert FeedbackStore().rows() == []
    assert mailer.sent == []


def test_oversized_image_is_refused(client, mailer, monkeypatch):
    monkeypatch.setattr(fb, "MAX_IMAGE_BYTES", 1000)
    r = client.post("/feedback", headers=_as(ALICE),
                    json=_body(images=[{"filename": "big.png", "content": _data_url(_png(noise=True))}]))
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "image_too_large"


def test_feedback_needs_a_user_when_auth_is_on(client, mailer):
    assert client.post("/feedback", json=_body()).status_code in (401, 403)


# ----------------------------------------------------------------------
# Route: store first, then mail
# ----------------------------------------------------------------------


def test_report_is_stored_with_server_side_details_and_emailed(client, mailer):
    png = _png()
    r = client.post(
        "/feedback",
        headers=_as(ALICE),
        json=_body(images=[{"filename": "C:\\Users\\x\\shot<1>.PNG", "content": _data_url(png)}],
                   client={"user_agent": "UA", "viewport": "1280x800"}),
    )
    assert r.status_code == 200, r.text
    record = FeedbackStore().get(r.json()["feedback_id"])
    assert record["user_id"] == ALICE.user_id and record["email"] == "alice@example.test"
    assert record["page_path"] == "/app/xrd" and record["locale"] == "tr" and record["app_version"]
    assert record["context_json"] is None  # not opted in
    assert record["email_status"] == "sent" and record["email_attempts"] == 1
    assert record["attachments"] == [MailAttachment("shot1.png", "image/png", png)]

    (mail,) = mailer.sent
    assert mail["to"] == ["team@example.test"]
    assert mail["reply_to"] == "alice@example.test"
    assert "Wrong result" in mail["subject"] and "/app/xrd" in mail["subject"]
    assert "Quartz reported for a calcite pattern." in mail["body_text"]
    assert [a.data for a in mail["attachments"]] == [png]


def test_mail_failure_keeps_the_report_and_a_later_retry_sends_it(client, mailer):
    mailer.fail = MailError("sendMail failed: 503")
    r = client.post("/feedback", headers=_as(ALICE),
                    json=_body(images=[{"filename": "a.png", "content": _data_url(_png())}]))
    assert r.status_code == 200  # the user is not told about our mail outage
    feedback_id = r.json()["feedback_id"]
    record = FeedbackStore().get(feedback_id)
    assert record["email_status"] == "failed" and "503" in record["email_error"]
    assert len(record["attachments"]) == 1

    mailer.fail = None
    assert deliver_unsent(FeedbackStore()) == {"sent": 1}
    assert FeedbackStore().get(feedback_id)["email_status"] == "sent"
    assert len(mailer.sent) == 1


def test_without_mail_config_reports_are_stored_as_pending(client, monkeypatch):
    monkeypatch.delenv("MATERIALSCOPE_MAIL_TENANT_ID", raising=False)
    monkeypatch.delenv("MATERIALSCOPE_FEEDBACK_TO", raising=False)
    r = client.post("/feedback", headers=_as(ALICE), json=_body())
    assert r.status_code == 200
    assert FeedbackStore().get(r.json()["feedback_id"])["email_status"] == "pending"


def test_rate_limit_is_per_user(client, mailer):
    limit = fb.RATE_LIMITS[0][0]
    for _ in range(limit):
        assert client.post("/feedback", headers=_as(ALICE), json=_body()).status_code == 200
    blocked = client.post("/feedback", headers=_as(ALICE), json=_body())
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "rate_limited"
    assert client.post("/feedback", headers=_as(BOB), json=_body()).status_code == 200
    assert len(FeedbackStore().rows()) == limit + 1


def test_rate_limit_windows(tmp_path):
    store = FeedbackStore(tmp_path / "users.db")
    start = datetime(2026, 10, 22, 12, tzinfo=UTC)

    def submit(at):
        store.submit(user_id="u1", email=None, category="bug", message="m", attachments=[], now=at)

    short_limit, short_window = fb.RATE_LIMITS[0]
    for i in range(short_limit):
        submit(start + timedelta(seconds=i))
    with pytest.raises(FeedbackRateLimited):
        submit(start + timedelta(minutes=1))
    submit(start + short_window + timedelta(seconds=10))  # the short window has passed

    day_limit = fb.RATE_LIMITS[1][0]
    at = start + short_window
    while len(store.rows()) < day_limit:
        at += short_window + timedelta(seconds=10)
        submit(at)
    with pytest.raises(FeedbackRateLimited):
        submit(at + short_window + timedelta(seconds=10))


def test_context_is_added_only_on_opt_in_and_only_from_own_workspace(client, mailer, thermal_dataset):
    pid = client.post("/workspace/new", headers=_as(ALICE)).json()["project_id"]
    csv_bytes = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    imported = client.post(
        "/dataset/import",
        headers=_as(ALICE),
        json={"project_id": pid, "file_name": "calcite-run.csv", "data_type": "DSC",
              "file_base64": base64.b64encode(csv_bytes).decode("ascii"),
              "metadata": dict(thermal_dataset.metadata or {})},
    )
    assert imported.status_code == 200, imported.text

    own = client.post("/feedback", headers=_as(ALICE), json=_body(include_context=True, project_id=pid))
    context_json = FeedbackStore().get(own.json()["feedback_id"])["context_json"]
    context = json.loads(context_json)
    assert context["project_id"] == pid and context["dataset_count"] == 1
    assert context["active_dataset"]["display_name"] == "calcite-run.csv"
    # Summaries only: no measured values travel with the report.
    first_value = str(thermal_dataset.data.iloc[len(thermal_dataset.data) // 2, 1])
    assert first_value not in context_json

    foreign = client.post("/feedback", headers=_as(BOB), json=_body(include_context=True, project_id=pid))
    assert FeedbackStore().get(foreign.json()["feedback_id"])["context_json"] is None


# ----------------------------------------------------------------------
# Delivery
# ----------------------------------------------------------------------


def test_a_report_is_claimed_once(tmp_path):
    store = FeedbackStore(tmp_path / "users.db")
    feedback_id = store.submit(user_id="u1", email=None, category="bug", message="m", attachments=[])
    assert store.claim(feedback_id) is True
    assert store.claim(feedback_id) is False  # another worker is already sending it
    later = datetime.now(UTC) + fb.SEND_CLAIM_TIMEOUT + timedelta(minutes=1)
    assert store.claim(feedback_id, now=later) is True  # that worker died; take it over


def test_automatic_retries_stop_after_the_attempt_cap(tmp_path):
    store = FeedbackStore(tmp_path / "users.db")
    feedback_id = store.submit(user_id="u1", email=None, category="bug", message="m", attachments=[])
    broken = FakeMailer(fail=MailError("down"))
    for _ in range(fb.MAX_SEND_ATTEMPTS):
        assert deliver(store, feedback_id, mailer=broken, recipients=["t@example.test"]) == "failed"
    assert deliver(store, feedback_id, mailer=broken, recipients=["t@example.test"]) == "failed"
    assert store.get(feedback_id)["email_attempts"] == fb.MAX_SEND_ATTEMPTS
    # The manual ``retry`` command ignores the cap.
    ok = FakeMailer()
    assert deliver(store, feedback_id, mailer=ok, recipients=["t@example.test"], max_attempts=None) == "sent"


def test_images_over_the_mail_budget_are_shrunk_or_left_out(monkeypatch):
    first = MailAttachment("first.png", "image/png", _png((160, 160), noise=True))
    second = MailAttachment("second.png", "image/png", _png((160, 160), noise=True))
    shrunk = fb._shrink_for_mail(first)
    assert shrunk is not None and shrunk.content_type == "image/jpeg"
    assert shrunk.data.startswith(b"\xff\xd8\xff")
    monkeypatch.setattr(fb, "MAIL_ATTACHMENT_BUDGET", len(shrunk.data) + 100)

    attached, left_out = fb.mail_attachments([first, second])
    assert [a.filename for a in attached] == ["first-small.jpg"]
    assert left_out == ["second.png"]
    record = {"feedback_id": "f1", "user_id": "u1", "category": "bug", "message": "m",
              "created_at": "2026-10-22T12:00:00+00:00", "attachments": [first, second]}
    body = fb.build_mail(record)["body_text"]
    assert "2 stored, 1 attached" in body and "python -m backend.feedback show f1" in body


# ----------------------------------------------------------------------
# Graph mailer protocol
# ----------------------------------------------------------------------


def _graph_client(calls: list[httpx.Request], send_status: int = 202) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.host == "login.microsoftonline.com":
            return httpx.Response(200, json={"access_token": f"tok{len(calls)}", "expires_in": 3600})
        return httpx.Response(send_status, json={} if send_status == 202 else
                              {"error": {"code": "ErrorAccessDenied", "message": "no"}})

    return httpx.Client(transport=httpx.MockTransport(handler))


CONFIG = GraphMailConfig(tenant_id="tid", client_id="cid", client_secret="sec", sender="noreply@example.test")


def test_graph_mailer_sends_with_client_credentials_and_reuses_the_token():
    calls: list[httpx.Request] = []
    mailer = GraphMailer(CONFIG, client=_graph_client(calls))
    png = _png()
    mailer.send(to=["team@example.test"], subject="s", body_text="b", reply_to="alice@example.test",
                attachments=[MailAttachment("a.png", "image/png", png)])
    mailer.send(to=["team@example.test"], subject="s2", body_text="b2")

    token_call, send_call, second_send = calls
    assert str(token_call.url) == "https://login.microsoftonline.com/tid/oauth2/v2.0/token"
    form = dict(x.split("=", 1) for x in token_call.content.decode().split("&"))
    assert form["grant_type"] == "client_credentials" and form["client_id"] == "cid"
    assert str(send_call.url) == "https://graph.microsoft.com/v1.0/users/noreply@example.test/sendMail"
    assert send_call.headers["Authorization"] == "Bearer tok1"
    assert second_send.headers["Authorization"] == "Bearer tok1"
    payload = json.loads(send_call.content)
    assert payload["saveToSentItems"] is False
    message = payload["message"]
    assert message["toRecipients"] == [{"emailAddress": {"address": "team@example.test"}}]
    assert message["replyTo"] == [{"emailAddress": {"address": "alice@example.test"}}]
    (attachment,) = message["attachments"]
    assert attachment["@odata.type"] == "#microsoft.graph.fileAttachment"
    assert base64.b64decode(attachment["contentBytes"]) == png


def test_graph_mailer_raises_on_refusal_and_drops_a_rejected_token():
    calls: list[httpx.Request] = []
    mailer = GraphMailer(CONFIG, client=_graph_client(calls, send_status=401))
    with pytest.raises(MailError, match="ErrorAccessDenied"):
        mailer.send(to=["t@example.test"], subject="s", body_text="b")
    with pytest.raises(MailError):
        mailer.send(to=["t@example.test"], subject="s", body_text="b")
    assert sum(c.url.host == "login.microsoftonline.com" for c in calls) == 2


def test_mail_config_needs_every_variable(monkeypatch):
    for name in ("TENANT_ID", "CLIENT_ID", "CLIENT_SECRET", "SENDER"):
        monkeypatch.setenv(f"MATERIALSCOPE_MAIL_{name}", "x")
    assert GraphMailConfig.from_env() is not None
    monkeypatch.setenv("MATERIALSCOPE_MAIL_SENDER", " ")
    assert GraphMailConfig.from_env() is None


# ----------------------------------------------------------------------
# Form helpers (dash_app.components.feedback)
# ----------------------------------------------------------------------


def test_adding_a_bad_file_keeps_the_existing_attachments():
    from dash_app.components.feedback import merge_attachments

    current, error = merge_attachments([], [("a.png", _data_url(_png()))], "en")
    assert len(current) == 1 and error == ""
    after, error = merge_attachments(current, [("notes.txt", _data_url(b"hello", "text/plain"))], "tr")
    assert after == current
    assert error == "Yalnızca PNG, JPEG ve WebP görseller eklenebilir."
    full = [("x.png", _data_url(_png()))] * (fb.MAX_IMAGES - 1)
    current, _ = merge_attachments(current, full, "en")
    assert len(current) == fb.MAX_IMAGES
    after, error = merge_attachments(current, [("one-more.png", _data_url(_png()))], "en")
    assert after == current and str(fb.MAX_IMAGES) in error


def test_workspace_is_sent_only_when_the_box_is_ticked():
    from dash_app.components.feedback import build_feedback_payload

    common = dict(category="bug", message=" broken ", attachments=[], pathname="/app/ftir",
                  project_id="p1", locale="en", client=None)
    assert "project_id" not in build_feedback_payload(include_context=False, **common)
    ticked = build_feedback_payload(include_context=True, **common)
    assert ticked["project_id"] == "p1" and ticked["include_context"] is True
    assert ticked["message"] == "broken"
    with pytest.raises(fb.FeedbackError) as exc:
        build_feedback_payload(include_context=False, **{**common, "category": None})
    assert exc.value.code == "category"
