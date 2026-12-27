"""https://himalayas.app/api - remote internships, many at foreign companies, that accept people in India."""

from datetime import UTC, datetime

from app.sources.base import RawJob, get_json, html_to_text

API = "https://himalayas.app/jobs/api/search"
MAX_PAGES = 15
PAGE = 20


def _parse(j: dict) -> RawJob:
    pay = None
    if j.get("minSalary") and j.get("currency"):
        pay = f"{j['currency']} {j['minSalary']:g} - {j.get('maxSalary') or j['minSalary']:g} per " + (
            {"monthly": "month", "annual": "year", "hourly": "hour"}.get(j.get("salaryPeriod"), j.get("salaryPeriod") or "year"))
    return RawJob(
        source="himalayas",
        external_id=j["guid"],
        url=j["guid"],
        company_name=j["companyName"].strip(),
        title=j["title"].strip(),
        location="; ".join(f"Remote - {place}" for place in j.get("locationRestrictions") or ["Worldwide"]),
        description=html_to_text(j.get("description") or ""),
        remote=True,
        employment_type=j.get("employmentType"),
        stipend_text=pay,
        posted_at=datetime.fromtimestamp(j["pubDate"], UTC) if j.get("pubDate") else None,
    )


def fetch(client, board: str, known: set[str]) -> tuple[int, list[RawJob]]:
    """board is the country code. The site also returns worldwide jobs for it."""
    found = {}
    for page in range(1, MAX_PAGES + 1):
        jobs = get_json(client, API, employment_type="Intern", country=board, page=page)["jobs"]
        found |= {j["guid"]: j for j in jobs}
        if len(jobs) < PAGE:
            break
    return len(found), [_parse(j) for guid, j in found.items() if guid not in known]
