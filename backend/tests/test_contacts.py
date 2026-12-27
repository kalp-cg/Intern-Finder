import httpx
import pytest

from app.models import Job
from app.services import contacts
from app.sources import hackernews, himalayas, manual


def site(pages):
    def handler(request):
        text = pages.get(str(request.url))
        return httpx.Response(200, text=text) if text is not None else httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    monkeypatch.setattr(manual.socket, "getaddrinfo", lambda *a: [(0, 0, 0, "", ("93.184.216.34", 0))])


def job(**kw):
    return Job(**({"company_name": "Acme Labs", "source": "greenhouse", "description": "Hi", "website": None} | kw))


def test_reads_a_published_hiring_email():
    client = site({"https://acmelabs.com/careers": "Mail careers@acmelabs.com or info@acmelabs.com"})
    assert contacts.find(client, job(website="acmelabs.com"), None) == "careers@acmelabs.com"


def test_general_and_foreign_addresses_are_not_used():
    client = site({"https://acmelabs.com/": "info@acmelabs.com support@acmelabs.com jobs@agency.com"})
    assert contacts.find(client, job(website="acmelabs.com"), None) is None


def test_same_name_is_not_enough():
    page = "jobs@acme.com"
    assert contacts.find(site({"https://acme.com/": page}), job(), "acme") is None
    linked = page + ' <a href="https://job-boards.greenhouse.io/acme">Jobs</a>'
    assert contacts.find(site({"https://acme.com/": linked}), job(), "acme") == "jobs@acme.com"


def test_respects_robots():
    client = site({"https://acmelabs.com/robots.txt": "User-agent: *\nDisallow: /", "https://acmelabs.com/": "jobs@acmelabs.com"})
    assert contacts.find(client, job(website="acmelabs.com"), None) is None


def test_himalayas():
    j = {"guid": "https://himalayas.app/x", "title": "AI Intern", "companyName": "Acme", "employmentType": "Intern",
         "locationRestrictions": [], "description": "<p>Hi</p>", "pubDate": 1798054349, "minSalary": 20, "maxSalary": 25,
         "currency": "USD", "salaryPeriod": "hourly"}
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"jobs": [j]})))
    checked, [raw] = himalayas.fetch(client, "IN", set())
    assert (checked, raw.location, raw.stipend_text) == (1, "Remote - Worldwide", "USD 20 - 25 per hour")


@pytest.mark.parametrize("text,kept", [
    ("Acme | AI Engineer | REMOTE (India) | Full-time<p>jobs@acme.com", True),
    ("Acme | AI Engineer | REMOTE (India) | Full-time<p>Apply on our site", False),
    ("Acme | Senior AI Engineer | REMOTE<p>jobs@acme.com", False),
    ("Acme | AI Engineer | NYC, ONSITE<p>jobs@acme.com", False)])
def test_hackernews_remote_teams(text, kept):
    raw = hackernews.parse({"id": 1, "text": text, "created_at": "2026-12-01T17:00:00.000Z"})
    assert bool(raw) is kept and (not raw or raw.flags == [hackernews.ASK_FLAG])
