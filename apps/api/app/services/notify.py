"""Digest delivery.

In-app delivery is the default and always happens (the digest row is the
notification). Email is strictly opt-in: nothing is sent unless the user set
`EMAIL_ENABLED=true` plus SMTP creds in their own `.env`. When disabled (the
default), `maybe_email_digest` is a no-op that returns False.
"""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings
from app.models import Digest

logger = logging.getLogger(__name__)


def render_digest_text(digest: Digest) -> str:
    """Plain-text body for a digest — also handy for logs / previews."""
    lines = [digest.title, "=" * len(digest.title), ""]
    if not digest.items:
        lines.append("No new high-fit jobs this run.")
    for it in digest.items:
        fit = it.get("fit_score")
        head = f"[{fit}] " if fit is not None else ""
        lines.append(f"{head}{it.get('title', 'Untitled')} — {it.get('company') or 'N/A'}")
        if it.get("location"):
            lines.append(f"      {it['location']}")
        if it.get("reasons"):
            lines.append(f"      {it['reasons']}")
        if it.get("url"):
            lines.append(f"      {it['url']}")
        lines.append("")
    return "\n".join(lines)


def maybe_email_digest(digest: Digest) -> bool:
    """Send the digest by email iff the user opted in and SMTP is configured.

    Returns True if an email was actually sent. Never raises — a mail failure
    must not fail the digest run (the digest is already saved in-app)."""
    s = get_settings()
    if not s.email_enabled:
        return False
    if not (s.smtp_host and s.smtp_from and s.digest_email_to):
        logger.warning("email_enabled but SMTP not fully configured; skipping send")
        return False

    msg = EmailMessage()
    msg["Subject"] = digest.title
    msg["From"] = s.smtp_from
    msg["To"] = s.digest_email_to
    msg.set_content(render_digest_text(digest))

    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as server:
            server.starttls()
            if s.smtp_user:
                server.login(s.smtp_user, s.smtp_password)
            server.send_message(msg)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("digest email send failed: %s", exc)
        return False
