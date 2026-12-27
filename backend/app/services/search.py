import hashlib
import logging
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import get_profile, read_companies
from app.db import get_engine
from app.llm.base import get_llm
from app.models import Company, Event, Job, Setting
from app.services import contacts
from app.services.drafts import draft_new_jobs
from app.services.filters import evaluate
from app.services.scoring import score_new_jobs
from app.sources import ashby, devsunite, greenhouse, hackernews, himalayas, lever, smartrecruiters
from app.sources.base import RawJob, SourceError, new_client

log = logging.getLogger(__name__)
SOURCES = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "hackernews": hackernews,
           "smartrecruiters": smartrecruiters, "devsunite": devsunite, "himalayas": himalayas}
MANY_COMPANIES = ("hackernews", "devsunite", "himalayas")  # one list with posts from many companies
WORKERS_PER_SITE = 2  # more is faster but does not fit in 512 MB
SEARCH_EVERY = timedelta(hours=6)
LOCK_ID = 7_201_001
OLD_POST = timedelta(days=120)


def dedupe_key(company: str, title: str, location: str) -> str:
    company = re.sub(r"\b(pvt|private|ltd|limited|inc|llc|technologies|corp)\b", "", company.lower())
    parts = [re.sub(r"[\W_]+", "", p.lower()) for p in (company, title, location)]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def save_job(session: Session, raw: RawJob, company: Company | None = None) -> tuple[Job, bool]:
    """Applies my rules and saves. Returns (job, is_new); a duplicate returns the job we already have."""
    name = company.name if company else raw.company_name
    verdict = evaluate(
        raw.title, raw.location, raw.description, min_stipend=get_profile()["min_stipend_inr"],
        remote=raw.remote, employment_type=raw.employment_type, stipend_text=raw.stipend_text)
    flags = raw.flags + verdict.flags
    if raw.posted_at and datetime.now(UTC) - raw.posted_at > OLD_POST:
        flags.append("Posted more than 4 months ago. It may be closed")
    key = dedupe_key(name, raw.title, raw.location)
    # The database decides what is a duplicate, so two runs at once cannot both insert.
    job_id = session.scalar(insert(Job).values(
        company_id=company.id if company else None, company_name=name, source=raw.source,
        external_id=raw.external_id, dedupe_key=key, url=raw.url, title=raw.title, location=raw.location,
        description=raw.description, role_type=verdict.role_type, stipend_text=verdict.stipend_text,
        stipend_inr=verdict.stipend_inr, flags=flags, status="found" if verdict.ok else "filtered",
        filter_reason=verdict.reason, website=raw.website, score_attempts=0, posted_at=raw.posted_at,
    ).on_conflict_do_nothing().returning(Job.id))
    if job_id is None:
        existing = session.scalars(select(Job).where(or_(
            Job.dedupe_key == key, (Job.source == raw.source) & (Job.external_id == raw.external_id)))).first()
        return existing, False
    session.add(Event(job_id=job_id, text="Found" if verdict.ok else f"Filtered out. {verdict.reason}"))
    session.flush()
    return session.get(Job, job_id), True


def sync_companies(session: Session) -> None:
    """companies.yaml is the master list. A company removed from it is no longer checked."""
    session.execute(update(Company).values(active=False))
    for c in read_companies():
        if c["source"] not in SOURCES:
            raise ValueError(f"companies.yaml: unknown source {c['source']!r} for {c['name']}")
        values = {"name": c["name"], "yc": c.get("yc", False), "active": True}
        session.execute(insert(Company).values(source=c["source"], board=str(c["board"]), **values)
                        .on_conflict_do_update(index_elements=["source", "board"], set_=values))
    session.commit()


def _save_report(session: Session, report: dict) -> None:
    session.merge(Setting(key="search", value=dict(report)))
    session.commit()


def _fetch(client, source: str, board: str, known: set[str], pause: float) -> tuple[int, list[RawJob]]:
    try:
        return SOURCES[source].fetch(client, board, known)
    finally:
        time.sleep(pause)


def search_all(session: Session, client, pause: float = 0.3) -> dict:
    sync_companies(session)
    report = {"started_at": datetime.now(UTC).isoformat(), "finished_at": None, "companies": 0, "checked": 0,
              "matched": 0, "filtered": 0, "scored": 0, "errors": []}
    _save_report(session, report)
    companies = session.scalars(select(Company).where(Company.active).order_by(Company.name)).all()
    known = defaultdict(set)
    for source, external_id in session.execute(select(Job.source, Job.external_id)):
        known[source].add(external_id)
    # Each job site gets its own few workers. They only download; saving happens here, one at a time.
    pools = {source: ThreadPoolExecutor(WORKERS_PER_SITE) for source in {c.source for c in companies}}
    try:
        waiting = {pools[c.source].submit(_fetch, client, c.source, c.board, known[c.source], pause): c.id
                   for c in companies}
        for future in as_completed(waiting):
            company = session.get(Company, waiting.pop(future))
            company.last_checked_at, company.last_error = datetime.now(UTC), None
            name = company.name
            try:
                checked, raws = future.result()
                report["checked"] += checked
                for raw in raws:
                    job, is_new = save_job(session, raw, None if company.source in MANY_COMPANIES else company)
                    if is_new:
                        report["matched" if job.status == "found" else "filtered"] += 1
            except Exception as e:
                # One broken board must not stop the others.
                session.rollback()
                if not isinstance(e, SourceError):
                    log.exception("search failed for %s", name)
                company.last_checked_at = datetime.now(UTC)
                company.last_error = str(e) if isinstance(e, SourceError) else "Sent something we could not read"
                report["errors"].append(f"{name}: {company.last_error}")
            report["companies"] += 1
            session.commit()  # so a later broken board cannot undo this one
            if report["companies"] % 25 == 0:
                _save_report(session, report)
    finally:
        for pool in pools.values():
            pool.shutdown(cancel_futures=True)
    _save_report(session, report)
    return report


def run(force: bool = False) -> bool:
    """Search if 6 hours have passed (or force), then score. Returns False if a run is already going."""
    with get_engine().connect() as lock:
        if not lock.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_ID}):
            return False
        lock.commit()  # the lock belongs to the connection, so do not hold a transaction open
        try:
            with Session(get_engine()) as session:
                last = session.get(Setting, "search")
                report = dict(last.value) if last else None
                # 10 minutes of slack, so an hourly job does not drift to every 7 hours.
                due = not report or (datetime.now(UTC) - datetime.fromisoformat(report["started_at"])
                                     >= SEARCH_EVERY - timedelta(minutes=10))
                if force or due:
                    with new_client() as client:
                        report = search_all(session, client)
                llm = get_llm()
                scored, problem = score_new_jobs(session, llm) if llm else (0, "No LLM_API_KEY yet, so jobs are not scored")
                report["scored"], report["score_problem"] = scored, problem
                report["contacts"] = contacts.find_for_new_jobs(session)
                if llm and not problem:
                    report["drafted"], report["draft_problem"] = draft_new_jobs(session, llm)
                report["finished_at"] = datetime.now(UTC).isoformat()
                _save_report(session, report)
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            lock.commit()
    return True


def is_running(session: Session) -> bool:
    """True while any process holds the lock. A crash frees it by itself."""
    return bool(session.scalar(text(
        "SELECT EXISTS (SELECT 1 FROM pg_locks l JOIN pg_database d ON d.oid = l.database "
        "WHERE l.locktype = 'advisory' AND l.objid = :id AND d.datname = current_database())"), {"id": LOCK_ID}))
