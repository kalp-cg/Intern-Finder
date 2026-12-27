"""India internships from https://github.com/devsuniteofficial/tech-internships (rebuilt daily by devsunite.com)."""

import html
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from app.services.filters import evaluate
from app.sources import manual
from app.sources.base import RawJob, SourceError, get_text

README = "https://raw.githubusercontent.com/{}/HEAD/README.md"
ROW = re.compile(r"^\| \*\*(?P<company>.+?)\*\* \| (?P<title>.+?) \| (?P<location>.*?) \| .*?"
                 r"href=\"(?P<url>https://devsunite\.com/jobs/[\w-]+)", re.M)
BULK = 5
BULK_FLAG = "This company posts many internships at once. Check that it is real and paid before you apply"
PAUSE_SECONDS = 0.5
WORKERS = 4


def fetch(client, board: str, known: set[str]) -> tuple[int, list[RawJob]]:
    rows = [r.groupdict() for r in ROW.finditer(get_text(client, README.format(board))) if "India" in r["location"]]
    if not rows:
        raise SourceError("The list is empty or its format changed")
    posts = Counter(r["company"] for r in rows)

    def read(r: dict) -> RawJob | None:
        title = html.unescape(re.sub(r"<sup>.*?</sup>", "", r["title"])).strip()
        company, location = html.unescape(r["company"]), html.unescape(r["location"])
        job = RawJob(source="devsunite", external_id=r["url"], url=r["url"], company_name=company, title=title,
                     location=location, description="", employment_type="Internship",
                     flags=[BULK_FLAG] if posts[r["company"]] >= BULK else [])
        # The list has no job text. Open the page only if the title and place already pass my rules.
        if evaluate(title, location, "", min_stipend=0, employment_type="Internship").ok:
            time.sleep(PAUSE_SECONDS)
            try:
                page = manual.from_link(client, r["url"], title, company, location)
                job.description, job.website = page.description, page.website
            except SourceError:
                return None  # not saved, so the next search tries again
        return job

    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = pool.map(read, [r for r in rows if r["url"] not in known])
        return len(rows), [j for j in jobs if j]
