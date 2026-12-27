"""https://developers.greenhouse.io/job-board.html"""

import html
from datetime import datetime

from app.services.filters import is_internship
from app.sources.base import RawJob, get_json, html_to_text

API = "https://boards-api.greenhouse.io/v1/boards"


def fetch_one(client, board: str, job_id: str) -> RawJob:
    j = get_json(client, f"{API}/{board}/jobs/{job_id}")
    return RawJob(
        source="greenhouse",
        external_id=str(j["id"]),
        url=j["absolute_url"],
        company_name=j.get("company_name") or board,
        title=j["title"].strip(),
        location=(j.get("location") or {}).get("name") or "",
        description=html_to_text(html.unescape(j.get("content") or "")),
        posted_at=datetime.fromisoformat(j["first_published"]) if j.get("first_published") else None,
    )


def fetch(client, board: str, known: set[str]) -> tuple[int, list[RawJob]]:
    listing = get_json(client, f"{API}/{board}/jobs")["jobs"]
    # The list has no job text, so only new internships need a second request.
    wanted = [j for j in listing if is_internship(j["title"]) and str(j["id"]) not in known]
    return len(listing), [fetch_one(client, board, str(j["id"])) for j in wanted]
