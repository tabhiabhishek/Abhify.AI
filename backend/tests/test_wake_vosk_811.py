"""8.11 Vosk wake word (Windows app): sound-alike spellings for names the model doesn't know, phrase matching, the verified
download (checksum, safe unpacking), and the local WebSocket the visible page streams to. The real engine was checked
separately with the downloaded files (see the 8.11 report); here the engine is replaced by fakes."""
from __future__ import annotations

import hashlib
import io
import json
import time
import zipfile

import pytest
from pathlib import Path

import wake_vosk as wv

VOCAB = {"hey", "hello", "abby", "abi", "nova", "fy", "fi", "okay", "computer", "druv", "ok"}
known = VOCAB.__contains__


def test_8_11_names_get_a_known_sound_alike():
    assert wv.sound_alike("abhi", known) == "abby"                      # Abhi → abby (the small model has no "abhi")
    assert wv.sound_alike("abhify", known) == "abby fi"                 # two known pieces ("fy" alone was misheard in the real test)
    assert wv.spoken_forms(["Hey Abhify"], known) == {"Hey Abhify": ["hey abby fi", "hey abby fy", "hey abi fi"]}   # a few close spellings
    assert wv.sound_alike("dhruv", known) == "druv"
    assert wv.sound_alike("xqzw", known) is None
    assert wv.spoken(["Hey Abhi", "Hello Abhi", "Hey Xqzw"], known) == {"Hey Abhi": "hey abby", "Hello Abhi": "hello abby", "Hey Xqzw": None}
    assert wv.spoken(["Okay computer"], known) == {"Okay computer": "okay computer"}


def test_8_11_a_result_matches_only_a_whole_phrase_with_enough_confidence():
    r = {"text": "hey abby", "result": [{"word": "hey", "conf": 0.9}, {"word": "abby", "conf": 0.8}]}
    assert wv.match(r, ["hey abby"], 0.7) == "hey abby"
    assert wv.match(r, ["hey abby"], 0.9) is None                         # low sensitivity needs more confidence
    assert wv.match({"text": "hey abbyx"}, ["hey abby"], 0.5) is None
    assert wv.match({"text": "[unk] hey abby"}, ["hey abby"], 0.5) == "hey abby"
    assert wv.match({"text": ""}, ["hey abby"], 0.1) is None


def _zip(files: dict[str, bytes]) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    return b.getvalue()


def _install(monkeypatch, model_files: dict[str, bytes], engine_sha: str | None = None):
    whl = _zip({f"vosk/{d}": b"dll" for d in wv.DLLS} | {"vosk/__init__.py": b"print('never used')"})
    mz = _zip(model_files)
    monkeypatch.setitem(wv.FILES, "engine", {**wv.FILES["engine"], "sha256": engine_sha or hashlib.sha256(whl).hexdigest(), "bytes": len(whl)})
    monkeypatch.setitem(wv.FILES, "model", {**wv.FILES["model"], "sha256": hashlib.sha256(mz).hexdigest(), "bytes": len(mz)})
    data = {wv.FILES["engine"]["url"]: whl, wv.FILES["model"]["url"]: mz}
    wv.download(lambda url, timeout=60: io.BytesIO(data[url]))
    for _ in range(200):
        if wv.status()["download"]["state"] != "downloading":
            break
        time.sleep(0.02)
    return wv.status()


def test_8_11_download_is_checked_and_unpacked_safely(data_root, monkeypatch):
    st = _install(monkeypatch, {"m/am/final.mdl": b"x", "m/conf/model.conf": b"y"})
    assert st["download"]["state"] == "done" and st["installed"]
    assert sorted(p.name for p in (wv.home() / "lib").iterdir()) == sorted(wv.DLLS)          # only the DLLs; no Python code kept
    assert not (wv.home() / ".download").exists()                                            # the archives are deleted
    wv.remove()
    st = _install(monkeypatch, {"m/am/final.mdl": b"x"}, engine_sha="0" * 64)
    assert st["download"]["state"] == "error" and "checksum" in st["download"]["error"] and not st["installed"]
    st = _install(monkeypatch, {"m/am/final.mdl": b"x", "m/../../evil.txt": b"!"})
    assert st["download"]["state"] == "error" and "unsafe path" in st["download"]["error"] and not st["installed"]
    assert not (wv.home().parent / "evil.txt").exists()


class FakeSession:
    def __init__(self, phrases, sensitivity="medium"):
        self.forms = {"hey abby": phrases[0]}; self.n = 0

    def feed(self, pcm):
        self.n += 1
        return "Hey Abhi" if pcm == b"WAKE" else None

    def close(self):
        pass


def test_8_11_page_stream_detects_and_pauses(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import identity
    import main
    import wakeword
    from version import __version__
    monkeypatch.setattr(wv, "installed", lambda: True)
    monkeypatch.setattr(wv, "Session", FakeSession)
    monkeypatch.setattr(identity, "current", lambda prefs=None: "Abhi")
    c = TestClient(main.app)
    with c.websocket_connect("/voice/wake/stream") as ws:                 # off: the page is told to stop
        assert ws.receive_json() == {"type": "stopped", "why": "off"}
    r = c.put("/voice/wake", json={"enabled": True, "confirm": True, "engine": "vosk"})
    assert r.status_code == 200 and r.json()["settings"]["engine"] == "vosk" and r.json()["settings"]["confirmed_version"] == __version__
    wakeword.ENGINE.heartbeat(True)
    assert wakeword.ENGINE.wanted() == (False, "off")                     # the Windows recognizer never runs with Vosk
    assert c.get("/voice/wake?visible=1").json()["state"] == "starting"
    with c.websocket_connect("/voice/wake/stream") as ws:
        assert ws.receive_json()["type"] == "ready"
        assert wakeword.ENGINE.vosk_live == 1 and c.get("/voice/wake?visible=1").json()["state"] == "listening"
        ws.send_bytes(b"\x00" * 3200); ws.send_bytes(b"WAKE")
        ev = ws.receive_json()
        assert ev["type"] == "wake" and ev["phrase"] == "Hey Abhi" and ev["engine"] == "vosk"
    assert wakeword.ENGINE.vosk_live == 0
    st = c.get("/voice/wake?visible=1").json()
    assert st["detection"]["phrase"] == "Hey Abhi" and st["state"] == "paused"                 # pauses after a detection
    with c.websocket_connect("/voice/wake/stream") as ws:
        assert ws.receive_json() == {"type": "stopped", "why": "paused"}
    with c.websocket_connect("/voice/wake/stream?test=true") as ws:     # "Test my wake phrase" works while paused, records nothing
        assert ws.receive_json()["type"] == "ready"; ws.send_bytes(b"WAKE")
        assert ws.receive_json() == {"type": "wake", "phrase": "Hey Abhi"}
    assert c.get("/voice/wake").json()["detection"]["id"] == st["detection"]["id"]
    with pytest.raises(Exception):                                        # another website can't open the stream
        with c.websocket_connect("/voice/wake/stream", headers={"origin": "http://evil.example"}) as ws:
            ws.receive_json()
    assert c.post("/voice/wake/vosk/download", json={}).status_code == 400   # the download needs the owner's confirmation
    wakeword.ENGINE.resume()
    c.put("/voice/wake", json={"enabled": False})


def test_8_11_android_cases_are_current():
    """The Android port (WakeForms.kt) is checked against these recorded cases; they must match the Windows rule."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    import make_wakeforms_cases as m
    saved = json.loads((Path(__file__).parent / "data" / "wakeforms_cases.json").read_text(encoding="utf-8"))
    known = set(saved["vocab"]).__contains__
    assert saved["vocab"] == m.VOCAB
    assert [c["forms"] for c in saved["cases"]] == [wv.spoken_forms([n], known).get(n, []) if n else [] for n in m.NAMES]
