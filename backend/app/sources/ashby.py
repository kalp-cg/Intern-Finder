"""https://developers.ashbyhq.com/docs/public-job-posting-api"""

from datetime import datetime

from app.services.filters import is_internship
from app.sources.base import RawJob, SourceError, get_json, html_to_text

API = "https://api.ashbyhq.com/posting-api/job-board"


def _parse(j: dict, board: str) -> RawJob:
    places = [j.get("location") or ""] + [s.get("location") or "" for s in j.get("secondaryLocations") or []]
    pay = j.get("compensation") or {}
    return RawJob(
        source="ashby",
        external_id=j["id"],
        url=j.get("jobUrl"),
        company_name=board,
        title=j["title"].strip(),
        location="; ".join(p for p in places if p),
        description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml") or ""),
        remote=bool(j.get("isRemote")) and j.get("workplaceType") != "Hybrid",
        employment_type=j.get("employmentType"),
        stipend_text=pay.get("compensationTierSummary"),
        posted_at=datetime.fromisoformat(j["publishedAt"]) if j.get("publishedAt") else None,
    )


def _listing(client, board: str) -> list[dict]:
    return get_json(client, f"{API}/{board}", includeCompensation="true")["jobs"]


def fetch_one(client, board: str, job_id: str) -> RawJob:
    # Ashby has no single-job address, so read the board and pick the job.
    for j in _listing(client, board):
        if j["id"] == job_id:
            return _parse(j, board)
    raise SourceError("This job is no longer listed")


def fetch(client, board: str, known: set[str]) -> tuple[int, list[RawJob]]:
    listing = _listing(client, board)
    return len(listing), [
        _parse(j, board) for j in listing
        if j["id"] not in known and is_internship(j["title"], j.get("employmentType"))
    ]
