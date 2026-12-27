from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.auth import require_login
from app.config import get_settings
from app.db import get_session
from app.llm.base import LLMError, get_llm
from app.models import STATUSES, Company, Draft, Event, Job, Score, Setting
from app.services import autopilot, mailer, search
from app.services.drafts import write_draft
from app.services.published import EMAIL
from app.services.scoring import score_job
from app.sources import manual
from app.sources.base import SourceError, new_client

router = APIRouter(prefix="/api", dependencies=[Depends(require_login)])


def _summary(job: Job) -> dict:
    return {
        "id": job.id, "title": job.title, "company": job.company_name, "location": job.location,
        "role_type": job.role_type, "stipend_text": job.stipend_text, "stipend_inr": job.stipend_inr,
        "status": job.status, "filter_reason": job.filter_reason, "flags": job.flags, "source": job.source,
        "applied_via": job.applied_via, "score": job.score.score if job.score else None,
        "posted_at": job.posted_at, "created_at": job.created_at,
    }


def _detail(job: Job) -> dict:
    return _summary(job) | {
        "url": job.url, "description": job.description,
        "reasons": job.score.reasons if job.score else [],
        "missing_skills": job.score.missing_skills if job.score else [],
        "score_model": job.score.model if job.score else None,
        "draft": {"to_email": job.draft.to_email, "subject": job.draft.subject, "body": job.draft.body,
                  "todo": job.draft.todo, "attach_resume": job.draft.attach_resume, "sent_at": job.draft.sent_at} if job.draft else None,
        "events": [{"id": e.id, "text": e.text, "created_at": e.created_at} for e in job.events],
    }


def _get(session: Session, job_id: int) -> Job:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@router.get("/jobs")
def list_jobs(status: str = "", role: str = "", q: str = "", session: Session = Depends(get_session)):
    query = select(Job).outerjoin(Score).options(joinedload(Job.score))
    if status:
        query = query.where(Job.status.in_(status.split(",")))
    if role:
        query = query.where(Job.role_type == role)
    if q:
        query = query.where(or_(*(c.icontains(q, autoescape=True) for c in (Job.title, Job.company_name, Job.location))))
    query = query.order_by(Score.score.desc().nulls_last(), Job.id.desc()).limit(500)
    return [_summary(j) for j in session.scalars(query)]


@router.get("/jobs/{job_id}")
def get_job(job_id: int, session: Session = Depends(get_session)):
    return _detail(_get(session, job_id))


class ManualJob(BaseModel):
    url: str = Field("", max_length=2000)
    text: str = Field("", max_length=60_000)
    title: str = Field("", max_length=300)
    company: str = Field("", max_length=200)
    location: str = Field("", max_length=300)


@router.post("/jobs")
def add_job(body: ManualJob, session: Session = Depends(get_session)):
    try:
        if body.text.strip():
            if not body.title.strip() or not body.company.strip():
                raise SourceError("Please fill in the job title and company")
            raw = manual.from_text(body.text, body.title, body.company, body.location, body.url.strip())
        elif body.url.strip():
            with new_client() as client:
                raw = manual.from_link(client, body.url, body.title, body.company, body.location)
        else:
            raise SourceError("Paste a job link or the job text")
    except SourceError as e:
        raise HTTPException(422, str(e)) from None
    job, is_new = search.save_job(session, raw)
    session.commit()
    return {"id": job.id, "is_new": is_new}


class StatusChange(BaseModel):
    # drafted and approved are never set by hand: they come from the draft and approval steps.
    status: Literal["found", "skipped", "sent", "replied", "interview", "rejected"]


EVENT_TEXT = {"found": "Moved back to Found", "skipped": "Skipped", "sent": "Marked as applied by you",
              "replied": "Marked as replied by you", "interview": "Marked as interview by you",
              "rejected": "Marked as rejected by you"}


@router.patch("/jobs/{job_id}")
def change_status(job_id: int, body: StatusChange, session: Session = Depends(get_session)):
    job = _get(session, job_id)
    if job.status != body.status:
        if body.status == "found":
            job.applied_via = None
        elif body.status != "skipped" and not job.applied_via:
            job.applied_via = "form"
        job.status = body.status
        session.add(Event(job_id=job.id, text=EVENT_TEXT[body.status]))
        session.commit()
        session.refresh(job)
    return _detail(job)


@router.post("/jobs/{job_id}/score")
def score_now(job_id: int, session: Session = Depends(get_session)):
    job, llm = _get(session, job_id), get_llm()
    if not llm:
        raise HTTPException(422, "Add LLM_API_KEY to .env first")
    try:
        score_job(session, llm, job)
    except LLMError as e:
        raise HTTPException(502, str(e)) from None
    session.refresh(job)
    return _detail(job)


@router.post("/jobs/{job_id}/draft")
def draft_now(job_id: int, session: Session = Depends(get_session)):
    job, llm = _get(session, job_id), get_llm()
    if job.draft and job.draft.sent_at:
        raise HTTPException(409, "This job was already emailed")
    if job.status not in ("found", "drafted"):
        raise HTTPException(409, "You can only draft an email for a job in Found or Drafted")
    if not llm:
        raise HTTPException(422, "Add LLM_API_KEY to .env first")
    try:
        write_draft(session, llm, job)
    except LLMError as e:
        raise HTTPException(502, str(e)) from None
    session.refresh(job)
    return _detail(job)


class DraftEdit(BaseModel):
    to_email: str = Field("", max_length=320)
    subject: str = Field(min_length=1, max_length=200, pattern=r"^[^\r\n]*$")
    body: str = Field(min_length=1, max_length=10_000)
    attach_resume: bool = True
    approve: bool = False


@router.put("/jobs/{job_id}/draft")
def save_draft(job_id: int, body: DraftEdit, session: Session = Depends(get_session)):
    """Saves my edits. Approving saves the exact text I saw, and any later edit needs a new approval."""
    job, to = _get(session, job_id), body.to_email.strip()
    draft = session.get(Draft, job_id)
    if not draft or draft.sent_at or job.status not in ("drafted", "approved"):
        raise HTTPException(409, "There is no draft to change")
    if to and not EMAIL.fullmatch(to):
        raise HTTPException(422, "That email address does not look right")
    if body.approve and not to:
        raise HTTPException(422, "Add the email address to send to first")
    draft.to_email, draft.subject, draft.body = to or None, body.subject, body.body
    draft.attach_resume = body.attach_resume
    job.status = "approved" if body.approve else "drafted"
    session.add(Event(job_id=job.id, text="Email approved by you" if body.approve else "Draft edited by you"))
    session.commit()
    session.refresh(job)
    return _detail(job)


@router.post("/jobs/{job_id}/send")
def send(job_id: int, test: bool = False, session: Session = Depends(get_session)):
    """test=true sends the saved draft only to me."""
    job = _get(session, job_id)
    if not job.draft:
        raise HTTPException(409, "There is no draft to send")
    try:
        if test:
            mailer.send_test(session, job)
        else:
            mailer.send_approved(session, job_id)
    except mailer.MailError as e:
        raise HTTPException(502 if isinstance(e, mailer.MaybeSent) else 409, str(e)) from None
    session.refresh(job)
    return _detail(job)


@router.get("/stats")
def stats(session: Session = Depends(get_session)):
    counts = dict(session.execute(select(Job.status, func.count()).group_by(Job.status)).all())
    last = session.get(Setting, "search")
    return {
        "counts": {s: counts.get(s, 0) for s in STATUSES},
        "unscored": session.scalar(select(func.count()).where(Job.status == "found", ~Job.score.has())),
        "search": last.value if last else None,
        "searching": search.is_running(session),
        "dry_run": get_settings().dry_run,
        "llm_ready": bool(get_settings().llm_api_key),
        "email": get_settings().allowed_email,
        "autopilot": {"on": get_settings().autopilot, "paused": autopilot.get_state(session)["paused"],
                      "waiting": len(autopilot.queue(session)), "sent_today": mailer.sent_today(session)},
    }


class Pause(BaseModel):
    paused: bool


@router.post("/autopilot")
def pause_autopilot(body: Pause, session: Session = Depends(get_session)):
    autopilot.set_state(session, paused=body.paused)
    return {"paused": body.paused}


@router.post("/search", status_code=202)
def search_now(tasks: BackgroundTasks, session: Session = Depends(get_session)):
    if search.is_running(session):
        raise HTTPException(409, "A search is already running")
    tasks.add_task(search.run, force=True)
    return {"started": True}


@router.get("/companies")
def companies(session: Session = Depends(get_session)):
    return [{"id": c.id, "name": c.name, "source": c.source, "board": c.board, "yc": c.yc,
             "last_checked_at": c.last_checked_at, "last_error": c.last_error}
            for c in session.scalars(select(Company).where(Company.active).order_by(Company.name))]
