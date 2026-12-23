"""9.9 dev.2 (Windows): text in images and scanned PDF pages with Windows' own text recognition, behind the Privacy Center
permission "Read text in images" (media.ocr.local, undecided until chosen). Real OCR runs on generated images and PDFs
when this Windows has a recognizer language; everything happens in a temporary data folder."""
import base64
import io
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _ocr_ready():
    import ocr_service
    return ocr_service._winrt() is not None and bool(ocr_service._winrt()[1].available_recognizer_languages)


needs_ocr = pytest.mark.skipif(not _ocr_ready(), reason="Windows OCR isn't available here")


def _png(lines, size=(1000, 300)) -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("arial.ttf", 40)
    except OSError:
        f = ImageFont.load_default()
    for i, t in enumerate(lines):
        d.text((30, 30 + 70 * i), t, fill="black", font=f)
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def _scanned_pdf(texts) -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype("arial.ttf", 34)
    pages = []
    for t in texts:
        img = Image.new("RGB", (1240, 1754), "white")
        ImageDraw.Draw(img).text((100, 150), t, fill="black", font=f)
        pages.append(img)
    b = io.BytesIO()
    pages[0].save(b, "PDF", save_all=True, append_images=pages[1:], resolution=150)
    return b.getvalue()


def _mixed_pdf() -> bytes:
    """Page 1 has a real text layer; page 2 is a scanned image."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    w = PdfWriter()
    page = w.add_blank_page(612, 792)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): w._add_object(font)})})
    cs = DecodedStreamObject()
    cs.set_data(b"BT /F1 18 Tf 72 700 Td (This page has a real text layer about budgets.) Tj ET")
    page[NameObject("/Contents")] = w._add_object(cs)
    for p in PdfReader(io.BytesIO(_scanned_pdf(["Scanned page about the rental contract"]))).pages:
        w.add_page(p)
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def _allow(on=True):
    import consent
    consent.set_grant("media.ocr.local", on)


# --------------------------------------------------------------------------- the permission
def test_the_permission_is_windows_only_and_undecided(migrated):
    import consent
    import ocr_service
    assert consent.CELLS["media.ocr.local"] == ("windows",) and consent.LABELS["media.ocr.local"]["title"] == "Read text in images"
    st = ocr_service.status()
    assert st["permission"] is None and st["allowed"] is False and st["local_only"] and st["max_mb"] == 20
    assert "media.ocr.local" in consent.view()["undecided"]
    with pytest.raises(ocr_service.OcrNotAllowed):
        ocr_service.read_image(_png(["Hello"]))
    assert ocr_service.ocr_pdf_pages(_scanned_pdf(["A scanned page"]), [""]) == {}           # off: scanned pages are skipped
    _allow(False)
    assert ocr_service.status()["permission"] is False


def test_routes_refuse_without_permission_and_check_input(migrated):
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    png = base64.b64encode(_png(["Hello"])).decode()
    r = c.post("/ocr/image", json={"image": png})
    assert r.status_code == 403 and "Privacy Center" in r.json()["detail"]
    _allow()
    assert c.post("/ocr/image", json={"image": "!!!"}).status_code == 422
    assert c.post("/ocr/image", json={"image": base64.b64encode(b"GIF89a....").decode()}).status_code == 422
    assert c.post("/ocr/image", json={"image": png, "language": "x y"}).status_code == 422          # language tag checked
    s = c.get("/ocr/status").json()
    assert set(s) >= {"available", "languages", "hindi", "hindi_help", "permission", "allowed"} and s["allowed"] is True


def test_normalise_checks_and_scales_images():
    import ocr_service
    from PIL import Image
    with pytest.raises(ocr_service.OcrError):
        ocr_service.normalise(b"")
    with pytest.raises(ocr_service.OcrError):
        ocr_service.normalise(b"GIF89a" + b"\0" * 50)
    png, w, h = ocr_service.normalise(_png(["x"], size=(9000, 3000)))
    assert (w, h) == (9000, 3000) and Image.open(io.BytesIO(png)).size == (4000, 1333)
    assert ocr_service.scanned_pages(["", "a real page of text, long enough", "  ", "short"]) == [0, 2, 3]


# --------------------------------------------------------------------------- real Windows OCR
@needs_ocr
def test_reads_text_in_an_image(migrated):
    from fastapi.testclient import TestClient
    import main
    _allow()
    c = TestClient(main.app)
    r = c.post("/ocr/image", json={"image": "data:image/png;base64," + base64.b64encode(_png(["Invoice total 1,250", "Paid on 23 December"])).decode()}).json()
    squash = [x.replace(" ", "") for x in r["lines"]]                     # Windows may split "1,250" as "1 ,250": compare letters
    assert squash == ["Invoicetotal1,250", "Paidon23December"] and r["stored"] is False
    assert r["text"] == "\n".join(r["lines"]) and r["language"].startswith("en")


@needs_ocr
def test_chat_attachments_read_scanned_pages(migrated):
    import chat_files
    pdf = _scanned_pdf(["Scanned page one about invoices", "Scanned page two about taxes"])
    with pytest.raises(chat_files.FileError, match="Privacy Center"):
        chat_files._pdf(pdf)                                                                       # off: the old refusal, now with the way to fix it
    _allow()
    parts = chat_files._pdf(pdf)
    assert [p["ref"] for p in parts] == ["p. 1, OCR", "p. 2, OCR"] and "invoices" in parts[0]["text"] and "taxes" in parts[1]["text"]
    mixed = chat_files._pdf(_mixed_pdf())
    assert [p["ref"] for p in mixed] == ["p. 1", "p. 2, OCR"] and "budgets" in mixed[0]["text"] and "rental contract" in mixed[1]["text"]


@needs_ocr
def test_knowledge_pages_read_scanned_pages(migrated, tmp_path):
    import knowledge
    p = tmp_path / "mixed.pdf"
    p.write_bytes(_mixed_pdf())
    off = knowledge.pdf_pages(p)
    assert [(d.metadata["page"], d.metadata.get("ocr")) for d in off] == [(0, None)]               # off: as before 9.9
    _allow()
    on = knowledge.pdf_pages(p)
    assert [(d.metadata["page"], d.metadata.get("ocr")) for d in on] == [(0, None), (1, True)] and "rental contract" in on[1].page_content


@needs_ocr
def test_ocr_speed_for_a_ten_page_scan(migrated):
    """Plan target: a 10-page scanned PDF in under 30 s on this PC (measured; the readiness document records the time)."""
    import time
    import ocr_service
    _allow()
    pdf = _scanned_pdf([f"Page {i + 1} of a scanned report about quarterly results" for i in range(10)])
    t = time.perf_counter()
    read = ocr_service.ocr_pdf_pages(pdf, [""] * 10)
    took = time.perf_counter() - t
    assert len(read) == 10 and all(f"Page {i + 1}" in read[i] for i in range(10)) and took < 30, took


def test_citations_mark_pages_read_with_ocr():
    src = (ROOT / "backend" / "agent.py").read_text(encoding="utf-8")
    assert '", OCR" if d.metadata.get("ocr")' in src


# --------------------------------------------------------------------------- the panel
def test_the_panel_helpers():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    src = (ROOT / "frontend" / "vision-ui.js").resolve().as_uri()
    script = f"""
globalThis.PLATFORM = 'desktop'; globalThis.esc = (s) => String(s);
const m = await import({json.dumps(src)});
const d = new Date(2026, 11, 23, 9, 5);
console.log(JSON.stringify([m.imageName('image.png', d), m.imageName('', d), m.imageName('receipt.jpg', d),
  m.savedDoc({{kind: 'text', name: 'receipt.jpg'}}, 'Total 40'), m.savedDoc({{kind: 'answer', name: 'Screenshot 2026-12-23 09.05.png'}}, 'Q')]));
"""
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    a, b, c, d, e = json.loads(out.stdout.strip().splitlines()[-1])
    assert a == b == "Screenshot 2026-12-23 09.05.png" and c == "receipt.jpg"
    assert d == {"filename": "receipt (image text).md", "body": "# receipt (image text)\n\nTotal 40\n"}
    assert e["filename"] == "Screenshot 2026-12-23 09.05 (image answer).md"
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'id="visionRead"' in html and "paste a screenshot (Ctrl+V)" in html
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert "'/vision', '/ocr'," in sw
