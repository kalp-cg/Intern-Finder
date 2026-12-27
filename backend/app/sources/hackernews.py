"""https://hn.algolia.com/api - the monthly "Ask HN: Who is hiring?" thread."""

import re
from datetime import datetime

from app.services.filters import HOME, INDIA, INTERN, REMOTE, SENIOR, role_type
from app.services.published import in_post
from app.sources.base import RawJob, SourceError, get_json, html_to_text

API = "https://hn.algolia.com/api/v1"
ASK_FLAG = "Not an internship post. The email asks if they would take an intern"
THREADS = 2  # this month and the one before
PLACE = re.compile(r"\b(on-?site|hybrid|in[\s-]person)\b", re.I)


def parse(comment: dict) -> RawJob | None:
    """Posts start with a line like: Acme | Backend Intern | REMOTE (India) | https://acme.com"""
    text = html_to_text(comment.get("text") or "")
    company, *parts = [p.strip() for p in text.split("\n")[0].split("|")]
    if not company:
        return None
    if not any(INTERN.search(p) for p in parts):
        return _remote_team(comment, text, company, parts)
    places = [p for p in parts if any(r.search(p) for r in (REMOTE, PLACE, INDIA, HOME))]
    rest = [p for p in parts if p not in places and "://" not in p]
    intern = next((p for p in rest if INTERN.search(p)), "Internship")
    role = next((p for p in rest if role_type(p)), None)
    title = intern if role_type(intern) or not role else f"{role} ({intern})"
    return RawJob(
        source="hackernews",
        external_id=str(comment["id"]),
        url=f"https://news.ycombinator.com/item?id={comment['id']}",
        company_name=company[:200],
        title=title[:300],
        location="; ".join(places),
        description=text,
        employment_type="Internship",
        posted_at=datetime.fromisoformat(comment["created_at"]),
    )


def _remote_team(comment: dict, text: str, company: str, parts: list[str]) -> RawJob | None:
    """Not an internship post, but a remote team in my field that accepts India and gives an email to write to."""
    places = [p for p in parts if REMOTE.search(p)]
    title = next((p for p in parts if p not in places and "://" not in p and role_type(p)), None)
    if not title or not places or SENIOR.search(title) or not in_post(text):
        return None
    return RawJob(
        source="hackernews", external_id=str(comment["id"]), url=f"https://news.ycombinator.com/item?id={comment['id']}",
        company_name=company[:200], title=title[:300], location="; ".join(places), description=text, remote=True,
        employment_type="Ask about an internship", flags=[ASK_FLAG], posted_at=datetime.fromisoformat(comment["created_at"]),
    )


def fetch(client, board: str, known: set[str]) -> tuple[int, list[RawJob]]:
    stories = get_json(client, f"{API}/search_by_date", tags=f"story,author_{board}", hitsPerPage=10)["hits"]
    threads = [s for s in stories if "who is hiring" in s["title"].lower()][:THREADS]
    if not threads:
        raise SourceError("Could not find the monthly hiring thread")
    comments = [c for t in threads for c in get_json(client, f"{API}/items/{t['objectID']}")["children"]]
    jobs = [parse(c) for c in comments if str(c["id"]) not in known]
    return len(comments), [j for j in jobs if j]
