"""https://github.com/lever/postings-api"""

from datetime import UTC, datetime

from app.services.filters import is_internship
from app.sources.base import RawJob, get_json, html_to_text

API = "https://api.lever.co/v0/postings"


def _parse(j: dict, board: str) -> RawJob:
    cat = j.get("categories") or {}
    lists = "\n\n".join(f"{x.get('text', '')}\n{html_to_text(x.get('content', ''))}" for x in j.get("lists") or [])
    pay = j.get("salaryRange") or {}
    pay_text = None
    if pay.get("min") and pay.get("currency"):
        interval = {"per-month-salary": "per month", "per-year-salary": "per year"}.get(pay.get("interval"), pay.get("interval") or "")
        pay_text = f"{pay['currency']} {pay['min']:g} - {pay.get('max') or pay['min']:g} {interval}".strip()
    return RawJob(
        source="lever",
        external_id=j["id"],
        url=j.get("hostedUrl"),
        company_name=board,
        title=j["text"].strip(),
        location="; ".join(cat.get("allLocations") or [cat.get("location") or ""]),
        description="\n\n".join(p for p in (j.get("descriptionPlain"), lists, j.get("additionalPlain")) if p),
        remote=True if j.get("workplaceType") == "remote" else None,
        employment_type=cat.get("commitment"),
        stipend_text=pay_text,
        posted_at=datetime.fromtimestamp(j["createdAt"] / 1000, UTC) if j.get("createdAt") else None,
    )


def fetch_one(client, board: str, job_id: str) -> RawJob:
    return _parse(get_json(client, f"{API}/{board}/{job_id}"), board)


def fetch(client, board: str, known: set[str]) -> tuple[int, list[RawJob]]:
    listing = get_json(client, f"{API}/{board}", mode="json")
    return len(listing), [
        _parse(j, board) for j in listing
        if j["id"] not in known and is_internship(j["text"], (j.get("categories") or {}).get("commitment"))
    ]
