import pytest
from sqlalchemy import select

from app.api import jobs as api
from app.llm.base import LLMBadOutput, LLMError
from app.models import Draft, Job, Score
from app.services.drafts import draft_new_jobs, write_draft
from app.services.published import in_post
from app.services.search import save_job

MAIL = {"subject": "Backend Intern application", "body": "Hello, I built https://pgradar.com. " + "I like APIs. " * 10, "todo": [], "attach_resume": True}
EDIT = {"to_email": "jobs@acme.com", "subject": "Hi", "body": "My text"}


def add(db, make_raw, n=1, scored=True, **kw):
    jobs = [save_job(db, make_raw(external_id=str(i), title=f"Backend Intern {i}", **kw))[0] for i in range(n)]
    if scored:
        db.add_all(Score(job_id=j.id, score=50, reasons=[], missing_skills=[], model="m") for j in jobs)
    db.commit()
    return jobs


@pytest.mark.parametrize("text,email", [
    ("Mail jobs@acme.com.", "jobs@acme.com"), ("Send to contactraj at gmail dot com: GitHub", "contactraj@gmail.com"),
    ("jobs [at] acme [dot] io", "jobs@acme.io"), ("Work at Acme. Dot the i's", None), ("Meet us at noon", None),
    ("Need an accommodation? Write to help.me@acme.com. Apply: jobs@acme.com", "jobs@acme.com"),
    ("Beware of scams, real mail comes from team@acme.com", None), ("privacy@acme.com", None)])
def test_find_email(text, email):
    assert in_post(text) == email


def test_every_scored_match_gets_a_draft_and_none_is_approved(db, make_raw, fake_llm):
    add(db, make_raw, n=3, description="Mail jobs@acme.com")
    assert draft_new_jobs(db, fake_llm(MAIL, MAIL, MAIL), pause=0) == (3, None)
    assert set(db.scalars(select(Job.status))) == {"drafted"}
    assert set(db.scalars(select(Draft.to_email))) == {"jobs@acme.com"}
    assert draft_new_jobs(db, fake_llm(), pause=0) == (0, None)


def test_filtered_and_unscored_jobs_get_no_draft(db, make_raw, fake_llm):
    add(db, make_raw, scored=False)
    add(db, make_raw, location="Pune", company_name="Other", source="lever")
    assert draft_new_jobs(db, fake_llm(), pause=0) == (0, None)


def test_invented_link_is_refused(db, make_raw, fake_llm):
    [job] = add(db, make_raw)
    with pytest.raises(LLMBadOutput, match="link"):
        write_draft(db, fake_llm({**MAIL, "body": MAIL["body"] + " https://kaggle.com/kalp"}), job)
    assert db.get(Draft, job.id) is None and job.status == "found"


def test_llm_down_keeps_the_job_waiting(db, make_raw, fake_llm):
    [job] = add(db, make_raw)
    assert draft_new_jobs(db, fake_llm(LLMError("error 503")), pause=0) == (0, "error 503")
    assert job.status == "found"


def test_edit_and_approve(client, db, make_raw, fake_llm, monkeypatch):
    [job] = add(db, make_raw)
    url = f"/api/jobs/{job.id}/draft"
    assert client.put(url, json=EDIT).status_code == 409  # nothing drafted yet
    monkeypatch.setattr(api, "get_llm", lambda: fake_llm(MAIL))
    assert client.post(url).json()["status"] == "drafted"
    assert client.put(url, json={**EDIT, "to_email": "", "approve": True}).status_code == 422
    assert client.put(url, json={**EDIT, "to_email": "a@b.com, c@d.com"}).status_code == 422
    assert client.put(url, json={**EDIT, "subject": "a\nBcc: x@y.com"}).status_code == 422
    done = client.put(url, json={**EDIT, "approve": True}).json()
    assert done["status"] == "approved" and done["draft"]["body"] == "My text"
    assert client.post(url).status_code == 409  # an approved email is never rewritten
    assert client.put(url, json=EDIT).json()["status"] == "drafted"  # an edit needs a new approval


def test_drafts_need_login(anon):
    assert anon.put("/api/jobs/1/draft", json=EDIT).status_code == 401
    assert anon.post("/api/jobs/1/draft").status_code == 401
