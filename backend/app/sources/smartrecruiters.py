"""https://developers.smartrecruiters.com/docs/posting-api - only jobs in India."""

from datetime import datetime

from app.services.filters import is_internship
from app.sources.base import RawJob, get_json, html_to_text

API = "https://api.smartrecruiters.com/v1/companies"
PAGE = 100


def _type(j: dict) -> str | None:
    return (j.get("typeOfEmployment") or {}).get("label")


def fetch_one(client, board: str, job_id: str) -> RawJob:
    j = get_json(client, f"{API}/{board}/postings/{job_id}")
    place = j.get("location") or {}
    sections = ((j.get("jobAd") or {}).get("sections") or {}).values()
    return RawJob(
        source="smartrecruiters",
        external_id=j["id"],
        url=j.get("postingUrl"),
        company_name=(j.get("company") or {}).get("name") or board,
        title=j["name"].strip(),
        location=place.get("fullLocation") or place.get("city") or "",
        description="\n\n".join(html_to_text(s["text"]) for s in sections if isinstance(s, dict) and s.get("text")),
        remote=bool(place.get("remote")) and not place.get("hybrid"),
        employment_type=_type(j),
        posted_at=datetime.fromisoformat(j["releasedDate"]) if j.get("releasedDate") else None,
    )


def fetch(client, board: str, known: set[str]) -> tuple[int, list[RawJob]]:
    listing, total = [], 1
    while len(listing) < total:
        page = get_json(client, f"{API}/{board}/postings", country="in", limit=PAGE, offset=len(listing))
        if not page["content"]:
            break
        listing += page["content"]
        total = page["totalFound"]
    wanted = [j for j in listing if is_internship(j["name"], _type(j)) and j["id"] not in known]
    return len(listing), [fetch_one(client, board, j["id"]) for j in wanted]
