"""ocr_service.py: 9.9 Multimodal 2.0 (dev.2): text from images and scanned PDF pages on this computer, with Windows' own
OCR (Windows.Media.Ocr, owner decision D2) and Windows' own PDF renderer (Windows.Data.Pdf), through the small pywinrt
packages. No model download; the recognizer languages are the ones installed in Windows (Settings → Time & language →
Language: a language with "Optical character recognition" installed, for example Hindi).

- Permission: the Privacy Center switch "Read text in images" (media.ocr.local), undecided until you choose. Without it
  nothing is read: images are refused and scanned PDF pages are skipped, as before 9.9.
- Nothing is stored or sent anywhere by this module; callers decide what to keep (a Knowledge upload keeps the text it
  indexes, as for any document). Images are checked by content (JPEG, PNG, WebP), at most 20 MB and 100 megapixels.
- One OCR job at a time, on its own worker thread (a scanned PDF never blocks the app).
"""
from __future__ import annotations

import asyncio
import io
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

log = logging.getLogger("abhify.ocr")

CELL = "media.ocr.local"
MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 100_000_000
OCR_SIDE = 4000              # images are scaled down to at most this side (Windows' limit is 10000; 4000 reads well)
PDF_WIDTH = 1700             # a scanned page is drawn this wide (about 200 dpi for A4)
MAX_OCR_PAGES = 200          # scanned pages read per PDF
MIN_PAGE_TEXT = 20           # a page with less text than this is treated as scanned
TIMEOUT_S = 600
HINDI_HELP = ("To read Hindi, add Hindi in Windows Settings → Time & language → Language & region, with its "
              "\"Optical character recognition\" feature, then restart Abhify.AI.")

_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="abhify-ocr")


class OcrError(ValueError):
    """The input can't be read (wrong type, too large, damaged)."""


class OcrNotAllowed(PermissionError):
    pass


class OcrUnavailable(RuntimeError):
    pass


NOT_ALLOWED = ("Reading text in images is off. Turn on \"Read text in images\" in Settings → Privacy Center "
               "(everything stays on this computer).")


def allowed() -> bool:
    import consent
    return consent.allows(CELL)


def _winrt():
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
        return Language, OcrEngine
    except Exception:                                               # not Windows, or the packages are missing
        return None


def status() -> dict[str, Any]:
    """Whether Windows OCR is there, its languages and the permission (True, False or None = not decided yet)."""
    import consent
    w = _winrt()
    langs: list[str] = []
    if w:
        try:
            langs = [lang.language_tag for lang in w[1].available_recognizer_languages]
        except Exception:
            langs = []
    grants = consent.load()
    return {"available": bool(w and langs), "languages": langs, "hindi": any(x.lower().startswith("hi") for x in langs),
            "hindi_help": HINDI_HELP, "permission": None if grants is None else grants.get(CELL), "allowed": allowed(),
            "max_mb": MAX_BYTES // (1024 * 1024), "local_only": True}


def _run(fn, *args):
    """Runs an async WinRT job on the OCR thread (its own event loop) and waits for it."""
    return _POOL.submit(lambda: asyncio.run(fn(*args))).result(timeout=TIMEOUT_S)


# --------------------------------------------------------------------------- WinRT helpers (run on the OCR thread)
async def _stream(data: bytes):
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    s = InMemoryRandomAccessStream()
    w = DataWriter(s)
    w.write_bytes(data)
    await w.store_async()
    await w.flush_async()
    w.detach_stream()
    s.seek(0)
    return s


def _engine(language: str | None):
    w = _winrt()
    if not w:
        raise OcrUnavailable("Text recognition isn't available on this computer (it needs Windows 10 or 11).")
    Language, OcrEngine = w
    if language and language != "auto":
        if not OcrEngine.is_language_supported(Language(language)):
            raise OcrUnavailable(f"Windows can't read {language} text yet. " + (HINDI_HELP if language.startswith("hi") else
                                 "Add the language in Windows Settings → Time & language, then restart Abhify.AI."))
        eng = OcrEngine.try_create_from_language(Language(language))
    else:
        eng = OcrEngine.try_create_from_user_profile_languages()
    if eng is None:
        raise OcrUnavailable("No text recognition language is installed in Windows. Add one in Settings → Time & language.")
    return eng


async def _recognize(png: bytes, language: str | None) -> dict[str, Any]:
    from winrt.windows.graphics.imaging import BitmapDecoder
    eng = _engine(language)
    bmp = await (await BitmapDecoder.create_async(await _stream(png))).get_software_bitmap_async()
    r = await eng.recognize_async(bmp)
    lines = [str(ln.text) for ln in r.lines]
    return {"lines": lines, "language": str(eng.recognizer_language.language_tag)}


async def _render_pages(data: bytes, pages: list[int]) -> dict[int, bytes]:
    from winrt.windows.data.pdf import PdfDocument, PdfPageRenderOptions
    from winrt.windows.storage.streams import DataReader, InMemoryRandomAccessStream
    doc = await PdfDocument.load_from_stream_async(await _stream(data))
    out: dict[int, bytes] = {}
    for i in pages:
        if i >= doc.page_count:
            continue
        s = InMemoryRandomAccessStream()
        opts = PdfPageRenderOptions()
        opts.destination_width = PDF_WIDTH
        await doc.get_page(i).render_to_stream_async(s, opts)
        s.seek(0)
        reader = DataReader(s.get_input_stream_at(0))
        n = await reader.load_async(s.size)
        buf = bytearray(n)
        reader.read_bytes(buf)
        out[i] = bytes(buf)
    return out


async def _ocr_pages(data: bytes, pages: list[int], language: str | None) -> dict[int, str]:
    images = await _render_pages(data, pages)
    out = {}
    for i, png in images.items():
        out[i] = "\n".join((await _recognize(png, language))["lines"]).strip()
    return out


# --------------------------------------------------------------------------- public
def normalise(data: bytes) -> tuple[bytes, int, int]:
    """A checked image as PNG, scaled down to OCR_SIDE: (png, width, height). Pure apart from Pillow (tested)."""
    import vision
    from PIL import Image
    if not data or len(data) > MAX_BYTES:
        raise OcrError("The image is empty or larger than 20 MB.")
    if not vision.image_kind(data):
        raise OcrError("Use a JPEG, PNG or WebP image.")
    try:
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise OcrError("The image is larger than 100 megapixels.")
        img = img.convert("RGB")
    except OcrError:
        raise
    except Exception:
        raise OcrError("The image couldn't be read.") from None
    w, h = img.size
    if max(w, h) > OCR_SIDE:
        f = OCR_SIDE / max(w, h)
        img = img.resize((max(1, round(w * f)), max(1, round(h * f))))
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue(), w, h


def read_image(data: bytes, language: str | None = None) -> dict[str, Any]:
    """Text in one image (photo, screenshot, scan). Needs the permission; nothing is stored."""
    if not allowed():
        raise OcrNotAllowed(NOT_ALLOWED)
    png, w, h = normalise(data)
    t = time.perf_counter()
    r = _run(_recognize, png, language)
    log.info("OCR read an image (%d lines, %.2f s)", len(r["lines"]), time.perf_counter() - t)   # never the text
    return {"text": "\n".join(r["lines"]).strip(), "lines": r["lines"], "language": r["language"], "width": w, "height": h,
            "seconds": round(time.perf_counter() - t, 2), "stored": False}


def scanned_pages(texts: list[str]) -> list[int]:
    """Which pages (0-based) have too little text to be anything but a scan. Pure (tested)."""
    return [i for i, t in enumerate(texts) if len((t or "").strip()) < MIN_PAGE_TEXT][:MAX_OCR_PAGES]


def ocr_pdf_pages(data: bytes, texts: list[str], language: str | None = None) -> dict[int, str]:
    """OCR for the scanned pages of a PDF whose text layer is [texts] (one string per page). Returns {page: text} for the
    pages it read; {} when the permission is off or Windows OCR isn't available (those pages are skipped, as before)."""
    pages = scanned_pages(texts)
    if not pages or not allowed() or not status()["available"]:
        return {}
    t = time.perf_counter()
    try:
        out = _run(_ocr_pages, data, pages, language)
    except Exception as e:                                          # a damaged page never loses the rest of the document
        log.warning("OCR of scanned PDF pages failed: %s", type(e).__name__)
        return {}
    log.info("OCR read %d scanned PDF pages (%.1f s)", len(out), time.perf_counter() - t)
    return {i: t for i, t in out.items() if t}
