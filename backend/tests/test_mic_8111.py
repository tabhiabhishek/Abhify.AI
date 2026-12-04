"""8.11.1: a microphone that sends only digital silence (seen with Bluetooth earbuds on a Windows laptop) is detected and the
app recovers: the same microphone without voice processing, then another microphone; Bluetooth advice when nothing works.
The behaviour was checked in Chrome with fake devices (see the 8.11.1 notes); here the wiring is pinned."""
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent


def test_8_11_1_silent_microphone_recovery_is_wired():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "const MIC_DEAD = 0.00002;" in app and "async function probeStream(stream, maxMs = 3000)" in app
    body = app[app.index("async function openWorkingMic("):app.index("function stopMeter()")]
    assert body.index("echoCancellation: false, noiseSuppression: false, autoGainControl: false") < body.index("enumerateDevices()")   # raw first, then others
    assert "voice.micOverride = d.deviceId" in body and "voice.micRaw = true" in body and "voice.micDead = label" in body
    assert "const id = voice.micOverride || store.get(VOICE_LS.mic) || '';" in app                  # later opens use what worked
    assert app.count("await openWorkingMic(") == 2                                                 # voice input and Test microphone
    assert "for Bluetooth earbuds:" in app and "Let desktop apps access your microphone" in app
    assert "voice.micOverride = null; voice.micRaw = false; voice.micDead = null;" in app           # choosing a microphone resets it


def test_8_11_1_natural_voice_downloads_use_the_system_proxy_and_offer_import():
    nv = (ROOT / "backend" / "natural_voice.py").read_text(encoding="utf-8")
    assert "urllib.request.urlopen" in nv and "httpx.stream" not in nv                             # urllib honours the Windows proxy
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "/voice/natural/import" in app and "Import downloaded files…" in app
