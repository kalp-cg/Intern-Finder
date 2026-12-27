import smtplib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.models import Draft, Job
from app.services import mailer
from app.services.search import save_job


@pytest.fixture
def outbox(monkeypatch, tmp_path):
    """A fake Gmail. Put an exception in outbox.fail to break sending."""
    class Box(list):
        fail = login_fail = None
    box = Box()

    class Fake:
        def __init__(self, *a, **kw): ...
        def close(self): ...

        def login(self, *a):
            if box.login_fail:
                raise box.login_fail

        def send_message(self, msg):
            if box.fail:
                raise box.fail
            box.append(msg)
    monkeypatch.setattr(smtplib, "SMTP_SSL", Fake)
    pdf = tmp_path / "resume.pdf"
    pdf.write_bytes(b"%PDF-1")
    monkeypatch.setattr(mailer, "RESUME", pdf)
    return box


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr(get_settings(), "dry_run", False)


def add(db, make_raw, n=1, status="approved", **kw):
    jobs = []
    for i in range(n):
        job, _ = save_job(db, make_raw(external_id=str(i), title=f"Backend Intern {i}"))
        job.status = status
        db.add(Draft(job_id=job.id, **{"to_email": "jobs@acme.com", "subject": "Hi", "body": "Text", "todo": [], "model": "m"} | kw))
        jobs.append(job)
    db.commit()
    return jobs


def test_dry_run_never_sends(client, db, make_raw, outbox):
    [job] = add(db, make_raw)
    r = client.post(f"/api/jobs/{job.id}/send")
    assert r.status_code == 409 and "Dry run" in r.json()["detail"] and outbox == []


def test_test_email_goes_only_to_me(client, db, make_raw, outbox):
    [job] = add(db, make_raw, status="drafted")
    assert client.post(f"/api/jobs/{job.id}/send?test=true").json()["status"] == "drafted"
    assert [m["To"] for m in outbox] == ["me@gmail.com"] and outbox[0]["Subject"] == "[Test] Hi"
    assert db.get(Draft, job.id).sent_at is None


def test_sends_once_with_resume(client, db, make_raw, outbox, live):
    [job] = add(db, make_raw)
    done = client.post(f"/api/jobs/{job.id}/send").json()
    assert done["status"] == "sent" and done["applied_via"] == "email" and outbox[0]["To"] == "jobs@acme.com"
    assert [a.get_content() for a in outbox[0].iter_attachments()] == [b"%PDF-1"]
    # Even after moving it back by hand, the same job is not emailed again.
    client.patch(f"/api/jobs/{job.id}", json={"status": "found"})
    assert client.post(f"/api/jobs/{job.id}/send").status_code == 409
    assert client.post(f"/api/jobs/{job.id}/draft").status_code == 409 and len(outbox) == 1


def test_resume_can_be_left_out(client, db, make_raw, outbox, live):
    [job] = add(db, make_raw, attach_resume=False)
    client.post(f"/api/jobs/{job.id}/send")
    assert list(outbox[0].iter_attachments()) == []


def test_only_approved_emails_are_sent(client, db, make_raw, outbox, live):
    [job] = add(db, make_raw, status="drafted")
    assert client.post(f"/api/jobs/{job.id}/send").status_code == 409 and outbox == []


def test_two_clicks_send_one_email(db, make_raw, outbox, live):
    [job] = add(db, make_raw)
    job_id = job.id
    db.rollback()

    def go(_):
        with Session(get_engine()) as s:
            try:
                mailer.send_approved(s, job_id)
            except mailer.MailError:
                pass
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(go, range(4)))
    assert len(outbox) == 1


def test_daily_limit(client, db, make_raw, outbox, live):
    jobs = add(db, make_raw, n=mailer.DAILY_LIMIT + 1)
    for j in jobs[1:]:
        db.get(Draft, j.id).sent_at = datetime.now(UTC)
    db.commit()
    r = client.post(f"/api/jobs/{jobs[0].id}/send")
    assert "Daily limit" in r.json()["detail"] and outbox == []


@pytest.mark.parametrize("error,can_retry", [
    (smtplib.SMTPDataError(550, b"no"), True), (smtplib.SMTPServerDisconnected("gone"), False), (TimeoutError(), False)])
def test_failed_send(client, db, make_raw, outbox, live, error, can_retry):
    [job] = add(db, make_raw)
    outbox.fail = error
    assert client.post(f"/api/jobs/{job.id}/send").status_code in (409, 502)
    db.expire_all()
    assert db.get(Job, job.id).status == "approved" and (db.get(Draft, job.id).sent_at is None) is can_retry


def test_wrong_password_can_be_retried(client, db, make_raw, outbox, live):
    [job] = add(db, make_raw)
    outbox.login_fail = smtplib.SMTPAuthenticationError(535, b"bad")
    assert "SMTP_PASSWORD" in client.post(f"/api/jobs/{job.id}/send").json()["detail"]
    db.expire_all()
    assert db.get(Draft, job.id).sent_at is None


def test_sending_needs_login(anon):
    assert anon.post("/api/jobs/1/send").status_code == 401
