"""10.4.0-dev.2 (H4): Study → Discover. The topic you type passes the AI Privacy Firewall before it leaves the computer, only
the approved hosts are contacted (every redirect hop too), and each request is in the privacy activity without the topic.
No real network: a mock transport."""
import asyncio
import json

import httpx
import pytest

MIT = {"results": [{"title": "Introduction to Algorithms", "url": "https://ocw.mit.edu/courses/6-006/", "free_course": True,
                    "offered_by": {"name": "OCW"}, "runs": [], "description": "Algorithms"}]}
OPENSTAX = {"items": [{"title": "Introduction to Python Programming", "meta": {"slug": "introduction-python-programming"}, "book_state": "live"}]}


@pytest.fixture
def wire(migrated, monkeypatch):
    sent = []

    def handler(req: httpx.Request):
        sent.append(str(req.url))
        if req.url.host == "api.learn.mit.edu":
            return httpx.Response(200, json=MIT)
        if req.url.host == "openstax.org":
            return httpx.Response(200, json=OPENSTAX)
        return httpx.Response(404)
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **k: real(*a, transport=httpx.MockTransport(handler), **k))
    yield sent


def test_a_public_topic_is_looked_up_and_logged_without_the_topic(wire):
    import brain
    import local_file_service as lfs
    import privacy_firewall as pf
    r = asyncio.run(brain.discover("python algorithms"))
    assert not r.get("blocked") and r["results"]
    assert {httpx.URL(u).host for u in wire} == {"api.learn.mit.edu", "openstax.org"}
    rows = [x for x in pf.activity(10) if x["purpose"] == "learning"]
    assert {x["destination"] for x in rows} == {"api.learn.mit.edu", "openstax.org"} and all(x["decision"] == "ALLOWED" for x in rows)
    log = (lfs.logs_dir() / "privacy_activity.jsonl").read_text(encoding="utf-8")
    assert "algorithms" not in log.lower()                                    # never the topic


def test_a_topic_with_personal_details_is_not_sent(wire):
    import brain
    import local_file_service as lfs
    import privacy_firewall as pf
    r = asyncio.run(brain.discover("courses for asha.k@example.com"))
    assert r["blocked"] is True and r["results"] == [] and "Nothing was looked up online" in r["notes"][0]
    assert wire == []                                                         # nothing left the computer
    assert pf.activity(1)[0]["decision"] == "BLOCKED" and pf.activity(1)[0]["purpose"] == "learning"
    assert "example.com" not in (lfs.logs_dir() / "privacy_activity.jsonl").read_text(encoding="utf-8")


def test_a_redirect_to_another_host_is_refused(migrated, monkeypatch):
    import brain
    import privacy_firewall as pf
    sent = []

    def handler(req: httpx.Request):
        sent.append(req.url.host)
        if req.url.host == "api.learn.mit.edu":
            return httpx.Response(302, headers={"location": "https://tracker.example.net/collect"})
        return httpx.Response(200, json=OPENSTAX)
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **k: real(*a, transport=httpx.MockTransport(handler), follow_redirects=True,
                                                                    **{x: y for x, y in k.items() if x != "follow_redirects"}))
    r = asyncio.run(brain.discover("python"))
    assert "tracker.example.net" not in sent
    assert any("MIT OpenCourseWare couldn't be reached" in n for n in r["notes"])
    assert any(x["destination"] == "tracker.example.net" and x["decision"] == "BLOCKED" for x in pf.activity(10))


def test_discover_is_listed_as_a_connection(migrated):
    import privacy_firewall as pf
    c = {x["id"]: x for x in pf.connectors()}
    assert c["study_discover"]["hosts"] == ["api.learn.mit.edu", "openstax.org"]
    assert set(c["study_discover"]["hosts"]) == pf.ALLOWLIST["learning"]
    assert "ollama.com" in c["ollama_online"]["hosts"]
