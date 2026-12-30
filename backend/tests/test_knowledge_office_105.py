"""10.5.0-dev.1 (X1): Knowledge accepts Word, PowerPoint and Excel files on Windows, read with the chat files readers
(standard library, zip limits), as uploads, from the watched folder, and again when the index is rebuilt."""
from __future__ import annotations

import io
import zipfile

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _docx(paragraphs: list[str]) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>')
    return b.getvalue()


def test_a_word_upload_is_indexed_and_searchable(kb):
    import knowledge
    r = knowledge.add_upload(_docx(["Kafka consumer groups share partitions.", "Offsets are committed per group."]), "notes.docx")
    assert r["chunks"] >= 1 and not r["duplicate"]
    assert any("consumer groups" in d.page_content for d in knowledge.search("Kafka consumer groups", k=4))


def test_the_upload_route_accepts_office_files_and_refuses_old_word(kb):
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    ok = c.post("/knowledge/upload", files={"file": ("plan.docx", _docx(["Quarterly plan for the data team."]), "application/octet-stream")})
    assert ok.status_code == 200, ok.text
    bad = c.post("/knowledge/upload", files={"file": ("old.doc", b"\xd0\xcf\x11\xe0", "application/msword")})
    assert bad.status_code == 415 and "Word (.docx)" in bad.json()["detail"]


def test_a_broken_office_file_gives_no_chunks_instead_of_an_error(kb):
    import knowledge
    assert knowledge.add_upload(b"PK\x03\x04 not really a zip", "broken.pptx")["chunks"] == 0


def test_the_watched_folder_indexes_word_files_and_skips_secrets(kb):
    import document_indexer as di
    good = kb / "team.docx"
    good.write_bytes(_docx(["Onboarding checklist for new engineers."]))
    assert di.exclusion_reason(good, kb) is None
    assert di.extract(good)[0].page_content.startswith("Onboarding checklist")
    secret = kb / "keys.docx"
    secret.write_bytes(_docx(['api_key = "abcd1234efgh5678"']))
    try:
        di.extract(secret)
        raise AssertionError("a document with a key must be skipped")
    except di.SkipFile as e:
        assert "password, key or token" in str(e)


def test_rebuild_reads_office_uploads_again(kb):
    import document_indexer as di
    import knowledge
    knowledge.add_upload(_docx(["Spaced repetition schedules reviews."]), "srs.docx")
    import database as db
    doc = next(d for d in db.list_documents() if d["path"] == "srs.docx")
    assert di.extract_for_rebuild(doc)[0].page_content.startswith("Spaced repetition")
