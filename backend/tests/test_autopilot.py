from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app import auth, daily
from app.config import get_settings
from app.models import Draft, Job, Score, Setting
from app.services import autopilot, mailer
from app.services.autopilot import IST
from app.services.search import save_job
from app.sources.devsunite import BULK_FLAG

MONDAY = datetime(2027, 1, 4, tzinfo=IST)


@pytest.fixture
def notes(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "send_note", lambda subject, text: sent.append(text))
    return sent


@pytest.fixture
def outbox(monkeypatch, notes):
    sent = []
    monkeypatch.setattr(mailer, "deliver", sent.append)
    monkeypatch.setattr(mailer, "_resume", lambda: b"%PDF")
    monkeypatch.setattr(get_settings(), "dry_run", False)
    return sent


def add(db, make_raw, n, email="", score=80, todo=(), flags=(), status="drafted", company=None):
    job, _ = save_job(db, make_raw(external_id=str(n), company_name=company or f"Company {n}", flags=list(flags)))
    job.status = status
    db.add(Score(job_id=job.id, score=score, reasons=[], missing_skills=[], model="m"))
    db.add(Draft(job_id=job.id, to_email=email or None, subject=f"S{n}", body="B", todo=list(todo), model="m"))
    db.commit()
    return job


def searched(db, at, finished=True):
    db.merge(Setting(key="search", value={"started_at": at.isoformat(), "finished_at": finished and at.isoformat()}))
    db.commit()


def run_day(db, start, minutes):
    for i in range(minutes):
        try:
            autopilot.tick(db, start + timedelta(minutes=i))
        except mailer.MailError:
            pass


def test_queue_rules(db, make_raw):
    add(db, make_raw, 1, "jobs@a.com", score=60)
    add(db, make_raw, 2, "jobs@b.com", score=90)
    add(db, make_raw, 3)  # no email
    add(db, make_raw, 4, "jobs@d.com", score=20)
    add(db, make_raw, 5, "jobs@e.com", todo=["Kaggle link"])
    add(db, make_raw, 6, "jobs@f.com", flags=[BULK_FLAG])
    add(db, make_raw, 7, "JOBS@b.com", score=70)  # same address
    add(db, make_raw, 8, "jobs@h.com", score=10, todo=["x"], flags=[BULK_FLAG], status="approved")  # I approved it
    assert [j.draft.to_email for j in autopilot.queue(db)] == ["jobs@h.com", "jobs@b.com", "jobs@a.com"]


def test_a_whole_day(db, make_raw, outbox, notes):
    for n in range(4):
        add(db, make_raw, n, f"jobs@c{n}.com", score=90 - n)
    searched(db, MONDAY.replace(hour=6))
    run_day(db, MONDAY.replace(hour=8, minute=50), 69)  # up to 09:58
    assert len(notes) == 1 and "4 emails" in notes[0] and outbox == []
    run_day(db, MONDAY.replace(hour=9, minute=59), 32)  # up to 10:30
    assert [m["To"] for m in outbox] == ["jobs@c0.com", "jobs@c1.com"]  # 10:00 and 10:20
    run_day(db, MONDAY.replace(hour=10, minute=31), 300)
    assert len(outbox) == 4 and len(notes) == 1
    assert set(db.scalars(select(Job.status))) == {"sent"}


def test_late_start_still_gives_me_an_hour(db, make_raw, outbox, notes):
    add(db, make_raw, 1, "jobs@a.com")
    searched(db, MONDAY.replace(hour=14))
    run_day(db, MONDAY.replace(hour=14), 60)
    assert len(notes) == 1 and outbox == []
    run_day(db, MONDAY.replace(hour=15), 5)
    assert len(outbox) == 1


@pytest.mark.parametrize("day,hour", [(5, 11), (6, 11), (0, 19), (0, 8)])
def test_never_sends_at_weekends_or_at_night(db, make_raw, outbox, day, hour):
    add(db, make_raw, 1, "jobs@a.com")
    start = MONDAY.replace(hour=hour) + timedelta(days=day)
    searched(db, start.replace(hour=6))
    run_day(db, start, 55)
    assert outbox == []


def test_pause_and_dry_run_stop_everything(client, db, make_raw, outbox, notes, monkeypatch):
    add(db, make_raw, 1, "jobs@a.com")
    searched(db, MONDAY.replace(hour=6))
    assert client.post("/api/autopilot", json={"paused": True}).status_code == 200
    run_day(db, MONDAY.replace(hour=9), 120)
    client.post("/api/autopilot", json={"paused": False})
    monkeypatch.setattr(get_settings(), "dry_run", True)
    db.expire_all()
    run_day(db, MONDAY.replace(hour=9), 120)
    assert outbox == [] and notes == []


def test_failed_email_is_not_tried_again(db, make_raw, outbox, monkeypatch):
    job = add(db, make_raw, 1, "jobs@a.com")
    searched(db, MONDAY.replace(hour=6))
    tries = []

    def refuse(msg):
        tries.append(1)
        raise mailer.MailError("Gmail refused this email")
    monkeypatch.setattr(mailer, "deliver", refuse)
    run_day(db, MONDAY.replace(hour=9), 300)
    assert len(tries) == 1 and job.status == "drafted" and "refused" in job.draft.todo[0]


def test_login_problem_keeps_the_email_in_the_queue(db, make_raw, outbox, monkeypatch):
    job = add(db, make_raw, 1, "jobs@a.com")

    def broken(msg):
        raise mailer.SetupError("Gmail refused the login")
    monkeypatch.setattr(mailer, "deliver", broken)
    with pytest.raises(mailer.SetupError):
        autopilot.send_next(db)
    assert job.status == "drafted" and job.draft.todo == [] and autopilot.queue(db) == [job]


def test_searches_once_a_day(db, monkeypatch):
    runs = []

    def fake(force):
        runs.append(1)
        searched(db, now)
    monkeypatch.setattr(autopilot.search, "run", fake)
    searched(db, MONDAY - timedelta(hours=5))
    for minutes in range(0, 24 * 60, 10):
        now = MONDAY + timedelta(minutes=minutes)
        autopilot.tick(db, now)
    assert len(runs) == 1


def test_search_cut_short_is_repeated_three_times_at_most(db, monkeypatch):
    runs = []
    monkeypatch.setattr(autopilot.search, "run", lambda force: runs.append(1) or searched(db, MONDAY.replace(hour=7), finished=False))
    searched(db, MONDAY.replace(hour=6), finished=False)
    for i in range(10):
        autopilot.tick(db, MONDAY.replace(hour=7, minute=i))
    assert len(runs) == 3


def test_login_link_goes_only_to_me(anon, notes, monkeypatch):
    monkeypatch.setattr(auth, "_last_link", float("-inf"))
    assert anon.post("/api/auth/email-link").headers["location"].endswith("sent=1")
    assert anon.post("/api/auth/email-link").status_code == 303 and len(notes) == 1  # a second click sends nothing
    link = notes[0].split("http://localhost:3000")[1].split()[0]
    assert anon.get(link).headers["location"] == "http://localhost:3000/"


def test_pause_needs_login(anon):
    assert anon.post("/api/autopilot", json={"paused": True}).status_code == 401


def test_daily_run_prints_no_private_details(db, make_raw, outbox, monkeypatch, capsys):
    add(db, make_raw, 1, "jobs@secret.com", company="SecretCo")

    def broken(*a):
        raise RuntimeError("SecretCo jobs@secret.com")
    monkeypatch.setattr(autopilot, "tick", broken)
    monkeypatch.setattr(daily.sys, "argv", ["daily"])
    monkeypatch.setattr(daily.logging, "disable", lambda level: None)
    assert daily.main() == 1
    out = "".join(capsys.readouterr())
    assert "RuntimeError" in out and "ecret" not in out


def test_resume_can_come_from_the_database(db, monkeypatch, tmp_path):
    monkeypatch.setattr(mailer, "RESUME", tmp_path / "none.pdf")
    with pytest.raises(mailer.SetupError):
        mailer._resume()
    db.add(Setting(key=mailer.RESUME_KEY, value={"pdf": "JVBERg=="}))
    db.commit()
    assert mailer._resume() == b"%PDF"
