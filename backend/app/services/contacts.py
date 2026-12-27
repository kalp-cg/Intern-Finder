"""Finds a hiring email that the company itself published. Never guesses an address."""

import re
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Company, Event, Job
from app.services.published import EMAIL, HIRING, NOT_FOR_APPLICATIONS, in_post
from app.sources import manual
from app.sources.base import SourceError, new_client

URL = re.compile(r"https?://[^\s<>()\"'|]+", re.I)
PAGES = ("/", "/careers", "/jobs", "/contact", "/contact-us", "/about")
BOARD_LINK = {"greenhouse": "greenhouse.io/{}", "lever": "lever.co/{}", "ashby": "ashbyhq.com/{}",
              "smartrecruiters": "smartrecruiters.com/{}"}


def _same_company(host: str, company: str) -> bool:
    plain = re.sub(r"[\W_]+", "", re.sub(r"\b(pvt|private|ltd|limited|inc|llc|llp|technologies|solutions)\b\.?", "", company.lower()))
    label = re.sub(r"[\W_]+", "", host.removeprefix("www.").rsplit(".", 1)[0])
    return len(plain) >= 3 and (plain in label or (len(label) >= 4 and label in plain))


def _sites(job: Job, board: str | None) -> list[tuple[str, bool]]:
    """(host, trusted). Trusted means the job post itself pointed to it."""
    hosts = [(job.website, True)] if job.website else []
    for url in URL.findall(job.description):
        host = (urlsplit(url).hostname or "").lower()
        if host and _same_company(host, job.company_name):
            hosts.append((host, True))
    if board:
        hosts.append((re.sub(r"[^a-z0-9-]", "", board.lower()) + ".com", False))
    return list(dict.fromkeys(hosts))[:3]


def on_website(client: httpx.Client, host: str, proof: str | None) -> str | None:
    """Reads a few public pages. If `proof` is given, the site must link to that job board to count as the right company."""
    base, proven, email = f"https://{host}", proof is None, None
    domain = ".".join(host.removeprefix("www.").split(".")[-2:]) if host.count(".") < 3 else host
    if not manual.allowed_by_robots(client, base + "/"):
        return None
    for path in PAGES:
        try:
            status, page, _ = manual.get_page(client, base + path)
        except SourceError:
            if path == "/":
                return None
            continue
        if status != 200:
            continue
        proven = proven or proof.lower() in page.lower()
        for e in EMAIL.findall(page):
            name, _, at = e.partition("@")
            if not email and at.lower().endswith(domain) and HIRING.search(name) and not NOT_FOR_APPLICATIONS.search(e):
                email = e.lower()
        if email and proven:
            return email
    return None


def find(client: httpx.Client, job: Job, board: str | None) -> str | None:
    if email := in_post(job.description):
        return email
    for host, trusted in _sites(job, board):
        proof = None if trusted else BOARD_LINK.get(job.source, "{}").format(quote(board or ""))
        try:
            if email := on_website(client, host, proof):
                return email
        except SourceError:
            continue
    return None


def find_for_new_jobs(session: Session, limit: int = 100) -> int:
    jobs = session.scalars(select(Job).where(Job.status.in_(("found", "drafted")), Job.contact_checked_at.is_(None))
                           .order_by(Job.id.desc()).limit(limit)).all()
    found = 0
    with new_client() as client:
        client.timeout = 10
        for job in jobs:
            company = session.get(Company, job.company_id) if job.company_id else None
            job.contact_email = find(client, job, company.board if company else None)
            job.contact_checked_at = datetime.now(UTC)
            if job.contact_email:
                found += 1
                session.add(Event(job_id=job.id, text=f"Found hiring email {job.contact_email}"))
                if job.draft and not job.draft.to_email and not job.draft.sent_at:
                    job.draft.to_email = job.contact_email
            session.commit()
    return found
