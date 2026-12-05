"""In-app feedback: bug reports, wrong results, missing features, suggestions.

A user picks a category, writes what happened and may attach a few
screenshots. Every submission is stored before anything else happens, then
emailed to the team inbox through Microsoft Graph (``backend.mailer``). The
email is best effort: a failed or unconfigured send leaves the row
``pending``/``failed`` and ``python -m backend.feedback retry`` sends it later,
so a report is never lost to a mail outage.

The server attaches who sent it, from which page, the app version, UI
language and time. Workspace details (active dataset and latest result
summaries, recent history; never the measured data) are added only when the
user ticks the context box.

Rows live in ``feedback`` and ``feedback_attachments`` inside the user
registry database (``materialscope_users.db``). Inspect them with::

    python -m backend.feedback stats
    python -m backend.feedback list --limit 20
    python -m backend.feedback show <feedback_id> --out ./feedback-files
    python -m backend.feedback retry
"""

from __future__ import annotations

import argparse
import base64
import binascii
import io
import json
import logging
import os
import re
import sqlite3
import sys
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from backend.mailer import MAIL_ATTACHMENT_BUDGET, GraphMailer, MailAttachment, default_mailer
from utils.license_manager import get_storage_dir

logger = logging.getLogger(__name__)

FEEDBACK_DB_FILE = "materialscope_users.db"

# Stored codes; labels live in utils.i18n under ``feedback.category.<code>``.
# Append new codes, never rename old ones.
FEEDBACK_CATEGORIES: tuple[str, ...] = ("bug", "wrong_result", "missing_feature", "suggestion", "other")
CATEGORY_MAIL_LABELS: dict[str, str] = {
    "bug": "Bug",
    "wrong_result": "Wrong result",
    "missing_feature": "Missing feature",
    "suggestion": "Suggestion",
    "other": "Other",
}

MAX_MESSAGE_LENGTH = 5000
MAX_IMAGES = 5
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_IMAGE_BYTES = 15 * 1024 * 1024
# 40 MP covers an 8000x5000 phone photo. Past that the decode itself is the
# attack: a 5 MB PNG can describe a gigapixel canvas and expand to gigabytes
# of RGB in memory.
MAX_IMAGE_PIXELS = 40_000_000
MAX_CONTEXT_CHARS = 20_000

try:  # Pillow is optional at import time; it is imported lazily elsewhere.
    from PIL import Image as _PillowImage

    _PillowImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
except ImportError:  # pragma: no cover - Pillow ships with the runtime image
    pass

# (submissions, window) per user. Generous for a person, tight for a script.
RATE_LIMITS: tuple[tuple[int, timedelta], ...] = (
    (5, timedelta(minutes=10)),
    (20, timedelta(days=1)),
)

# Automatic retries stop after this many attempts; ``retry`` ignores it.
MAX_SEND_ATTEMPTS = 5
# A row stuck in ``sending`` this long (worker died mid-send) can be claimed again.
SEND_CLAIM_TIMEOUT = timedelta(minutes=10)

_IMAGE_EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
_FILENAME_UNSAFE = re.compile(r"[^A-Za-z0-9._ -]+")


class FeedbackError(ValueError):
    """A submission the user can fix; ``code`` maps to ``feedback.error.<code>``."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class FeedbackRateLimited(Exception):
    """The user sent too many reports in a short time."""


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds")


# ----------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------


def sniff_image_type(data: bytes) -> str | None:
    """Content type from the file's magic bytes; the declared name is not trusted."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def decode_image_payload(payload: str) -> bytes:
    """Bytes of a base64 string or ``data:`` URL (what ``dcc.Upload`` and paste produce)."""
    text = str(payload or "")
    if text.startswith("data:"):
        text = text.split(",", 1)[1] if "," in text else ""
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise FeedbackError("image_type", "Attachment is not a valid image.") from exc


def _clean_filename(name: str, content_type: str, position: int) -> str:
    stem = Path(str(name or "").replace("\\", "/")).stem
    stem = _FILENAME_UNSAFE.sub("", stem).strip(" .")[:60] or f"screenshot-{position + 1}"
    return stem + _IMAGE_EXTENSIONS[content_type]


def image_pixel_count(data: bytes) -> int | None:
    """Pixels in an encoded image, or ``None`` when the header cannot be read.

    ``Image.open`` reads the header only, so this is cheap even for a large
    file. A decompression bomb reports ``MAX_IMAGE_PIXELS + 1`` instead of
    ``None`` so the caller rejects it rather than treating it as unknown.
    """
    try:
        from PIL import Image
    except ImportError:  # pragma: no cover - Pillow is a runtime dependency
        return None
    try:
        with Image.open(io.BytesIO(data)) as image:
            return int(image.width) * int(image.height)
    except Image.DecompressionBombError:
        return MAX_IMAGE_PIXELS + 1
    except Exception:
        return None


def prepare_images(images: list[tuple[str, bytes]]) -> list[MailAttachment]:
    """Check count, type and size of ``(filename, bytes)`` pairs; raise on the first problem."""
    if len(images) > MAX_IMAGES:
        raise FeedbackError("too_many_images", f"Attach at most {MAX_IMAGES} images.")
    prepared: list[MailAttachment] = []
    total = 0
    for position, (name, data) in enumerate(images):
        content_type = sniff_image_type(data)
        if content_type is None:
            raise FeedbackError("image_type", "Only PNG, JPEG and WebP images can be attached.")
        if len(data) > MAX_IMAGE_BYTES:
            raise FeedbackError("image_too_large", f"Each image must be under {MAX_IMAGE_BYTES // (1024 * 1024)} MB.")
        pixels = image_pixel_count(data)
        if pixels is not None and pixels > MAX_IMAGE_PIXELS:
            raise FeedbackError(
                "image_too_large",
                f"Each image must be at most {MAX_IMAGE_PIXELS // 1_000_000} megapixels.",
            )
        total += len(data)
        if total > MAX_TOTAL_IMAGE_BYTES:
            raise FeedbackError(
                "images_too_large", f"Images together must be under {MAX_TOTAL_IMAGE_BYTES // (1024 * 1024)} MB."
            )
        prepared.append(MailAttachment(_clean_filename(name, content_type, position), content_type, data))
    return prepared


def clean_message(value: str | None) -> str:
    message = str(value or "").strip()
    if not message:
        raise FeedbackError("message_empty", "Describe the problem or idea.")
    if len(message) > MAX_MESSAGE_LENGTH:
        raise FeedbackError("message_too_long", f"Keep the message under {MAX_MESSAGE_LENGTH} characters.")
    return message


def clean_category(value: str | None) -> str:
    category = str(value or "").strip()
    if category not in FEEDBACK_CATEGORIES:
        raise FeedbackError("category", f"category must be one of {list(FEEDBACK_CATEGORIES)}.")
    return category


def clean_page_path(value: str | None) -> str | None:
    path = str(value or "").strip()
    if not path.startswith("/"):
        return None
    return path[:200]


def feedback_recipients() -> list[str]:
    """Team inbox(es) from ``MATERIALSCOPE_FEEDBACK_TO`` (comma separated)."""
    raw = os.getenv("MATERIALSCOPE_FEEDBACK_TO", "")
    return [a.strip() for a in raw.split(",") if a.strip()]


# ----------------------------------------------------------------------
# Store
# ----------------------------------------------------------------------


class FeedbackStore:
    _lock = threading.Lock()

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            root = get_storage_dir()
            root.mkdir(parents=True, exist_ok=True)
            db_path = root / FEEDBACK_DB_FILE
        self._path = Path(db_path)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback (
                    feedback_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    email TEXT,
                    category TEXT NOT NULL,
                    message TEXT NOT NULL,
                    page_path TEXT,
                    app_version TEXT,
                    locale TEXT,
                    client_json TEXT,
                    context_json TEXT,
                    email_status TEXT NOT NULL DEFAULT 'pending',
                    email_attempts INTEGER NOT NULL DEFAULT 0,
                    email_error TEXT,
                    email_claimed_at TEXT,
                    emailed_at TEXT
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS feedback_user_created ON feedback (user_id, created_at)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback_attachments (
                    feedback_id TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    filename TEXT NOT NULL,
                    content_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    data BLOB NOT NULL,
                    PRIMARY KEY (feedback_id, position)
                )
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self._path))
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def submit(
        self,
        *,
        user_id: str,
        email: str | None,
        category: str,
        message: str,
        attachments: list[MailAttachment],
        page_path: str | None = None,
        app_version: str | None = None,
        locale: str | None = None,
        client: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> str:
        """Store one validated report and its images; raise ``FeedbackRateLimited`` when over the limit.

        The limit check and the insert share one lock and transaction, so
        concurrent submissions cannot slip past the cap together.
        """
        at = now or _now()
        feedback_id = uuid.uuid4().hex
        context_json = None
        if context:
            context_json = json.dumps(context, ensure_ascii=False, default=str)[:MAX_CONTEXT_CHARS]
        with self._lock, self._connect() as conn:
            for limit, window in RATE_LIMITS:
                (count,) = conn.execute(
                    "SELECT COUNT(*) FROM feedback WHERE user_id = ? AND created_at > ?",
                    (user_id, _iso(at - window)),
                ).fetchone()
                if count >= limit:
                    raise FeedbackRateLimited(user_id)
            conn.execute(
                "INSERT INTO feedback (feedback_id, created_at, user_id, email, category, message,"
                " page_path, app_version, locale, client_json, context_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    feedback_id,
                    _iso(at),
                    user_id,
                    email,
                    category,
                    message,
                    page_path,
                    app_version,
                    locale,
                    json.dumps(client, ensure_ascii=False) if client else None,
                    context_json,
                ),
            )
            conn.executemany(
                "INSERT INTO feedback_attachments (feedback_id, position, filename, content_type, size_bytes, data)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (feedback_id, i, a.filename, a.content_type, len(a.data), sqlite3.Binary(a.data))
                    for i, a in enumerate(attachments)
                ],
            )
        return feedback_id

    def get(self, feedback_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM feedback WHERE feedback_id = ?", (feedback_id,)).fetchone()
            if row is None:
                return None
            record = dict(row)
            record["attachments"] = [
                MailAttachment(a["filename"], a["content_type"], bytes(a["data"]))
                for a in conn.execute(
                    "SELECT filename, content_type, data FROM feedback_attachments"
                    " WHERE feedback_id = ? ORDER BY position",
                    (feedback_id,),
                ).fetchall()
            ]
        return record

    def claim(self, feedback_id: str, *, max_attempts: int | None = MAX_SEND_ATTEMPTS,
              now: datetime | None = None) -> bool:
        """Mark a row as being sent; False when it is sent, being sent elsewhere, or out of attempts."""
        at = now or _now()
        query = (
            "UPDATE feedback SET email_status = 'sending', email_claimed_at = ?,"
            " email_attempts = email_attempts + 1"
            " WHERE feedback_id = ? AND (email_status IN ('pending', 'failed')"
            " OR (email_status = 'sending' AND email_claimed_at < ?))"
        )
        params: list[Any] = [_iso(at), feedback_id, _iso(at - SEND_CLAIM_TIMEOUT)]
        if max_attempts is not None:
            query += " AND email_attempts < ?"
            params.append(max_attempts)
        with self._lock, self._connect() as conn:
            return conn.execute(query, params).rowcount == 1

    def mark_sent(self, feedback_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE feedback SET email_status = 'sent', emailed_at = ?, email_error = NULL"
                " WHERE feedback_id = ?",
                (_iso(_now()), feedback_id),
            )

    def mark_failed(self, feedback_id: str, error: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE feedback SET email_status = 'failed', email_error = ? WHERE feedback_id = ?",
                (str(error)[:500], feedback_id),
            )

    def unsent_ids(self) -> list[str]:
        with self._connect() as conn:
            return [
                r["feedback_id"]
                for r in conn.execute(
                    "SELECT feedback_id FROM feedback WHERE email_status != 'sent' ORDER BY created_at"
                ).fetchall()
            ]

    def rows(self, limit: int | None = None) -> list[dict[str, Any]]:
        query = (
            "SELECT f.feedback_id, f.created_at, f.user_id, f.email, f.category, f.page_path,"
            " f.app_version, f.locale, f.email_status, f.email_attempts, f.email_error,"
            " (SELECT COUNT(*) FROM feedback_attachments a WHERE a.feedback_id = f.feedback_id) AS images,"
            " f.message FROM feedback f ORDER BY f.created_at DESC"
        )
        with self._connect() as conn:
            if limit:
                return [dict(r) for r in conn.execute(query + " LIMIT ?", (limit,)).fetchall()]
            return [dict(r) for r in conn.execute(query).fetchall()]


# ----------------------------------------------------------------------
# Email
# ----------------------------------------------------------------------


def _shrink_for_mail(attachment: MailAttachment) -> MailAttachment | None:
    """A smaller JPEG of an image too big for the mail budget; ``None`` if it cannot be read."""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(attachment.data)) as image:
            image.thumbnail((1920, 1920))
            if image.mode in ("RGBA", "LA", "P"):
                rgba = image.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (255, 255, 255))
                flat.paste(rgba, mask=rgba.split()[-1])
            else:
                flat = image.convert("RGB")
            out = io.BytesIO()
            flat.save(out, "JPEG", quality=80, optimize=True)
    except Exception:
        logger.info("Could not shrink feedback image %s", attachment.filename, exc_info=True)
        return None
    return MailAttachment(Path(attachment.filename).stem + "-small.jpg", "image/jpeg", out.getvalue())


def mail_attachments(attachments: list[MailAttachment]) -> tuple[list[MailAttachment], list[str]]:
    """Images that fit the Graph size budget, shrinking big ones; plus the names left out."""
    fitted: list[MailAttachment] = []
    left_out: list[str] = []
    used = 0
    for attachment in attachments:
        candidate: MailAttachment | None = attachment
        if used + len(attachment.data) > MAIL_ATTACHMENT_BUDGET:
            candidate = _shrink_for_mail(attachment)
        if candidate is None or used + len(candidate.data) > MAIL_ATTACHMENT_BUDGET:
            left_out.append(attachment.filename)
            continue
        fitted.append(candidate)
        used += len(candidate.data)
    return fitted, left_out


def build_mail(record: dict[str, Any]) -> dict[str, Any]:
    """Subject, plain-text body, reply-to and attachments for one stored report."""
    category = CATEGORY_MAIL_LABELS.get(record["category"], record["category"])
    who = record.get("email") or record["user_id"]
    page = record.get("page_path") or "-"
    attachments, left_out = mail_attachments(record.get("attachments") or [])
    lines = [
        f"Category: {category}",
        f"From: {who} (user id {record['user_id']})",
        f"Page: {page}",
        f"App version: {record.get('app_version') or '-'}",
        f"UI language: {record.get('locale') or '-'}",
        f"Sent at: {record['created_at']} (UTC)",
        f"Feedback id: {record['feedback_id']}",
        "",
        record["message"],
        "",
    ]
    total_images = len(record.get("attachments") or [])
    if total_images:
        lines.append(f"Images: {total_images} stored, {len(attachments)} attached to this email.")
        if left_out:
            lines.append(
                "Too large for email: " + ", ".join(left_out)
                + f". Get them with: python -m backend.feedback show {record['feedback_id']} --out <dir>"
            )
        lines.append("")
    if record.get("client_json"):
        lines += ["Browser:", record["client_json"], ""]
    if record.get("context_json"):
        try:
            context = json.dumps(json.loads(record["context_json"]), indent=2, ensure_ascii=False)
        except ValueError:
            context = record["context_json"]
        lines += ["Workspace context (shared by the user):", context, ""]
    subject = f"[AxisBench feedback] {category} - {page} - {who}"
    return {
        "subject": subject[:200],
        "body_text": "\n".join(lines),
        "reply_to": record.get("email") or None,
        "attachments": attachments,
    }


def deliver(
    store: FeedbackStore,
    feedback_id: str,
    *,
    mailer: GraphMailer | None = None,
    recipients: list[str] | None = None,
    max_attempts: int | None = MAX_SEND_ATTEMPTS,
) -> str:
    """Email one stored report; returns its resulting ``email_status``.

    Never raises: with mail unconfigured the row stays ``pending``, a send
    error marks it ``failed`` with the reason, and either can be retried.
    """
    mailer = mailer or default_mailer()
    recipients = recipients if recipients is not None else feedback_recipients()
    if mailer is None or not recipients:
        return "pending"
    if not store.claim(feedback_id, max_attempts=max_attempts):
        record = store.get(feedback_id)
        return record["email_status"] if record else "missing"
    try:
        record = store.get(feedback_id)
        mail = build_mail(record)
        mailer.send(to=recipients, **mail)
    except Exception as exc:
        logger.warning("Feedback %s email failed: %s", feedback_id, exc)
        store.mark_failed(feedback_id, f"{type(exc).__name__}: {exc}")
        return "failed"
    store.mark_sent(feedback_id)
    return "sent"


def deliver_unsent(
    store: FeedbackStore,
    *,
    mailer: GraphMailer | None = None,
    recipients: list[str] | None = None,
    max_attempts: int | None = MAX_SEND_ATTEMPTS,
    limit: int | None = None,
) -> dict[str, int]:
    """Retry every report not yet emailed; counts per resulting status."""
    counts: dict[str, int] = {}
    for feedback_id in store.unsent_ids()[:limit]:
        status = deliver(store, feedback_id, mailer=mailer, recipients=recipients, max_attempts=max_attempts)
        counts[status] = counts.get(status, 0) + 1
    return counts


# ----------------------------------------------------------------------
# Admin CLI
# ----------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.feedback")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stats", help="Report counts per category and email status.")
    ls = sub.add_parser("list", help="Most recent reports.")
    ls.add_argument("--limit", type=int, default=20)
    show = sub.add_parser("show", help="One report in full; --out also writes its images.")
    show.add_argument("feedback_id")
    show.add_argument("--out", help="Directory to write the attached images into.")
    sub.add_parser("retry", help="Email every report not sent yet, ignoring the attempt cap.")
    args = parser.parse_args(argv)

    store = FeedbackStore()
    if args.cmd == "stats":
        rows = store.rows()
        print(f"Reports: {len(rows)}")
        for field in ("category", "email_status"):
            counts: dict[str, int] = {}
            for row in rows:
                counts[row[field]] = counts.get(row[field], 0) + 1
            print(f"\n{field}")
            for key, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
                print(f"  {key:<22} {n:>5}")
        return 0
    if args.cmd == "list":
        for row in store.rows(limit=args.limit):
            first_line = row["message"].splitlines()[0][:70] if row["message"] else ""
            print(
                f"{row['created_at']}  {row['feedback_id']}  {row['category']:<16} {row['email_status']:<8}"
                f" {row['images']} img  {row['email'] or row['user_id']}  {row['page_path'] or '-'}  {first_line}"
            )
        return 0
    if args.cmd == "show":
        record = store.get(args.feedback_id)
        if record is None:
            print(f"No feedback {args.feedback_id}", file=sys.stderr)
            return 1
        attachments = record.pop("attachments")
        for key, value in record.items():
            print(f"{key}: {value}")
        for attachment in attachments:
            print(f"image: {attachment.filename} ({attachment.content_type}, {len(attachment.data)} bytes)")
        if args.out:
            out = Path(args.out)
            out.mkdir(parents=True, exist_ok=True)
            for i, attachment in enumerate(attachments):
                (out / f"{i + 1}-{attachment.filename}").write_bytes(attachment.data)
            print(f"Wrote {len(attachments)} image(s) to {out}")
        return 0
    if default_mailer() is None or not feedback_recipients():
        print("Mail is not configured (MATERIALSCOPE_MAIL_* and MATERIALSCOPE_FEEDBACK_TO).", file=sys.stderr)
        return 1
    print(deliver_unsent(store, max_attempts=None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
