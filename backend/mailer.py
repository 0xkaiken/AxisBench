"""Outbound mail through Microsoft Graph ``sendMail``.

Optional mailer for self-hosted deployments on Microsoft 365. An Entra app
registration with the ``Mail.Send`` application permission sends as
``MATERIALSCOPE_MAIL_SENDER`` using the client-credentials flow.

Configuration, all required (mail is disabled while any is missing)::

    MATERIALSCOPE_MAIL_TENANT_ID      Entra tenant id
    MATERIALSCOPE_MAIL_CLIENT_ID      app registration (client) id
    MATERIALSCOPE_MAIL_CLIENT_SECRET  client secret value
    MATERIALSCOPE_MAIL_SENDER         mailbox to send as, e.g. noreply@example.com

Grant ``Mail.Send`` with an application access policy that limits the app to
the sender mailbox, otherwise it can send as every mailbox in the tenant.
"""

from __future__ import annotations

import base64
import os
import threading
import time
from dataclasses import dataclass

import httpx

GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"
LOGIN_BASE_URL = "https://login.microsoftonline.com"

# Graph rejects a sendMail request body over 4 MB, and attachments travel as
# base64 inside it (4/3 larger). Raw attachment bytes are kept under this so
# the JSON, body text included, stays below the limit.
MAIL_ATTACHMENT_BUDGET = 2_800_000

_TIMEOUT = 30.0


class MailError(RuntimeError):
    """Graph refused the token request or the message."""


@dataclass(frozen=True)
class MailAttachment:
    filename: str
    content_type: str
    data: bytes


@dataclass(frozen=True)
class GraphMailConfig:
    tenant_id: str
    client_id: str
    client_secret: str
    sender: str

    @classmethod
    def from_env(cls) -> GraphMailConfig | None:
        values = {
            "tenant_id": os.getenv("MATERIALSCOPE_MAIL_TENANT_ID", "").strip(),
            "client_id": os.getenv("MATERIALSCOPE_MAIL_CLIENT_ID", "").strip(),
            "client_secret": os.getenv("MATERIALSCOPE_MAIL_CLIENT_SECRET", "").strip(),
            "sender": os.getenv("MATERIALSCOPE_MAIL_SENDER", "").strip(),
        }
        if not all(values.values()):
            return None
        return cls(**values)


class GraphMailer:
    def __init__(self, config: GraphMailConfig, *, client: httpx.Client | None = None) -> None:
        self.config = config
        self._client = client or httpx.Client(timeout=_TIMEOUT)
        self._token: str | None = None
        self._token_expires = 0.0
        self._lock = threading.Lock()

    def _access_token(self) -> str:
        with self._lock:
            if self._token and time.monotonic() < self._token_expires:
                return self._token
            r = self._client.post(
                f"{LOGIN_BASE_URL}/{self.config.tenant_id}/oauth2/v2.0/token",
                data={
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                    "scope": "https://graph.microsoft.com/.default",
                    "grant_type": "client_credentials",
                },
            )
            if r.status_code != 200:
                raise MailError(f"token request failed: {r.status_code} {_error_text(r)}")
            body = r.json()
            self._token = str(body["access_token"])
            # Refresh a minute early so a token never expires mid-request.
            self._token_expires = time.monotonic() + max(0, int(body.get("expires_in", 3600)) - 60)
            return self._token

    def send(
        self,
        *,
        to: list[str],
        subject: str,
        body_text: str,
        reply_to: str | None = None,
        attachments: list[MailAttachment] | None = None,
    ) -> None:
        message: dict = {
            "subject": subject,
            "body": {"contentType": "Text", "content": body_text},
            "toRecipients": [{"emailAddress": {"address": a}} for a in to],
        }
        if reply_to:
            message["replyTo"] = [{"emailAddress": {"address": reply_to}}]
        if attachments:
            message["attachments"] = [
                {
                    "@odata.type": "#microsoft.graph.fileAttachment",
                    "name": a.filename,
                    "contentType": a.content_type,
                    "contentBytes": base64.b64encode(a.data).decode("ascii"),
                }
                for a in attachments
            ]
        r = self._client.post(
            f"{GRAPH_BASE_URL}/users/{self.config.sender}/sendMail",
            headers={"Authorization": f"Bearer {self._access_token()}"},
            json={"message": message, "saveToSentItems": False},
        )
        if r.status_code == 401:
            # A revoked or rotated secret: drop the cached token so the next
            # attempt asks again instead of reusing it until it expires.
            with self._lock:
                self._token = None
        if r.status_code != 202:
            raise MailError(f"sendMail failed: {r.status_code} {_error_text(r)}")


def _error_text(r: httpx.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return r.text[:300]
    err = body.get("error")
    if isinstance(err, dict):
        return f"{err.get('code', '')}: {err.get('message', '')}"[:300]
    return str(body.get("error_description") or err or body)[:300]


_MAILER: GraphMailer | None = None
_MAILER_LOCK = threading.Lock()


def default_mailer() -> GraphMailer | None:
    """The process mailer for the current env config; ``None`` when unconfigured.

    Kept per process so the access token is reused across messages, and
    rebuilt when the configuration changes (a rotated secret, tests).
    """
    global _MAILER
    config = GraphMailConfig.from_env()
    if config is None:
        return None
    with _MAILER_LOCK:
        if _MAILER is None or _MAILER.config != config:
            _MAILER = GraphMailer(config)
        return _MAILER
