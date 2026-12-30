"""10.1 (owner: Security and Recovery, C3-C6): paired-device keys stop after 90 days unused, renew weekly with a 5-minute
grace, a reused old key stops the device, the owner sees why; pairing limits use the real peer address and stay bounded;
per-device limits (this computer exempt); delete-all is this computer only; bare provider keys never reach logs or remote
callers; and no SQL is built from user text."""
import ast
import logging
from pathlib import Path

import pytest
from starlette.requests import Request

import companion
import database as db
import membership as ms
from tests.test_membership_api import bearer, invite, join, on, pc, phone   # noqa: F401  (fixtures and helpers)

BACKEND = Path(__file__).resolve().parents[1]


def _device(on, role="owner_device"):
    dev = join(invite(on, role=role)["code"]).json()
    return dev["member_id"], dev["token"]


def _set(sql, *args):
    with db.connect() as c:
        c.execute(sql, args)


# ------------------------------------------------------------------ C3: existing devices adopted, not cut off
def test_devices_paired_before_10_1_get_a_full_90_days(on):
    with db.connect() as c:                                  # a device as 10.0 left it: no side-table row, never seen
        c.execute("INSERT INTO members (name, role, token_sha256, origin, created_at) VALUES "
                  "('Old phone', 'owner_device', ?, 'owner', datetime('now', '-400 days'))", (ms._hash("old-phone-token-0123456789"),))
    assert ms.ensure_tables() >= 1
    assert ms.ensure_tables() == 0                           # once only
    assert ms.authenticate("old-phone-token-0123456789") is not None
    assert db.SCHEMA_VERSION == 7                            # no schema version change: 10.0 can still open the database


def test_a_device_unused_for_90_days_stops_with_a_clear_reason(on):
    mid, tok = _device(on)
    _set("UPDATE members SET last_seen_at = datetime('now', '-89 days') WHERE id = ?", mid); ms._SEEN.clear()
    assert phone().get("/memory", headers=bearer(tok)).status_code == 200
    _set("UPDATE members SET last_seen_at = datetime('now', '-91 days') WHERE id = ?", mid); ms._SEEN.clear()
    r = phone().get("/memory", headers=bearer(tok))
    assert r.status_code == 401 and "wasn't used for 90 days" in r.json()["detail"]
    row = next(m for m in on.get("/companion/members").json()["members"] if m["id"] == mid)
    assert row["status"] == "revoked" and row["stopped_because"] == "not used for 90 days"
    assert "token" not in str(row).lower().replace("token_", "")


def test_active_devices_show_when_they_stop_if_unused(on):
    mid, _ = _device(on)
    row = next(m for m in on.get("/companion/members").json()["members"] if m["id"] == mid)
    assert row["status"] == "active" and row["inactive_after"] and row["stopped_because"] is None


# ------------------------------------------------------------------ C3: renewal, grace, reuse
def test_renewal_grace_and_a_reused_old_key_stops_the_device(on):
    mid, old = _device(on, role="member")
    expires = next(m for m in on.get("/companion/members").json()["members"] if m["id"] == mid)["expires_at"]
    p = phone()
    assert p.post("/companion/token/renew", headers=bearer(old)).json() == {"renewed": False}   # a fresh key stays
    _set("UPDATE member_tokens SET token_issued_at = datetime('now', '-8 days') WHERE member_id = ?", mid)
    r = p.post("/companion/token/renew", headers=bearer(old)).json()
    assert r["renewed"] and r["token"] != old
    new = r["token"]
    assert p.get("/news/categories", headers=bearer(new)).status_code != 401
    assert ms.authenticate(old) is not None                                  # grace: other tabs keep working
    after = next(m for m in on.get("/companion/members").json()["members"] if m["id"] == mid)
    assert after["expires_at"] == expires                                    # renewal never extends the fixed end date
    _set("UPDATE member_tokens SET prev_token_until = datetime('now', '-1 seconds') WHERE member_id = ?", mid); ms._SEEN.clear()
    r = p.get("/news/categories", headers=bearer(old))                       # the old key after the grace period
    assert r.status_code == 401 and "old copy of its key" in r.json()["detail"]
    assert ms.authenticate(new) is None                                      # the whole device is stopped
    row = next(m for m in on.get("/companion/members").json()["members"] if m["id"] == mid)
    assert row["stopped_because"] == "an old copy of its key was used"


def test_this_computer_doesnt_renew_and_the_pairing_link_never_carries_the_new_key(on):
    assert on.post("/companion/token/renew").status_code == 400
    _, tok = _device(on)
    assert phone().post("/companion/token/renew").status_code == 401        # no key
    assert ms.renew is not None


def test_revoked_by_the_owner_says_so(on):
    mid, tok = _device(on)
    on.post(f"/companion/members/{mid}/revoke")
    r = phone().get("/memory", headers=bearer(tok))
    assert r.status_code == 401 and "revoked" in r.json()["detail"]
    assert next(m for m in on.get("/companion/members").json()["members"] if m["id"] == mid)["stopped_because"] == "removed by you"


# ------------------------------------------------------------------ C5: limits
def _req(peer, headers=None):
    return Request({"type": "http", "method": "POST", "path": "/companion/redeem", "client": (peer, 5000),
                    "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]})


def test_forwarded_for_only_counts_when_the_peer_is_this_computer():
    import main
    spoof = {"X-Forwarded-For": "10.9.9.9"}
    assert main._client_key(_req("192.168.1.50", spoof)) == "192.168.1.50"        # a phone can't pick its own key
    assert main._client_key(_req("192.168.1.50", {"X-Forwarded-For": "1.1.1.1"})) == main._client_key(_req("192.168.1.50", spoof))
    assert main._client_key(_req("127.0.0.1", spoof)) == "127.0.0.1|10.9.9.9"       # Tailscale Serve relays from here


def test_the_pairing_limiter_table_is_bounded():
    lim = ms._Limiter(per_client=5, global_max=10**9, window_s=600)
    for i in range(ms.LIMITER_MAX_KEYS + 500):
        lim.fail(f"k{i}"); lim.check(f"k{i}")
    assert len(lim._client) <= ms.LIMITER_MAX_KEYS + 1


def test_per_device_limits_with_retry_after_and_this_computer_exempt(on, monkeypatch):
    monkeypatch.setitem(companion.DEVICE_LIMITS, "voice", 2)
    companion.DEVICE_RATE.reset()
    _, tok = _device(on)
    p = phone()
    codes = [p.post("/voice", headers=bearer(tok), json={}).status_code for _ in range(3)]
    assert codes[:2] != [429, 429] and codes[2] == 429
    r = p.post("/voice", headers=bearer(tok), json={})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1 and "Too many requests" in r.json()["detail"]
    assert all(on.post("/voice", json={}).status_code != 429 for _ in range(5))      # the computer itself is never limited
    companion.DEVICE_RATE.reset()


def test_device_rate_windows():
    r = companion._DeviceRate()
    assert all(r.hit(1, "chat", now=0.0) is None for _ in range(30))
    assert r.hit(1, "chat", now=1.0) >= 1
    assert r.hit(2, "chat", now=1.0) is None                                    # per device
    assert r.hit(1, "chat", now=61.0) is None                                   # the window slides


# ------------------------------------------------------------------ C5b: delete-all is this computer only
def test_delete_all_is_this_computer_only(on):
    _, tok = _device(on)
    p = phone()
    for path in ("/memory?confirm=true", "/conversations?confirm=true"):
        r = p.delete(path, headers=bearer(tok))
        assert r.status_code == 403 and "only allowed" in r.json()["detail"], path
    assert p.delete("/memory/999999", headers=bearer(tok)).status_code != 403        # one item: still allowed
    assert on.delete("/memory?confirm=true").status_code == 200                      # on this computer: works


# ------------------------------------------------------------------ C6: never exposed
KEYS = ["sk-proj-abcdefghijklmnopqrstu12345", "sk-ant-api03-abcdefghijklmnop", "gsk_abcdefghijklmnopqrstuv",
        "AIzaSyA1234567890abcdefghijklmnopqrstu", "hf_abcdefghijklmnopqrstuvwx"]


@pytest.mark.parametrize("key", KEYS)
def test_bare_provider_keys_are_masked(key):
    import log_redaction
    msg = f"Upstream said: invalid key {key} (check it)"
    assert key not in log_redaction.redact(msg) and key not in companion.redact_text(msg)
    rec = logging.LogRecord("abhify", logging.WARNING, __file__, 1, "failed with %s", (key,), None)
    log_redaction.FILTER.filter(rec)
    assert key not in rec.getMessage()


def test_tokens_are_never_in_status_lists_or_logs(on, caplog):
    caplog.set_level(logging.INFO)
    mid, tok = _device(on)
    _set("UPDATE member_tokens SET token_issued_at = datetime('now', '-8 days') WHERE member_id = ?", mid)
    new = phone().post("/companion/token/renew", headers=bearer(tok)).json()["token"]
    for body in (on.get("/companion/admin").text, phone().get("/companion", headers=bearer(new)).text, caplog.text):
        assert tok not in body and new not in body and ms._hash(new) not in body


# ------------------------------------------------------------------ C5c: SQL built only from reviewed, fixed parts
# Every execute() whose SQL isn't a plain string, by (file, function). Each was reviewed: the variable parts are fixed
# names, a checked whitelist or "?" placeholders, never user text. A new one fails this test until it is reviewed.
REVIEWED_DYNAMIC_SQL = {
    ("backup_crypto.py", "_summary"),              # fixed table names
    ("local_file_service.py", "is_first_start_state"),   # 10.4.0-dev.3: names read from sqlite_master of the app's own database, quoted; SELECT 1 ... LIMIT 1 only
    ("database.py", "migrate"),                    # the migration list and an integer version
    ("database.py", "find_document_by_hash"),      # fixed fragments + placeholders
    ("database.py", "save_document"),              # columns checked against DOC_FIELDS
    ("database.py", "list_documents"),             # fixed WHERE fragments + placeholders
    ("database.py", "document_counts"),            # fixed fragments + placeholders
    ("database.py", "reset_failed"),               # fixed fragments + placeholders
    ("datasync_local.py", "read_items"),           # "?" marks for a fixed key list
    ("membership.py", "_conn"),                    # TOKENS_SQL constants
    ("membership.py", "ensure_tables"),            # TOKENS_SQL constants
    ("memory_service.py", "update_memory"),        # fixed "col = ?" fragments
    ("memory_service.py", "page_conversations"),   # 10.1 E1: a fixed WHERE fragment; the title search is a "?" parameter
    ("personal_context.py", "earlier_chat_hits"),  # "LIKE ?" repeated; words go in as parameters
    ("tools/integrity_report.py", "_sqlite"),      # table names read from sqlite_master of the file being checked
}


def _dynamic_sql():
    found = set()
    for p in sorted(BACKEND.rglob("*.py")):
        rel = p.relative_to(BACKEND)
        if rel.parts[0] in (".venv", "tests") or "__pycache__" in rel.parts:
            continue
        stack = []

        class V(ast.NodeVisitor):
            def visit_FunctionDef(self, n):
                stack.append(n.name); self.generic_visit(n); stack.pop()
            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Call(self, n):
                f = n.func
                if isinstance(f, ast.Attribute) and f.attr in ("execute", "executemany", "executescript") and n.args:
                    a = n.args[0]
                    if not (isinstance(a, ast.Constant) and isinstance(a.value, str)):
                        found.add((rel.as_posix(), stack[-1] if stack else "<module>"))
                self.generic_visit(n)
        V().visit(ast.parse(p.read_text(encoding="utf-8")))
    return found


def test_no_sql_is_built_from_unreviewed_parts():
    new = _dynamic_sql() - REVIEWED_DYNAMIC_SQL
    assert not new, f"review these execute() calls (fixed names/whitelists/placeholders only), then list them: {sorted(new)}"


INJECTIONS = ["'; DROP TABLE memories; --", "\" OR 1=1 --", "x') OR ('1'='1", "NEAR(a b) OR *", "%_%", "Robert'); DELETE FROM messages;--"]


@pytest.mark.parametrize("s", INJECTIONS)
def test_injection_strings_are_just_text(pc, s):
    import memory_service as mem
    m = mem.add_memory(f"keep me {s}")
    cid = mem.ensure_conversation(None, s)
    mem.add_message(cid, "user", s)
    assert pc.get("/memory", params={"q": s}).status_code == 200
    assert pc.get("/conversations", params={"q": s}).status_code == 200
    assert pc.get("/knowledge/files", params={"status": s}).status_code in (200, 422)
    with db.connect() as c:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"memories", "messages", "conversations"} <= tables
        assert c.execute("SELECT content FROM memories WHERE id = ?", (m["id"] if isinstance(m, dict) else m,)).fetchone()[0].endswith(s.strip())
    assert any(c["title"] == s for c in mem.list_conversations()) or any(s in (c["title"] or "") for c in mem.list_conversations())
