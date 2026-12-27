from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import read_companies
from app.db import get_engine
from app.models import Company, Job, Setting
from app.services import search
from app.sources import ashby, base, devsunite, greenhouse, lever, manual, smartrecruiters
from app.sources.base import SourceError, html_to_text


def count(db):
    return db.scalar(select(func.count()).select_from(Job))


def web(routes):
    """A fake internet: {address without query: reply}."""
    seen = []

    def handler(request):
        url = str(request.url).split("?")[0]
        seen.append(url)
        reply = routes.get(url, httpx.Response(404))
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    client.seen = seen
    return client


def test_same_posting_is_saved_once(db, make_raw):
    first, new1 = search.save_job(db, make_raw())
    second, new2 = search.save_job(db, make_raw(title="Backend Intern (updated)"))
    assert (new1, new2) == (True, False) and first.id == second.id and count(db) == 1


def test_same_job_from_another_site_is_saved_once(db, make_raw):
    search.save_job(db, make_raw())
    _, is_new = search.save_job(db, make_raw(source="lever", external_id="x", company_name="ACME Pvt. Ltd.",
                                             title="backend  intern", location="Remote, India"))
    assert not is_new and count(db) == 1


def test_different_job_is_kept(db, make_raw):
    search.save_job(db, make_raw())
    search.save_job(db, make_raw(external_id="2", title="AI Engineer Intern"))
    assert count(db) == 2


def test_two_saves_at_the_same_moment(db, make_raw):
    def save(i):
        with Session(get_engine()) as s:
            _, is_new = search.save_job(s, make_raw(external_id=str(i)))
            s.commit()
            return is_new
    with ThreadPoolExecutor(5) as pool:
        assert sum(pool.map(save, range(5))) == 1
    assert count(db) == 1


def test_waits_when_asked_to_slow_down(monkeypatch):
    waits, replies = [], [httpx.Response(429), httpx.Response(200, json={"ok": 1})]
    monkeypatch.setattr(base.time, "sleep", waits.append)
    client = httpx.Client(transport=httpx.MockTransport(lambda r: replies.pop(0)))
    assert base.get_json(client, "https://x.com") == {"ok": 1} and waits == [10]
    busy = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429)))
    with pytest.raises(SourceError, match="slow down"):
        base.get_json(busy, "https://x.com")


def test_old_post_gets_a_warning(db, make_raw):
    now = search.datetime.now(search.UTC)
    old, _ = search.save_job(db, make_raw(posted_at=now - search.timedelta(days=200)))
    new, _ = search.save_job(db, make_raw(external_id="2", title="AI Intern", posted_at=now))
    assert "4 months" in old.flags[0] and new.flags == []


def test_filtered_job_keeps_its_reason(db, make_raw):
    job, _ = search.save_job(db, make_raw(description="This is an unpaid internship."))
    assert job.status == "filtered" and job.filter_reason.startswith("Unpaid")


def test_greenhouse_reads_text_only_for_new_internships():
    base = "https://boards-api.greenhouse.io/v1/boards/acme/jobs"
    jobs = [{"id": 1, "title": "Backend Intern"}, {"id": 2, "title": "Senior Engineer"}, {"id": 3, "title": "AI Intern"}]
    client = web({base: {"jobs": jobs}, f"{base}/1": {
        "id": 1, "title": "Backend Intern", "absolute_url": "u", "location": {"name": "Remote"},
        "content": "&lt;p&gt;Build &amp;amp; ship&lt;/p&gt;", "first_published": "2026-12-16T04:49:42-05:00"}})
    checked, found = greenhouse.fetch(client, "acme", {"3"})
    assert checked == 3 and [j.description for j in found] == ["Build & ship"]
    assert client.seen == [base, f"{base}/1"]


def test_lever():
    posting = {"id": "a", "text": "AI Intern", "hostedUrl": "u", "workplaceType": "remote", "createdAt": 1788199939703,
               "categories": {"commitment": "Internship", "location": "India", "allLocations": ["India", "Pune"]},
               "descriptionPlain": "Hello", "lists": [{"text": "Needs", "content": "<li>Python</li>"}],
               "salaryRange": {"min": 20000, "max": 30000, "currency": "INR", "interval": "per-month-salary"}}
    _, [job] = lever.fetch(web({"https://api.lever.co/v0/postings/acme": [posting]}), "acme", set())
    assert job.remote and job.location == "India; Pune" and "Python" in job.description
    assert job.stipend_text == "INR 20000 - 30000 per month"


def test_ashby_hybrid_is_not_remote():
    posting = {"id": "a", "title": "Backend Intern", "employmentType": "Intern", "location": "Pune", "jobUrl": "u",
               "isRemote": True, "workplaceType": "Hybrid", "descriptionPlain": "Hi", "publishedAt": "2026-12-01T00:00:00+00:00"}
    _, [job] = ashby.fetch(web({"https://api.ashbyhq.com/posting-api/job-board/acme": {"jobs": [posting]}}), "acme", set())
    assert job.remote is False


def test_hackernews(db, monkeypatch):
    def post(id, text):
        return {"id": id, "text": text, "created_at": "2026-12-01T17:00:00.000Z"}
    api = "https://hn.algolia.com/api/v1"
    client = web({
        f"{api}/search_by_date": {"hits": [{"objectID": "8", "title": "Ask HN: Who wants to be hired? (December 2026)"},
                                           {"objectID": "9", "title": "Ask HN: Who is hiring? (December 2026)"}]},
        f"{api}/items/9": {"children": [
            post(1, "Acme | Backend Intern | REMOTE (India) | https://acme.com<p>Mail jobs@acme.com"),
            post(2, "Beta | Full Stack, ML Eng | Trainee - FDE | REMOTE (India/Japan)<p>Hi"),
            post(3, "Gamma | Software Engineer Intern | San Francisco | ONSITE<p>Hi"),
            post(4, "Delta | Senior SRE | REMOTE<p>We also like interns"), post(5, None)]}})
    monkeypatch.setattr(search, "read_companies", lambda: [
        {"name": "Hacker News", "source": "hackernews", "board": "whoishiring"}])
    report = search.search_all(db, client, pause=0)
    jobs = {j.company_name: j for j in db.scalars(select(Job))}
    assert report["errors"] == [] and report["checked"] == 5 and set(jobs) == {"Acme", "Beta", "Gamma"}
    assert (jobs["Acme"].title, jobs["Acme"].status) == ("Backend Intern", "found") and "jobs@acme.com" in jobs["Acme"].description
    assert (jobs["Beta"].title, jobs["Beta"].status) == ("Full Stack, ML Eng (Trainee - FDE)", "found")
    assert jobs["Gamma"].status == "filtered"


def test_devsunite(public_dns, monkeypatch):
    monkeypatch.setattr(devsunite, "PAUSE_SECONDS", 0)
    def row(company, title, place, slug):
        return f'| **{company}** | {title} | {place} | Internship | Dec 25 | <a href="https://devsunite.com/jobs/{slug}?utm=1">x</a> |'
    lines = [row("Acme &amp; Co", "Backend Intern <sup>NEW</sup>", "India, Remote", "a"), row("Beta", "AI Intern", "Pune, India", "b"),
             row("Gone", "AI Intern", "India, Remote", "gone"), row("US", "AI Intern", "New York", "c"),
             *(row("Bulk", f"Backend Intern {i}", "India, Remote", "known") for i in range(4)), row("Bulk", "AI Intern", "India, Remote", "d")]
    page = ('<script type="application/ld+json">{"@graph":[{"@type":"JobPosting","title":"T","description":"<p>'
            + "Build APIs with Python. " * 20 + '</p>"}]}</script>')
    site = "https://devsunite.com/jobs/"
    client = web({"https://raw.githubusercontent.com/me/list/HEAD/README.md": httpx.Response(200, text="\n".join(lines)),
                  site + "a": httpx.Response(200, text=page), site + "d": httpx.Response(200, text=page)})
    checked, jobs = devsunite.fetch(client, "me/list", {site + "known"})
    assert checked == 8 and [j.company_name for j in jobs] == ["Acme & Co", "Beta", "Bulk"]
    assert jobs[0].title == "Backend Intern" and "Python" in jobs[0].description
    assert jobs[0].flags == [] and jobs[2].flags == [devsunite.BULK_FLAG]
    assert site + "b" not in client.seen  # not remote, so the page is not opened


def test_smartrecruiters():
    api = "https://api.smartrecruiters.com/v1/companies/acme/postings"
    client = web({
        api: {"totalFound": 2, "content": [{"id": "1", "name": "Backend Intern"}, {"id": "2", "name": "Manager"}]},
        f"{api}/1": {"id": "1", "name": "Backend Intern", "company": {"name": "Acme"}, "postingUrl": "u",
                     "location": {"fullLocation": "Pune, India", "remote": True, "hybrid": True},
                     "jobAd": {"sections": {"jobDescription": {"text": "<p>Python</p>"}, "videos": {"urls": []}}}}})
    checked, [job] = smartrecruiters.fetch(client, "acme", set())
    assert checked == 2 and job.description == "Python" and job.remote is False


def test_my_list_wins_over_the_found_list():
    boards = [(c["source"], str(c["board"]).lower()) for c in read_companies()]
    assert len(boards) == len(set(boards)) and ("greenhouse", "groww") in boards


def test_one_broken_board_does_not_stop_the_rest(db, monkeypatch):
    monkeypatch.setattr(search, "read_companies", lambda: [
        {"name": "Broken", "source": "lever", "board": "broken"}, {"name": "Odd", "source": "ashby", "board": "odd"},
        {"name": "Works", "source": "lever", "board": "works", "yc": True}])
    posting = {"id": "a", "text": "Backend Intern", "categories": {"location": "Remote - India"}, "descriptionPlain": "Hi"}
    report = search.search_all(db, web({"https://api.lever.co/v0/postings/works": [posting],
                                        "https://api.ashbyhq.com/posting-api/job-board/odd": {"surprise": 1}}), pause=0)
    assert report["companies"] == 3 and report["matched"] == 1 and len(report["errors"]) == 2
    assert db.scalar(select(Job.company_name)) == "Works"
    assert db.scalar(select(Company.last_error).where(Company.name == "Broken")).startswith("Not found")


def test_company_removed_from_yaml_is_not_checked(db, monkeypatch):
    monkeypatch.setattr(search, "read_companies", lambda: [{"name": "A", "source": "lever", "board": "a"}])
    search.sync_companies(db)
    monkeypatch.setattr(search, "read_companies", list)
    search.sync_companies(db)
    assert db.scalar(select(Company.active)) is False


def test_search_runs_every_six_hours_and_never_twice_at_once(db, monkeypatch):
    runs = []

    def fake_search(session, client):
        runs.append(1)
        assert search.is_running(session) and search.run(force=True) is False  # a second run is refused
        report = {"started_at": search.datetime.now(search.UTC).isoformat()}
        session.merge(Setting(key="search", value=report))
        session.commit()
        return report
    monkeypatch.setattr(search, "search_all", fake_search)
    assert search.run() and len(runs) == 1
    assert search.run() and len(runs) == 1  # too early
    old = (search.datetime.now(search.UTC) - search.timedelta(hours=6)).isoformat()
    db.merge(Setting(key="search", value={"started_at": old}))
    db.commit()
    assert search.run() and len(runs) == 2
    assert not search.is_running(db)


@pytest.fixture
def public_dns(monkeypatch):
    monkeypatch.setattr(manual.socket, "getaddrinfo", lambda *a: [(0, 0, 0, "", ("93.184.216.34", 0))])


@pytest.mark.parametrize("url", [
    "https://www.linkedin.com/jobs/view/1", "https://in.linkedin.com/jobs/1", "https://internshala.com/x", "file:///etc/passwd"])
def test_never_reads_these(url):
    client = web({})
    with pytest.raises(SourceError):
        manual.from_link(client, url)
    assert client.seen == []


@pytest.mark.parametrize("url", ["http://127.0.0.1:5433/", "http://localhost/", "http://169.254.169.254/latest", "http://[::1]/"])
def test_never_reads_private_addresses(url):
    client = web({})
    with pytest.raises(SourceError, match="private"):
        manual.from_link(client, url)
    assert client.seen == []


def test_redirect_to_linkedin_is_refused(public_dns):
    client = web({"https://acme.com/job": httpx.Response(302, headers={"location": "https://linkedin.com/jobs/1"})})
    with pytest.raises(SourceError, match="linkedin"):
        manual.from_link(client, "https://acme.com/job")


def test_respects_robots_txt(public_dns):
    client = web({"https://acme.com/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /")})
    with pytest.raises(SourceError, match="does not allow bots"):
        manual.from_link(client, "https://acme.com/job")
    assert client.seen == ["https://acme.com/robots.txt"]


def test_reads_a_career_page(public_dns):
    page = ('<script type="application/ld+json">{"@type":"JobPosting","title":"AI Intern","hiringOrganization":{"name":"Acme"},'
            '"jobLocationType":"TELECOMMUTE","jobLocation":{"address":{"addressCountry":"India"}},"description":"<p>'
            + "Work on agents. " * 30 + '</p>"}</script>')
    job = manual.from_link(web({"https://acme.com/job": httpx.Response(200, text=page)}), "https://acme.com/job")
    assert (job.title, job.company_name, job.location, job.remote) == ("AI Intern", "Acme", "India", True)


def test_html_to_text_drops_scripts():
    assert html_to_text("<script>bad()</script><ul><li>One</li><li>Two</li></ul>") == "- One\n- Two"
