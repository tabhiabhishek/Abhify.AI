"""9.9 dev.3: the Transcripts page (frontend/media-ui.js) in Node: imported files become the same records on the Web as on
Windows, its .md export is byte-identical to the Windows app's (transcripts.markdown) and imports back with the same times;
the page is wired into the app (launcher, quick search, offline shell) and the speech language choice reaches every mic."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FRONT = ROOT / "frontend"

SRT = ("1\n00:00:01,000 --> 00:00:04,000\nRetrieval augmented generation\n\n2\n00:00:50,000 --> 00:01:02,000\nranks passages\n\n"
       "3\n00:01:30,000 --> 00:01:34,000\nCooking pasta needs salted water\n")


def _node(script: str) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    mod = json.dumps((FRONT / "media-ui.js").resolve().as_uri())
    out = subprocess.run([node, "--input-type=module", "-e", f"const m = await import({mod});\n{script}"], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_imported_files_and_markdown_match_the_windows_app():
    import transcripts
    r = _node(f"""
const srt = m.fromText('talk.srt', {json.dumps(SRT)}, 1000);
const txt = m.fromText('notes.txt', 'First\\n\\nSecond', 1000);
const again = m.fromText('again.md', m.markdown(srt), 1000);
console.log(JSON.stringify({{ srt, txt, md: m.markdown(srt), txtMd: m.markdown(txt), again, empty: m.fromText('x.txt', '  '),
  base: m.baseName('a/b: c?  d'), long: m.baseName('x'.repeat(200)).length }}));""")
    srt = r["srt"]
    assert srt["name"] == "talk" and srt["format"] == "srt" and srt["timed"] and srt["duration"] == 94 and len(srt["id"]) == 32
    rec = {**srt, "language": None}
    assert r["md"] == transcripts.markdown(rec)                                          # same file from both apps
    assert [s["start"] for s in r["again"]["segments"]] == [1, 50, 90] and r["again"]["format"] == "timed_text"
    assert r["txt"]["timed"] is False and [s["text"] for s in r["txt"]["segments"]] == ["First", "Second"]
    assert r["txtMd"] == transcripts.markdown({**r["txt"]})
    assert r["empty"] is None and r["base"] == "a b c d" and r["long"] == 80


def test_the_page_is_wired_in_and_works_offline():
    sw = (FRONT / "sw.js").read_text(encoding="utf-8")
    assert "'./media-ui.js'" in sw and "'./media-core.js'" in sw and "'/transcripts'" in sw
    html = (FRONT / "index.html").read_text(encoding="utf-8")
    for el in ('id="transcriptsSheet"', 'id="trFile"', 'data-go="transcripts"', 'id="mediaLang"', 'id="mediaScenes"', 'id="mediaDescribe"', 'id="setSpeechLang"'):
        assert el in html, el
    app = (FRONT / "app.js").read_text(encoding="utf-8")
    assert "transcripts: () => openTranscripts()" in app and "transcriptsSheet: 'openTranscripts'" in app and "data-media=\"keep\"" in app
    ui = (FRONT / "media-ui.js").read_text(encoding="utf-8")
    assert "const CELL = 'media.transcripts.local'" in ui and "localStorage" not in ui.split("*/", 1)[1]   # the Web store goes through store.*


def test_the_speech_language_reaches_every_microphone():
    app = (FRONT / "app.js").read_text(encoding="utf-8")
    study = (FRONT / "study-ui.js").read_text(encoding="utf-8")
    assert "voice.rec.lang = speechLang().browser" in app and app.count("form.append('language', speechLang().whisper)") == 2
    assert "r.lang = speechLang().browser" in study and "r.lang = 'en-US'" not in study                  # Study's mic was fixed to en-US
    assert "form.append('language', speechLang().whisper)" in study


def test_web_search_finds_transcript_lines_with_times():
    r = _node(f"""
const rec = m.fromText('talk.srt', {json.dumps(SRT)}, 1000);
globalThis.store = {{ json: () => ({{ schema: 1, items: [rec] }}) }};
console.log(JSON.stringify({{ hits: m.searchLocal('salted water'), none: m.searchLocal('nothing here'), id: rec.id }}));""")
    assert r["none"] == [] and len(r["hits"]) == 1
    h = r["hits"][0]
    assert h["kind"] == "transcript" and h["title"] == "talk, 01:30" and h["start"] == 90 and h["ref"] == f"{r['id']}@90"
    app = (FRONT / "app.js").read_text(encoding="utf-8")
    assert "cm.allows('search.transcripts.local')" in app and "transcript: 'Transcript'" in app      # behind its own permission
