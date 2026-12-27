"""Jobs pasted by hand: a link, or the job text."""

import hashlib
import ipaddress
import json
import re
import socket
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.sources import ashby, greenhouse, lever
from app.sources.base import USER_AGENT, RawJob, SourceError, html_to_text

BOARDS = [
    (greenhouse, re.compile(r"^(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/([\w-]+)/jobs/(\d+)")),
    (lever, re.compile(r"^jobs\.lever\.co/([\w.-]+)/([0-9a-f-]{36})")),
    (ashby, re.compile(r"^jobs\.ashbyhq\.com/([\w.%-]+)/([0-9a-f-]{36})")),
]
# These need a login or do not allow bots.
NEVER_READ = ("linkedin.com", "indeed.com", "glassdoor.com", "glassdoor.co.in", "naukri.com", "internshala.com",
              "wellfound.com", "instahyre.com", "foundit.in", "facebook.com", "x.com", "twitter.com", "instagram.com")
PASTE_INSTEAD = "Please paste the job text instead."
MAX_BYTES = 3_000_000


def _check_public(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SourceError("That is not a web link")
    host = parts.hostname.lower()
    if any(host == h or host.endswith("." + h) for h in NEVER_READ):
        raise SourceError(f"JobPilot does not read {host}. {PASTE_INSTEAD}")
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except (socket.gaierror, UnicodeError) as e:
        raise SourceError("Could not find that website") from e
    if not all(ipaddress.ip_address(a).is_global for a in addresses):
        raise SourceError("That link points to a private address")


def get_page(client: httpx.Client, url: str) -> tuple[int, str, str]:
    """GET with every redirect checked and the size limited."""
    for _ in range(5):
        _check_public(url)
        try:
            with client.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise SourceError(f"That page is too large. {PASTE_INSTEAD}")
                return r.status_code, body.decode(r.encoding or "utf-8", "replace"), url
        except httpx.HTTPError as e:
            raise SourceError(f"Could not open that link. {PASTE_INSTEAD}") from e
    raise SourceError(f"That link redirects too many times. {PASTE_INSTEAD}")


def allowed_by_robots(client: httpx.Client, url: str) -> bool:
    status, body, _ = get_page(client, urljoin(url, "/robots.txt"))
    if status in (401, 403) or status >= 500:
        return False
    if status != 200:
        return True
    robots = RobotFileParser()
    robots.parse(body.splitlines())
    return robots.can_fetch(USER_AGENT, url)


def _job_posting(page: str) -> dict:
    """The schema.org JobPosting block many career pages include."""
    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return {}


def _posting_location(posting: dict) -> str:
    places = posting.get("jobLocation") or []
    names = []
    for place in places if isinstance(places, list) else [places]:
        address = place.get("address") if isinstance(place, dict) else None
        if isinstance(address, dict):
            values = (address.get(k) for k in ("addressLocality", "addressRegion", "addressCountry"))
            names.append(", ".join(v for v in values if isinstance(v, str)))
    return "; ".join(n for n in names if n)


def _website(org) -> str | None:
    """The company's own website, if the page names it."""
    if not isinstance(org, dict):
        return None
    logo = org.get("logo")
    if m := re.match(r"https://img\.logo\.dev/([\w.-]+\.\w+)", logo if isinstance(logo, str) else ""):
        return m[1].lower()
    links = org.get("sameAs")
    for link in links if isinstance(links, list) else [links]:
        host = urlsplit(link).hostname if isinstance(link, str) else None
        if host and not any(host == h or host.endswith("." + h) for h in NEVER_READ):
            return host.lower()
    return None


def from_link(client: httpx.Client, url: str, title: str = "", company: str = "", location: str = "") -> RawJob:
    url = url.strip()
    parts = urlsplit(url)
    for source, pattern in BOARDS:
        if m := pattern.match((parts.hostname or "") + parts.path):
            return source.fetch_one(client, m.group(1), m.group(2))

    _check_public(url)
    if not allowed_by_robots(client, url):
        raise SourceError(f"This website does not allow bots. {PASTE_INSTEAD}")
    status, page, final_url = get_page(client, url)
    if status != 200:
        raise SourceError(f"The website answered with error {status}. {PASTE_INSTEAD}")
    posting = _job_posting(page)
    org = posting.get("hiringOrganization")
    title = title or str(posting.get("title") or "")
    company = company or str(org.get("name") or "" if isinstance(org, dict) else "")
    text = html_to_text(str(posting.get("description") or "")) or html_to_text(page)
    if len(text) < 200:
        raise SourceError(f"Could not read the job on that page. {PASTE_INSTEAD}")
    if not title or not company:
        raise SourceError("Could not find the job title and company on that page. Please fill them in.")
    return RawJob(
        source="manual", external_id=final_url.split("#")[0], url=final_url, company_name=company.strip(),
        title=title.strip(), location=location or _posting_location(posting), description=text,
        remote=True if posting.get("jobLocationType") == "TELECOMMUTE" else None,
        employment_type=str(posting.get("employmentType") or ""), website=_website(org),
    )


def from_text(text: str, title: str, company: str, location: str = "", url: str | None = None) -> RawJob:
    return RawJob(
        source="manual", external_id="text:" + hashlib.sha256(text.strip().encode()).hexdigest(), url=url or None,
        company_name=company.strip(), title=title.strip(), location=location.strip(), description=text.strip(),
    )
