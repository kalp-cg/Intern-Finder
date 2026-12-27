"""Sends approved emails from my Gmail: https://support.google.com/a/answer/176600"""

import base64
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import ROOT, get_profile, get_settings
from app.db import get_engine
from app.models import Draft, Event, Job, Setting

RESUME = ROOT / "config/resume.pdf"
RESUME_SECRET = Path("/etc/secrets/resume.b64")  # on Render, so the resume is never in the public repo
RESUME_KEY = "resume"
DAILY_LIMIT = 10
LOCK_ID = 7_201_002


class MailError(Exception):
    """Something the user should read, in plain words. The email was not sent."""


class SetupError(MailError):
    """Nothing wrong with this email. Sending itself is not possible right now."""


class MaybeSent(MailError):
    """The connection broke while sending, so nobody knows if it arrived."""


def _resume() -> bytes:
    if RESUME_SECRET.exists():
        return base64.b64decode(RESUME_SECRET.read_text())
    if RESUME.exists():
        return RESUME.read_bytes()
    with Session(get_engine()) as session:
        if saved := session.get(Setting, RESUME_KEY):
            return base64.b64decode(saved.value["pdf"])
    raise SetupError("The resume file is missing")


def build(draft: Draft, to: str, subject: str) -> EmailMessage:
    user = get_settings().smtp_user
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = formataddr((get_profile()["name"], user)), to, subject
    msg["Message-ID"] = make_msgid(domain=user.split("@")[-1])
    msg.set_content(draft.body)
    if draft.attach_resume:
        name = get_profile()["name"].replace(" ", "_") + "_Resume.pdf"
        msg.add_attachment(_resume(), maintype="application", subtype="pdf", filename=name)
    return msg


def deliver(msg: EmailMessage) -> None:
    s = get_settings()
    if not s.smtp_user or not s.smtp_password:
        raise SetupError("Add SMTP_USER and SMTP_PASSWORD to .env first")
    try:
        smtp = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30)
    except OSError as e:
        raise SetupError("Could not connect to Gmail") from e
    try:
        smtp.login(s.smtp_user, s.smtp_password.replace(" ", ""))
    except (smtplib.SMTPException, OSError) as e:
        smtp.close()
        raise SetupError("Gmail refused the login. Check SMTP_PASSWORD") from e
    try:
        smtp.send_message(msg)
    except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused) as e:
        raise MailError("Gmail refused this email") from e
    except (smtplib.SMTPException, OSError) as e:
        raise MaybeSent("The connection broke while sending. Look in your Gmail Sent folder") from e
    finally:
        smtp.close()


def send_note(subject: str, text: str) -> None:
    """A plain message from JobPilot to me."""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = get_settings().smtp_user, get_settings().allowed_email, subject
    msg.set_content(text)
    deliver(msg)


def sent_today(session: Session) -> int:
    return session.scalar(select(func.count()).where(Draft.sent_at > datetime.now(UTC) - timedelta(days=1)))


def send_test(session: Session, job: Job) -> None:
    """The same email and attachment, but only to me."""
    deliver(build(job.draft, get_settings().smtp_user, f"[Test] {job.draft.subject}"))
    session.add(Event(job_id=job.id, text="Test email sent to you"))
    session.commit()


def send_approved(session: Session, job_id: int) -> None:
    if get_settings().dry_run:
        raise SetupError("Dry run is on. Set DRY_RUN=false in .env and restart to send for real")
    # One send at a time, so a double click or two tabs cannot send twice or pass the limit.
    session.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": LOCK_ID})
    job = session.get(Job, job_id, populate_existing=True)
    draft = session.get(Draft, job_id, populate_existing=True)
    if draft and draft.sent_at:
        raise MailError("This job was already emailed")
    if not draft or job.status != "approved" or not draft.to_email:
        raise MailError("Approve this email first")
    if sent_today(session) >= DAILY_LIMIT:
        raise SetupError(f"Daily limit reached: {DAILY_LIMIT} emails in 24 hours. Try again later")
    msg = build(draft, draft.to_email, draft.subject)
    # Marked before sending: if we crash halfway, the worst case is one unsent email, never two sent.
    draft.sent_at, draft.message_id = datetime.now(UTC), msg["Message-ID"]
    session.commit()
    try:
        deliver(msg)
    except MaybeSent as e:
        session.add(Event(job_id=job_id, text=str(e)))
        session.commit()
        raise
    except MailError:
        draft.sent_at = draft.message_id = None
        session.commit()
        raise
    job.status, job.applied_via = "sent", "email"
    session.add(Event(job_id=job_id, text=f"Email sent to {draft.to_email}"))
    session.commit()
