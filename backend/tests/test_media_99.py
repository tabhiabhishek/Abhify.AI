"""9.9 Multimodal 2.0: the shared media rules (media_core.py) against media_cases.json, and the JS port in Node.
The Kotlin port runs the same cases in Android's MediaCore99Test."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import media_core as mc

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CASES = json.loads((HERE / "data" / "media_cases.json").read_text(encoding="utf-8"))


def test_the_cases_file_is_up_to_date():
    out = subprocess.run([shutil.which("python") or "python", str(HERE / "make_media_cases.py")], capture_output=True, text=True, cwd=ROOT,
                         env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    assert out.returncode == 0, out.stderr
    assert json.loads((HERE / "data" / "media_cases.json").read_text(encoding="utf-8")) == CASES


def test_python_reproduces_every_case():
    for c in CASES["clock"]:
        assert mc.clock(c["seconds"]) == c["clock"]
    for c in CASES["sub_time"]:
        assert (mc.sub_time(c["seconds"]), mc.sub_time(c["seconds"], True)) == (c["srt"], c["vtt"])
    for c in CASES["parse_time"]:
        assert mc.parse_time(c["text"]) == c["seconds"]
    for c in CASES["subtitles"]:
        assert mc.parse_subtitles(c["text"]) == c["segments"]
    for c in CASES["transcripts"]:
        assert mc.parse_transcript(c["text"]) == c["transcript"]
    for c in CASES["lines"]:
        assert mc.rows_from_lines(c["text"]) == c["rows"]
    for c in CASES["cells"]:
        assert mc.rows_from_cells(c["text"]) == c["rows"]
    for c in CASES["texts"]:
        assert mc.rows_from_text(c["text"]) == c["rows"]
    for c in CASES["write"]:
        assert (mc.to_srt(c["segments"]), mc.to_vtt(c["segments"])) == (c["srt"], c["vtt"])
    for c in CASES["sections"]:
        assert mc.sections(c["segments"]) == c["sections"]
    for c in CASES["search"]:
        assert mc.search(c["segments"], c["query"], c["limit"]) == c["matches"]
    for c in CASES["cite"]:
        assert mc.cite(c["source"]) == c["text"]
    for c in CASES["check"]:
        assert mc.check_times(c["text"], c["segments"]) == c["check"]
    for c in CASES["csv"]:
        assert mc.parse_csv(c["text"]) == c["rows"]
    for c in CASES["number"]:
        assert mc.number(c["cell"]) == c["number"]
    for c in CASES["datelike"]:
        assert mc._datelike(c["label"]) == c["datelike"]
    for c in CASES["charts"]:
        assert mc.chart_series(c["rows"], c["kind"], c["max_points"]) == c["chart"]
    for c in CASES["fit"]:
        assert mc.model_fit(c["model"], c["device"]) == c["fit"]
    for c in CASES["best"]:
        assert mc.best_fit(c["models"], c["device"]) == c["best"]
    import transcripts
    for c in CASES["markdown"]:
        assert transcripts.markdown(c["record"]) == c["markdown"]


def test_cases_cover_every_rule():
    assert all(len(v) >= 4 for k, v in CASES.items() if isinstance(v, list)), {k: len(v) for k, v in CASES.items() if isinstance(v, list)}
    kinds = {c["chart"].get("kind") for c in CASES["charts"]}
    assert {"bar", "line", "pie", None} <= kinds
    assert {s["why"] for c in CASES["sections"] for s in c["sections"]} == {"pause", "topic", "length", "end"}
    assert {c["fit"]["where"] for c in CASES["fit"]} == {"cpu", "gpu", None}


def test_js_reproduces_every_case():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    script = """
const m = await import(MEDIAMOD);
const fs = require('fs');
const C = JSON.parse(fs.readFileSync(MEDIACASES, 'utf8'));
const failed = []; let passed = 0;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const ok = (c, w) => { if (c) passed++; else failed.push(w); };
for (const c of C.clock) ok(m.clock(c.seconds) === c.clock, ['clock', c.seconds, m.clock(c.seconds)]);
for (const c of C.sub_time) ok(m.subTime(c.seconds) === c.srt && m.subTime(c.seconds, true) === c.vtt, ['sub_time', c.seconds]);
for (const c of C.parse_time) ok(m.parseTime(c.text) === c.seconds, ['parse_time', c.text, m.parseTime(c.text)]);
for (const c of C.subtitles) ok(same(m.parseSubtitles(c.text), c.segments), ['subtitles', m.parseSubtitles(c.text)]);
for (const c of C.transcripts) ok(same(m.parseTranscript(c.text), c.transcript), ['transcripts', c.text, m.parseTranscript(c.text)]);
for (const c of C.lines) ok(same(m.rowsFromLines(c.text), c.rows), ['lines', c.text, m.rowsFromLines(c.text)]);
for (const c of C.cells) ok(same(m.rowsFromCells(c.text), c.rows), ['cells', c.text, m.rowsFromCells(c.text)]);
for (const c of C.texts) ok(same(m.rowsFromText(c.text), c.rows), ['texts', c.text, m.rowsFromText(c.text)]);
for (const c of C.write) ok(m.toSrt(c.segments) === c.srt && m.toVtt(c.segments) === c.vtt, ['write', m.toSrt(c.segments), m.toVtt(c.segments)]);
for (const c of C.sections) ok(same(m.sections(c.segments), c.sections), ['sections', m.sections(c.segments)]);
for (const c of C.search) ok(same(m.search(c.segments, c.query, c.limit), c.matches), ['search', c.query, m.search(c.segments, c.query, c.limit)]);
for (const c of C.cite) ok(m.cite(c.source) === c.text, ['cite', c.source, m.cite(c.source)]);
for (const c of C.check) ok(same(m.checkTimes(c.text, c.segments), c.check), ['check', c.text, m.checkTimes(c.text, c.segments)]);
for (const c of C.csv) ok(same(m.parseCsv(c.text), c.rows), ['csv', c.text, m.parseCsv(c.text)]);
for (const c of C.number) ok(m.number(c.cell) === c.number, ['number', c.cell, m.number(c.cell)]);
for (const c of C.datelike) ok(m.datelike(c.label) === c.datelike, ['datelike', c.label]);
for (const c of C.charts) ok(same(m.chartSeries(c.rows, c.kind, c.max_points), c.chart), ['chart', c.rows, m.chartSeries(c.rows, c.kind, c.max_points)]);
for (const c of C.fit) ok(same(m.modelFit(c.model, c.device), c.fit), ['fit', c.model, c.device, m.modelFit(c.model, c.device)]);
for (const c of C.best) ok(m.bestFit(c.models, c.device) === c.best, ['best', c.device, m.bestFit(c.models, c.device)]);
const ui = await import(MEDIAUI);
for (const c of C.markdown) ok(ui.markdown(c.record) === c.markdown, ['markdown', c.record.name, ui.markdown(c.record)]);
console.log(JSON.stringify({ passed, failed }));
"""
    script = (script.replace("MEDIAMOD", json.dumps((ROOT / "frontend" / "media-core.js").resolve().as_uri()))
              .replace("MEDIAUI", json.dumps((ROOT / "frontend" / "media-ui.js").resolve().as_uri()))
              .replace("MEDIACASES", json.dumps(str(HERE / "data" / "media_cases.json"))))
    out = subprocess.run([node, "--input-type=commonjs", "-e", f"(async () => {{ {script} }})().catch((e) => {{ console.error(e); process.exit(1); }})"],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.stdout.strip(), out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [], r["failed"][:5]
    assert r["passed"] == sum(len(v) for v in CASES.values() if isinstance(v, list))
