"""9.9 Multimodal 2.0: shared media rules (the reference). Ported to frontend/media-core.js and Android media/MediaCore.kt;
backend/tests/data/media_cases.json (from tests/make_media_cases.py) pins all three. Pure functions, no I/O.

- Times: one clock format for transcripts and citations ("12:40", "1:02:03"), plus SRT and WebVTT times.
- Subtitles: read .srt and .vtt into timed segments (start and end in seconds, text) and write them back.
- Sections: a transcript is split at long pauses and topic changes (word overlap, no model), each with a title.
- Search inside a transcript: every segment holding all the words (or the quoted phrase), with its time.
- Citations: one source reference for every kind (document page, transcript or video time, image text) and a check
  that each time an answer cites exists in the transcript.
- Charts from data: CSV text into rows, and rows into a bar, line or pie series with a text summary.
- Model fit: whether a vision, speech or chat model fits this device (memory, GPU memory, disk), with the reason.
Numbers are rounded half up in every language (Python's round() would round half to even).
"""
from __future__ import annotations

import re
from typing import Any

SECTION_PAUSE = 4.0          # seconds of silence that may start a new section
SECTION_MIN = 60.0           # a section lasts at least this long ...
SECTION_MAX = 600.0          # ... and at most this long (a break is forced at the next segment)
TOPIC_WINDOW = 3             # segments compared on each side of a possible topic change
TOPIC_OVERLAP = 0.1          # below this word overlap the topic is taken to have changed
TITLE_MAX = 60
SEARCH_LIMIT = 50
TRANSCRIPT_MAX_SEGMENTS = 20000   # an imported transcript keeps at most this many lines
CITE_TOLERANCE = 2.0         # seconds around a segment that still count as "said there"
CSV_MAX_ROWS = 500
CHART_MAX_POINTS = 50
CHART_MAX_SERIES = 4
DISK_HEADROOM_GB = 1.0
RAM_HEADROOM_GB = 2.0        # memory left for the system and other apps
RAM_COMFORT_GB = 4.0

STOP = frozenset("""the and for are but not you your with this that from have has had was were will would can could should
there their they them then than what when where which who why how all any into out about over also just very more most
some such only own same too here hai hain kya aur bhi yeh woh nahi mein main toh""".split())
_MONTH = re.compile(r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?([ '-]?\d{2,4})?$")
_WORD = re.compile(r"[a-z0-9ऀ-ॿ]+")
_TAG = re.compile(r"<[^>]*>|\{\\[^}]*\}")
_TIME = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:[.,](\d{1,3}))?$")
_CITED = re.compile(r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?![\d:])")
_SENT = re.compile(r"[.?!।](?:\s|$)")
_T = r"(?:\d+:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?"
_STAMP = re.compile(r"^(?:\[(" + _T + r")\]\s*[-–—:]?\s*|(" + _T + r")(?:\s*[-–—:]\s*|\s+|$))(.*)$")   # "[12:40] text", "0:12 - text", "0:12"
_DATE = re.compile(r"^(\d{4}([-/.]\d{1,2}([-/.]\d{1,2})?)?|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|q[1-4]( \d{4})?|\d{4} ?q[1-4])$")
_GROUPED = re.compile(r"^-?(\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})+,\d{3})(\.\d+)?$")     # 1,234,567 or Indian 12,34,567
_PLAIN = re.compile(r"^-?(\d+(\.\d*)?|\.\d+)$")
_CELL_GAP = re.compile(r"\t| {2,}")
_OCR_COMMA = re.compile(r"(\d) ,(\d)")
_CELL_REF = re.compile(r"^([A-Z]{1,3})\d+=(.*)$", re.S)


def _num_text(x: float) -> str:
    """At most one decimal, no trailing ".0": 4 -> "4", 4.25 -> "4.3", -0.04 -> "0"."""
    v = int(abs(x) * 10 + 0.5)
    sign = "-" if x < 0 and v else ""
    return f"{sign}{v // 10}" if v % 10 == 0 else f"{sign}{v // 10}.{v % 10}"


def words(text: str) -> list[str]:
    return _WORD.findall(str(text or "").lower())


def _content(text: str) -> set[str]:
    return {w for w in words(text) if len(w) >= 3 and w not in STOP}


def _clean(text: str) -> str:
    t = _TAG.sub("", str(text or ""))
    for a, b in (("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&#39;", "'"), ("&amp;", "&")):
        t = t.replace(a, b)
    return " ".join(t.split())


# ---------------------------------------------------------------- times
def clock(seconds: float) -> str:
    """"12:40" or "1:02:03" (whole seconds, rounded down, as transcript stamps are)."""
    s = max(0, int(seconds or 0))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def sub_time(seconds: float, vtt: bool = False) -> str:
    """"00:01:02,500" (SRT) or "00:01:02.500" (WebVTT)."""
    ms = max(0, int(float(seconds or 0) * 1000 + 0.5))
    return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d}{'.' if vtt else ','}{ms % 1000:03d}"


def parse_time(text: str) -> float | None:
    """"12:40", "1:02:03", "00:01:02,500" or "01:02.5" in seconds; None when it isn't a time."""
    m = _TIME.match(str(text or "").strip())
    if not m:
        return None
    h, mi, s, frac = m.groups()
    if int(s) > 59 or (h is not None and int(mi) > 59):
        return None
    ms = int((frac or "0").ljust(3, "0"))
    return (int(h or 0) * 3600 + int(mi) * 60 + int(s)) + ms / 1000


# ---------------------------------------------------------------- subtitles
def parse_subtitles(text: str) -> list[dict[str, Any]]:
    """Timed segments from .srt or .vtt text, in time order. Cue numbers, settings, styling tags, NOTE/STYLE/REGION
    blocks and empty cues are left out; a cue's lines are joined with spaces."""
    t = str(text or "").replace("\uFEFF", "").replace("\r\n", "\n").replace("\r", "\n")
    out: list[dict[str, Any]] = []
    for block in re.split(r"\n[ \t]*\n", t):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        i = next((k for k, ln in enumerate(lines) if "-->" in ln), None)
        if i is None:
            continue
        a, _, b = lines[i].partition("-->")
        start, end = parse_time(a), parse_time((b.strip().split() or [""])[0])
        body = _clean(" ".join(lines[i + 1:]))
        if start is None or end is None or not body:
            continue
        out.append({"start": start, "end": max(start, end), "text": body})
    return sorted(out, key=lambda s: s["start"])


def parse_transcript(text: str) -> dict[str, Any]:
    """A transcript from an imported file: {"format", "timed", "segments"}.
    - "srt" / "vtt": subtitle cues;
    - "timed_text": lines that start with a time ("[12:40] text", "0:12 - text", or a time alone with the text on the
      next lines), as Abhify's own .md export and copied video transcripts have; each line ends where the next starts;
    - "text": no times: one segment per paragraph (per line when there is one paragraph), with start and end 0.
    At most TRANSCRIPT_MAX_SEGMENTS segments are kept."""
    t = str(text or "").replace("﻿", "").replace("\r\n", "\n").replace("\r", "\n")
    if "-->" in t:
        subs = parse_subtitles(t)
        if subs:
            return {"format": "vtt" if t.lstrip().startswith("WEBVTT") else "srt", "timed": True, "segments": subs[:TRANSCRIPT_MAX_SEGMENTS]}
    timed: list[dict[str, Any]] = []
    for line in t.split("\n"):
        ln = line.strip()
        if not ln:
            continue
        m = _STAMP.match(ln)
        start = parse_time(m.group(1) or m.group(2)) if m else None
        if start is not None:
            timed.append({"start": start, "end": start, "text": _clean(m.group(3))})
        elif timed:
            timed[-1]["text"] = (timed[-1]["text"] + " " + _clean(ln)).strip()
    timed = sorted((x for x in timed if x["text"]), key=lambda x: x["start"])
    if len(timed) >= 2:
        for i in range(len(timed) - 1):
            timed[i]["end"] = max(timed[i]["start"], timed[i + 1]["start"])
        return {"format": "timed_text", "timed": True, "segments": timed[:TRANSCRIPT_MAX_SEGMENTS]}
    paras = [c for c in (_clean(b) for b in re.split(r"\n[ \t]*\n", t)) if c]
    if len(paras) == 1:
        paras = [c for c in (_clean(ln) for ln in t.split("\n")) if c]
    return {"format": "text", "timed": False,
            "segments": [{"start": 0.0, "end": 0.0, "text": c} for c in paras[:TRANSCRIPT_MAX_SEGMENTS]]}


def to_srt(segments: list[dict[str, Any]]) -> str:
    blocks = [f"{i}\n{sub_time(s['start'])} --> {sub_time(s['end'])}\n{_flat(s['text'])}" for i, s in enumerate(_usable(segments), 1)]
    return "\n\n".join(blocks) + "\n" if blocks else ""


def to_vtt(segments: list[dict[str, Any]]) -> str:
    blocks = [f"{sub_time(s['start'], True)} --> {sub_time(s['end'], True)}\n{_vtt_text(s['text'])}" for s in _usable(segments)]
    return "WEBVTT\n\n" + "\n\n".join(blocks) + ("\n" if blocks else "")


def _flat(text: str) -> str:
    return " ".join(str(text or "").split())


def _vtt_text(text: str) -> str:
    return _flat(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _usable(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [s for s in segments or [] if _flat(s.get("text", ""))]


# ---------------------------------------------------------------- sections and search
def _title(text: str) -> str:
    t = " ".join(str(text or "").split())
    m = _SENT.search(t)
    if m:
        t = t[:m.start() + 1]
    if len(t) <= TITLE_MAX:
        return t
    cut = t[:TITLE_MAX - 1]
    sp = cut.rfind(" ")
    return (cut[:sp] if sp > TITLE_MAX // 2 else cut).rstrip(" ,;:") + "…"


def _overlap(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> float:
    wa = set().union(*[_content(s["text"]) for s in a]) if a else set()
    wb = set().union(*[_content(s["text"]) for s in b]) if b else set()
    if not wa or not wb:
        return 1.0
    return len(wa & wb) / len(wa | wb)


def sections(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sections of a transcript: a new one starts at a segment after a pause of SECTION_PAUSE seconds or a topic change,
    once the current section is at least SECTION_MIN long; after SECTION_MAX a new one always starts."""
    segs = _usable(segments)
    if not segs:
        return []
    out: list[dict[str, Any]] = []
    first = 0
    for i in range(1, len(segs)):
        length = segs[i - 1]["end"] - segs[first]["start"]
        if length < SECTION_MIN:
            continue
        pause = segs[i]["start"] - segs[i - 1]["end"] >= SECTION_PAUSE
        topic = (i - first >= TOPIC_WINDOW and len(segs) - i >= TOPIC_WINDOW
                 and _overlap(segs[i - TOPIC_WINDOW:i], segs[i:i + TOPIC_WINDOW]) < TOPIC_OVERLAP)
        if pause or topic or length >= SECTION_MAX:
            out.append(_section(segs, first, i - 1, "pause" if pause else "topic" if topic else "length"))
            first = i
    out.append(_section(segs, first, len(segs) - 1, "end"))
    return out


def _section(segs: list[dict[str, Any]], a: int, b: int, why: str) -> dict[str, Any]:
    return {"start": segs[a]["start"], "end": segs[b]["end"], "first": a, "last": b, "title": _title(segs[a]["text"]),
            "time": clock(segs[a]["start"]), "why": why}


def search(segments: list[dict[str, Any]], query: str, limit: int = SEARCH_LIMIT) -> list[dict[str, Any]]:
    """Segments holding every word of the query (a "quoted phrase" must appear as written), with their time."""
    q = str(query or "").strip()
    phrases = [" ".join(words(p)) for p in re.findall(r'"([^"]+)"', q)]
    rest = words(re.sub(r'"[^"]*"', " ", q))
    phrases = [p for p in phrases if p]
    if not phrases and not rest:
        return []
    out = []
    for i, s in enumerate(segments or []):
        ws = words(s.get("text", ""))
        joined = " " + " ".join(ws) + " "
        if all(w in ws for w in rest) and all(f" {p} " in joined for p in phrases):
            out.append({"index": i, "start": s["start"], "time": clock(s["start"]), "text": _clean(s["text"])})
            if len(out) >= limit:
                break
    return out


# ---------------------------------------------------------------- citations
def cite(source: dict[str, Any]) -> str:
    """"report.pdf, page 3", "lecture.mp4, 12:40", "lecture.mp4, scene at 12:40" or "photo.png, image text"."""
    name = str(source.get("name") or "Untitled").strip() or "Untitled"
    kind = source.get("kind") or "document"
    start = source.get("start")
    if kind == "image_text":
        return f"{name}, image text"
    if kind == "video_scene" and start is not None:
        return f"{name}, scene at {clock(start)}"
    if kind in ("transcript", "video_scene") and start is not None:
        return f"{name}, {clock(start)}"
    if source.get("page") is not None:
        return f"{name}, page {int(source['page'])}"
    return name


def cited_times(text: str) -> list[float]:
    """Every clock time ("12:40", "1:02:03") an answer mentions, in order, without repeats."""
    out: list[float] = []
    for h, m, s in _CITED.findall(str(text or "")):
        if int(s) > 59 or (h and int(m) > 59):
            continue
        v = float(int(h or 0) * 3600 + int(m) * 60 + int(s))
        if v not in out:
            out.append(v)
    return out


def check_times(text: str, segments: list[dict[str, Any]], tolerance: float = CITE_TOLERANCE) -> dict[str, Any]:
    """Whether every time an answer cites falls inside (or within [tolerance] of) a transcript segment."""
    cited = cited_times(text)
    missing = [t for t in cited if not any(s["start"] - tolerance <= t <= s["end"] + tolerance for s in segments or [])]
    return {"ok": not missing, "cited": cited, "missing": missing}


# ---------------------------------------------------------------- charts from data
def parse_csv(text: str, max_rows: int = CSV_MAX_ROWS) -> list[list[str]]:
    """Rows of a CSV (comma, semicolon or tab, picked from the first line), with "quoted" cells; empty lines left out."""
    t = str(text or "").replace("\uFEFF", "").replace("\r\n", "\n").replace("\r", "\n")
    first = t.split("\n", 1)[0]
    counts = {d: _count_outside_quotes(first, d) for d in (",", ";", "\t")}
    delim = max((",", ";", "\t"), key=lambda d: (counts[d], d == ","))
    rows: list[list[str]] = []
    row: list[str] = []
    cell: list[str] = []
    quoted = False
    i = 0
    while i < len(t):
        c = t[i]
        if quoted:
            if c == '"':
                if i + 1 < len(t) and t[i + 1] == '"':
                    cell.append('"')
                    i += 1
                else:
                    quoted = False
            else:
                cell.append(c)
        elif c == '"' and not "".join(cell).strip():
            cell = []
            quoted = True
        elif c == delim:
            row.append("".join(cell).strip())
            cell = []
        elif c == "\n":
            row.append("".join(cell).strip())
            if any(row):
                rows.append(row)
                if len(rows) >= max_rows:
                    return rows
            row, cell = [], []
        else:
            cell.append(c)
        i += 1
    row.append("".join(cell).strip())
    if any(row) and len(rows) < max_rows:
        rows.append(row)
    return rows


def _count_outside_quotes(line: str, d: str) -> int:
    n, q = 0, False
    for c in line:
        if c == '"':
            q = not q
        elif c == d and not q:
            n += 1
    return n


def number(cell: Any) -> float | None:
    """A number from a table cell: "1,250", "1,00,000", "₹ 400", "12.5%", "-3" or "(40)"; None when it isn't one."""
    s = str(cell if cell is not None else "").strip()
    neg = s.startswith("(") and s.endswith(")")
    if neg:
        s = s[1:-1]
    for ch in ("₹", "$", "€", "£", "%", " ", " "):
        s = s.replace(ch, "")
    if s.lower().startswith("rs."):
        s = s[3:]
    if _GROUPED.match(s):
        s = s.replace(",", "")
    if not _PLAIN.match(s):
        return None
    v = float(s)
    return -v if neg else v


def rows_from_lines(text: str, max_rows: int = CSV_MAX_ROWS) -> list[list[str]]:
    """Table rows from text read out of an image or pasted: cells split at tabs or runs of 2+ spaces; a line in one piece
    is split into its label and the numbers at its end ("Jan 1,250 980" -> ["Jan", "1,250", "980"]); a first line
    without numbers is a header split at spaces. OCR's "1 ,250" is joined back to "1,250"."""
    rows: list[list[str]] = []
    for line in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        ln = _OCR_COMMA.sub(r"\1,\2", line.strip())
        if not ln:
            continue
        cells = [c.strip() for c in _CELL_GAP.split(ln) if c.strip()]
        if len(cells) < 2:
            toks = ln.split()
            k = len(toks)
            while k > 0 and number(toks[k - 1]) is not None:
                k -= 1
            if k < len(toks):
                cells = ([" ".join(toks[:k])] if k else []) + toks[k:]
            elif not rows and len(toks) > 1:
                cells = toks
            else:
                cells = [ln]
        rows.append(cells)
        if len(rows) >= max_rows:
            break
    return rows


def rows_from_cells(text: str, max_rows: int = CSV_MAX_ROWS) -> list[list[str]]:
    """Table rows from a workbook as Abhify reads it ("A1=Month | B1=Sales" per row; a "[Sheet: name]" line starts a
    sheet): the first sheet only, each value in its column (empty cells kept as "")."""
    rows: list[list[str]] = []
    sheets = 0
    for line in str(text or "").replace("\r\n", "\n").split("\n"):
        if line.startswith("[Sheet:"):
            sheets += 1
            if sheets > 1:
                break
            continue
        cells: dict[int, str] = {}
        for part in line.split(" | "):
            m = _CELL_REF.match(part.strip())
            if m:
                col = 0
                for ch in m.group(1):
                    col = col * 26 + ord(ch) - 64
                cells[col - 1] = m.group(2).strip()
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
            if len(rows) >= max_rows:
                break
    return rows


def rows_from_text(text: str, max_rows: int = CSV_MAX_ROWS) -> list[list[str]]:
    """Pasted text or a .txt file: CSV only when the first line has no digits (a header) and every row then has the same
    number of columns (2 or more); otherwise rows_from_lines, so "Jan 1,250" stays one number."""
    t = str(text or "")
    lines = [ln for ln in t.replace("\r\n", "\n").replace("\r", "\n").split("\n") if ln.strip()]
    if lines and "\t" not in t and not re.search(r"\d", lines[0]):
        rows = parse_csv(t, max_rows)
        if len(rows) >= 2 and len(rows[0]) >= 2 and all(len(r) == len(rows[0]) for r in rows):
            return rows
    return rows_from_lines(t, max_rows)


def _datelike(label: str) -> bool:
    s = str(label or "").strip().lower()
    return bool(_DATE.match(s) or _MONTH.match(s))


def chart_series(rows: list[list[Any]], kind: str | None = None, max_points: int = CHART_MAX_POINTS) -> dict[str, Any]:
    """A chart from table rows: labels from the first mostly-text column, up to CHART_MAX_SERIES number columns.
    Line when the labels are dates or months (and there are at least 3), else bar; pie only when asked for, with one
    series and no negative values. Returns {"error": "no_numbers"} when no column holds numbers."""
    rows = [[str(c if c is not None else "").strip() for c in r] for r in rows or [] if any(str(c or "").strip() for c in r)]
    if not rows:
        return {"error": "no_numbers"}
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    header = len(rows) > 1 and any(number(c) is None and c for c in rows[0][1:]) and any(number(c) is not None for c in rows[1])
    names = rows[0] if header else [f"Column {i + 1}" for i in range(width)]
    data = rows[1:] if header else rows

    def numeric(col: int) -> bool:
        cells = [r[col] for r in data if r[col]]
        return bool(cells) and sum(number(c) is not None for c in cells) >= 0.8 * len(cells)

    label_col = next((c for c in range(width) if not numeric(c)), None)
    if label_col is None and width > 1 and sum(_datelike(r[0]) for r in data) >= 0.8 * len(data):
        label_col = 0                                                      # years or dates in the first column are labels
    num_cols = [c for c in range(width) if c != label_col and numeric(c)][:CHART_MAX_SERIES]
    if not num_cols:
        return {"error": "no_numbers"}
    kept = [r for r in data if any(number(r[c]) is not None for c in num_cols)]
    skipped = len(data) - len(kept)
    truncated = len(kept) > max_points
    kept = kept[:max_points]
    labels = [(r[label_col] if label_col is not None else str(i + 1)) or str(i + 1) for i, r in enumerate(kept)]
    series = [{"name": names[c] or f"Column {c + 1}", "values": [number(r[c]) for r in kept]} for c in num_cols]
    dated = len(labels) >= 3 and sum(_datelike(x) for x in labels) >= 0.8 * len(labels)
    pie_ok = len(series) == 1 and all((v or 0) >= 0 for v in series[0]["values"]) and any(v for v in series[0]["values"])
    if kind == "pie" and pie_ok:
        k = "pie"
    elif kind in ("bar", "line"):
        k = kind
    else:
        k = "line" if dated else "bar"
    out = {"kind": k, "labels": labels, "series": series, "label_name": names[label_col] if label_col is not None else "",
           "truncated": truncated, "skipped": skipped}
    out["text"] = chart_text(out)
    return out


def chart_text(chart: dict[str, Any]) -> str:
    """A one-line summary of a chart for screen readers: highest and lowest of the first series."""
    labels, series = chart["labels"], chart["series"]
    what = {"bar": "Bar chart", "line": "Line chart", "pie": "Pie chart"}[chart["kind"]]
    names = ", ".join(s["name"] for s in series)
    by = f" by {chart['label_name']}" if chart.get("label_name") else ""
    vals = [(v, i) for i, v in enumerate(series[0]["values"]) if v is not None]
    if not vals:
        return f"{what} of {names}{by}: no values."
    hi = max(vals, key=lambda p: (p[0], -p[1]))
    lo = min(vals, key=lambda p: (p[0], p[1]))
    n = len(labels)
    return (f"{what} of {names}{by}, {n} point{'s' if n != 1 else ''}: highest {labels[hi[1]]} ({_num_text(hi[0])}), "
            f"lowest {labels[lo[1]]} ({_num_text(lo[0])}).")


# ---------------------------------------------------------------- model fit
def model_fit(model: dict[str, Any], device: dict[str, Any]) -> dict[str, Any]:
    """Whether a model fits this device. model: memory_gb (working memory), download_gb, installed. device: ram_gb,
    vram_gb (largest GPU, 0 if none), disk_free_gb (None when unknown). A model that doesn't fit is never recommended."""
    need = float(model.get("memory_gb") or 0)
    ram = float(device.get("ram_gb") or 0)
    vram = float(device.get("vram_gb") or 0)
    disk = device.get("disk_free_gb")
    if not model.get("installed") and disk is not None:
        want = float(model.get("download_gb") or 0) + DISK_HEADROOM_GB
        if float(disk) < want:
            return {"fits": False, "comfortable": False, "where": None,
                    "reason": f"Needs {_num_text(want)} GB of free disk space; this device has {_num_text(float(disk))} GB."}
    if vram >= need > 0:
        return {"fits": True, "comfortable": True, "where": "gpu", "reason": f"Runs on the graphics card ({_num_text(vram)} GB)."}
    if ram >= need + RAM_HEADROOM_GB:
        comfy = ram >= need + RAM_COMFORT_GB
        return {"fits": True, "comfortable": comfy, "where": "cpu",
                "reason": f"Runs in memory ({_num_text(ram)} GB){'' if comfy else '; other apps may slow down while it runs'}."}
    return {"fits": False, "comfortable": False, "where": None,
            "reason": f"Needs about {_num_text(need + RAM_HEADROOM_GB)} GB of memory; this device has {_num_text(ram)} GB."}


def best_fit(models: list[dict[str, Any]], device: dict[str, Any]) -> str | None:
    """The first model (in the given order of preference) that fits comfortably, else the first that fits, else None."""
    fits = [(m, model_fit(m, device)) for m in models or []]
    for want in ("comfortable", "fits"):
        for m, f in fits:
            if f[want]:
                return m.get("name")
    return None
