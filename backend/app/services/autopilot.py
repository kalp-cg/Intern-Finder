"""Runs the day by itself: search early, tell me the plan, then send emails one at a time with a gap between them."""

import logging
import threading
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.models import Draft, Event, Job, Setting
from app.services import mailer, search
from app.sources.devsunite import BULK_FLAG

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
SEARCH_AT = time(6, 0)
PLAN_AT = time(9, 0)
SEND_FROM, SEND_UNTIL = time(10, 0), time(18, 0)
SEND_DAYS = range(5)  # Monday to Friday
GAP = timedelta(minutes=20)
MIN_SCORE = 50
MAX_SEARCH_TRIES = 3
KEY = "autopilot"


def get_state(session: Session) -> dict:
    saved = session.get(Setting, KEY)
    return {"paused": False, "last_try": None, "plan_date": None, "search_tries": {}} | (saved.value if saved else {})


def set_state(session: Session, **changes) -> None:
    session.merge(Setting(key=KEY, value=get_state(session) | changes))
    session.commit()


def queue(session: Session) -> list[Job]:
    """Emails that may go out, best first. One per address and one per company, ever."""
    sent = session.execute(select(func.lower(Draft.to_email), func.lower(Job.company_name)).join(Job.draft)
                           .where(Draft.sent_at.isnot(None))).all()
    emails, companies = {e for e, _ in sent}, {c for _, c in sent}
    ready = []
    jobs = session.scalars(select(Job).join(Job.draft).where(
        Job.status.in_(("drafted", "approved")), Draft.sent_at.is_(None), Draft.to_email.isnot(None)))
    # My own approvals first, then the highest score.
    for job in sorted(jobs, key=lambda j: (j.status != "approved", -(j.score.score if j.score else 0), j.id)):
        by_me = job.status == "approved"
        if not by_me and (job.draft.todo or BULK_FLAG in job.flags or not job.score or job.score.score < MIN_SCORE):
            continue
        email, company = job.draft.to_email.lower(), job.company_name.lower()
        if email in emails or company in companies:
            continue
        emails.add(email)
        companies.add(company)
        ready.append(job)
    return ready


def send_next(session: Session) -> bool:
    jobs = queue(session)
    if not jobs:
        return False
    job = jobs[0]
    was = job.status
    if was != "approved":
        job.status = "approved"
        session.add(Event(job_id=job.id, text="Approved by autopilot"))
        session.commit()
    try:
        mailer.send_approved(session, job.id)
    except mailer.SetupError:
        # Not this email's fault (login, connection, limit), so it stays in the queue.
        job.status = was
        session.commit()
        raise
    except mailer.MailError as e:
        job.status = "drafted"
        job.draft.todo = [*job.draft.todo, f"Automatic sending failed: {e}"]
        session.commit()
        raise
    return True


def plan_text(session: Session) -> str:
    ready = queue(session)[:mailer.DAILY_LIMIT]
    lines = [f"Good morning. JobPilot will send {len(ready)} emails today, from {SEND_FROM:%H:%M}, one every "
             f"{GAP.seconds // 60} minutes.", "To stop one, open JobPilot and press Skip. To stop all, press Pause in Settings.", ""]
    lines += [f"{i}. {j.company_name}: {j.title} -> {j.draft.to_email}" for i, j in enumerate(ready, 1)]
    names = {j.id for j in ready}
    by_hand = [j for j in session.scalars(select(Job).join(Job.score).where(Job.status == "drafted").order_by(Job.id.desc()))
               if j.id not in names and j.score.score >= MIN_SCORE]
    if by_hand:
        lines += ["", "Apply to these yourself (no hiring email, or the post asks for something only you can add):"]
        lines += [f"- {j.company_name}: {j.title} {j.url or ''}" for j in by_hand[:20]]
    return "\n".join(lines)


def tick(session: Session, now: datetime) -> None:
    """One look at the clock. Called every minute; each step remembers that it is done, so restarts are safe."""
    local = now.astimezone(IST)
    clock, today = local.time(), local.date()
    if clock >= SEARCH_AT:
        last = session.get(Setting, "search")
        old = not last or datetime.fromisoformat(last.value["started_at"]).astimezone(IST) < datetime.combine(today, SEARCH_AT, IST)
        # A restart can cut a search short. Then run it again, but not forever.
        cut_short = not old and not last.value.get("finished_at") and not search.is_running(session)
        tries = get_state(session)["search_tries"]
        tries = tries.get(today.isoformat(), 0)
        if (old or cut_short) and tries < MAX_SEARCH_TRIES:
            set_state(session, search_tries={today.isoformat(): tries + 1})
            search.run(force=True)
            session.expire_all()
            return
    if local.weekday() not in SEND_DAYS or get_settings().dry_run:
        return
    state = get_state(session)
    if state["paused"]:
        return
    if clock >= PLAN_AT and state["plan_date"] != today.isoformat():
        if clock < SEND_UNTIL:
            mailer.send_note(f"JobPilot plan for {today:%d %B}", plan_text(session))
        set_state(session, plan_date=today.isoformat(), plan_at=now.isoformat())
        return
    if not SEND_FROM <= clock < SEND_UNTIL or mailer.sent_today(session) >= mailer.DAILY_LIMIT:
        return
    # Always leave me an hour after the plan email, and the gap after the last try.
    waits = [datetime.fromisoformat(state["plan_at"]) + timedelta(hours=1)]
    if state["last_try"]:
        waits.append(datetime.fromisoformat(state["last_try"]) + GAP)
    if now >= max(waits) and queue(session):
        set_state(session, last_try=now.isoformat())
        send_next(session)


def _loop(stop: threading.Event) -> None:
    while not stop.wait(60):
        try:
            with Session(get_engine()) as session:
                tick(session, datetime.now(UTC))
        except mailer.MailError as e:
            log.warning("autopilot: %s", e)
        except Exception:
            log.exception("autopilot step failed")


def start() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop,), name="autopilot", daemon=True).start()
    return stop
