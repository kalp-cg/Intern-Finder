import html
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from html.parser import HTMLParser

import httpx

SLOW_DOWN_SECONDS = (10, 20, 40)  # how long to wait each time a site says we are too fast
USER_AGENT = "JobPilot/0.1 (personal job search tool)"


class SourceError(Exception):
    """Something the user should read, in plain words."""


@dataclass
class RawJob:
    source: str
    external_id: str
    url: str | None
    company_name: str
    title: str
    location: str
    description: str
    remote: bool | None = None
    employment_type: str | None = None
    stipend_text: str | None = None
    posted_at: datetime | None = None
    flags: list[str] = field(default_factory=list)
    website: str | None = None  # the company's own site, if the post names it


def new_client() -> httpx.Client:
    return httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT})


def _get(client: httpx.Client, url: str, **params) -> httpx.Response:
    for wait in (*SLOW_DOWN_SECONDS, None):
        try:
            response = client.get(url, params=params)
        except httpx.HTTPError as e:
            raise SourceError(f"Could not connect ({type(e).__name__})") from e
        if response.status_code != 429 or wait is None:
            break
        time.sleep(wait)
    if response.status_code == 404:
        raise SourceError("Not found. Check the board name in companies.yaml")
    if response.status_code == 429:
        raise SourceError("Asked us to slow down. Will try again next time")
    if response.status_code != 200:
        raise SourceError(f"Answered with error {response.status_code}")
    return response


def get_json(client: httpx.Client, url: str, **params):
    return _get(client, url, **params).json()


def get_text(client: httpx.Client, url: str) -> str:
    return _get(client, url).text


class _Text(HTMLParser):
    BLOCKS = {"p", "br", "li", "div", "h1", "h2", "h3", "h4", "h5", "tr", "ul", "ol", "section"}
    HIDDEN = {"script", "style", "noscript", "svg", "nav", "footer", "head"}

    def __init__(self):
        super().__init__()
        self.out: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self.hidden += 1
        if tag in self.BLOCKS:
            self.out.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        if tag in self.HIDDEN and self.hidden:
            self.hidden -= 1
        if tag in self.BLOCKS:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.out.append(data)


def html_to_text(value: str) -> str:
    parser = _Text()
    parser.feed(value)
    text = html.unescape("".join(parser.out)).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n- \s+", "\n- ", text)
    text = re.sub(r"\s*\n\s*\n\s*", "\n\n", text)
    return re.sub(r"\n+- ", "\n- ", text).strip()
