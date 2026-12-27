from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.routing import APIRoute, iter_route_contexts

from app import auth
from app.config import get_settings
from app.main import app
from app.services.search import save_job

OPEN = {"/api/health", "/api/auth/login", "/api/auth/callback", "/api/auth/link", "/api/auth/email-link", "/api/auth/logout"}


def all_routes():
    return [(m, r.path) for r in iter_route_contexts(app.routes) if isinstance(r.route, APIRoute) for m in r.methods]


def add(db, make_raw, **kw):
    job, _ = save_job(db, make_raw(**kw))
    db.commit()
    return job.id


def test_every_route_needs_login(anon):
    locked = [(m, p) for m, p in all_routes() if p not in OPEN]
    assert len(locked) >= 8
    for method, path in locked:
        assert anon.request(method, path.replace("{job_id}", "1"), json={}).status_code == 401, path
    assert anon.get("/docs").status_code == anon.get("/openapi.json").status_code == 404


def test_other_people_and_fake_cookies_are_refused(anon):
    for value in (auth._signer("session").dumps("other@example.com"), auth._signer("link").dumps("me@example.com"), "junk"):
        anon.cookies.set(auth.COOKIE, value)
        assert anon.get("/api/stats").status_code == 401


def test_requests_from_other_sites_are_refused(client, db, make_raw):
    job_id = add(db, make_raw)
    for origin in ("https://evil.com", ""):
        assert client.patch(f"/api/jobs/{job_id}", json={"status": "skipped"}, headers={"Origin": origin}).status_code == 403


def test_login_link_works_until_google_is_set_up(anon, monkeypatch):
    path = auth.make_login_link().removeprefix("http://localhost:3000")
    reply = anon.get(path)
    assert reply.status_code == 303 and "HttpOnly" in reply.headers["set-cookie"]
    assert anon.get("/api/stats").status_code == 200
    monkeypatch.setattr(get_settings(), "google_client_id", "id")
    assert anon.get(path).status_code == 404


@pytest.mark.parametrize("email,verified,nonce_ok,allowed", [
    ("me@example.com", True, True, True), ("Me@Example.com", True, True, True), ("other@example.com", True, True, False),
    ("me@example.com", False, True, False), ("me@example.com", True, False, False)])
def test_google_login(anon, monkeypatch, email, verified, nonce_ok, allowed):
    monkeypatch.setattr(get_settings(), "google_client_id", "id")
    sent = parse_qs(urlsplit(anon.get("/api/auth/login").headers["location"]).query)
    assert sent["scope"] == ["openid email"]
    claims = {"email": email, "email_verified": verified, "nonce": sent["nonce"][0] if nonce_ok else "x"}
    monkeypatch.setattr(auth.httpx, "post", lambda *a, **k: httpx.Response(200, json={"id_token": "t"}))
    monkeypatch.setattr(auth.id_token, "verify_oauth2_token", lambda *a: claims)
    reply = anon.get("/api/auth/callback", params={"code": "c", "state": sent["state"][0]})
    assert ("error" not in reply.headers["location"]) is allowed
    assert (anon.get("/api/stats").status_code == 200) is allowed


def test_google_login_with_wrong_state(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "google_client_id", "id")
    anon.get("/api/auth/login")
    assert "error=expired" in anon.get("/api/auth/callback?code=c&state=wrong").headers["location"]


def test_paste_text(client):
    body = {"text": "Build APIs. Stipend: ₹20,000 per month", "title": "Backend Intern", "company": "Acme", "location": "Remote - India"}
    first, second = client.post("/api/jobs", json=body).json(), client.post("/api/jobs", json=body).json()
    assert first["is_new"] and not second["is_new"] and first["id"] == second["id"]
    job = client.get(f"/api/jobs/{first['id']}").json()
    assert job["status"] == "found" and job["stipend_inr"] == 20000 and job["events"][0]["text"] == "Found"


@pytest.mark.parametrize("body", [{}, {"text": "hello"}, {"url": "https://linkedin.com/jobs/1"}])
def test_paste_problems_are_explained(client, body):
    reply = client.post("/api/jobs", json=body)
    assert reply.status_code == 422 and isinstance(reply.json()["detail"], str)


def test_change_status(client, db, make_raw):
    job_id = add(db, make_raw)
    job = client.patch(f"/api/jobs/{job_id}", json={"status": "sent"}).json()
    assert job["applied_via"] == "form" and job["events"][-1]["text"] == "Marked as applied by you"
    assert client.get("/api/stats").json()["counts"]["sent"] == 1
    assert client.patch(f"/api/jobs/{job_id}", json={"status": "found"}).json()["applied_via"] is None
    # Approval must never be possible through this shortcut.
    for status in ("approved", "drafted", "nonsense"):
        assert client.patch(f"/api/jobs/{job_id}", json={"status": status}).status_code == 422


def test_list_filters(client, db, make_raw):
    add(db, make_raw)
    add(db, make_raw, external_id="2", title="AI Intern", company_name="50% Labs")
    add(db, make_raw, external_id="3", title="Marketing Intern")

    def titles(**params):
        return {j["title"] for j in client.get("/api/jobs", params=params).json()}
    assert titles(status="found") == {"Backend Intern", "AI Intern"}
    assert titles(status="filtered") == {"Marketing Intern"}
    assert titles(role="ai") == titles(q="50%") == {"AI Intern"}
