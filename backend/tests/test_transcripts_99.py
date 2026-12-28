"""9.9 dev.3 (Windows): the transcript library (D7: text and times only, behind media.transcripts.local, undecided until
chosen) and video scenes (D9: keyframes only, off by default). Everything runs in a temporary data folder."""
import json

import pytest

SRT = ("1\n00:00:01,000 --> 00:00:04,000\nRetrieval augmented generation finds passages\n\n"
       "2\n00:00:05,000 --> 00:00:09,000\nwith vector search and embeddings\n\n"
       "3\n00:00:50,000 --> 00:01:02,000\nand ranks them by similarity\n\n"
       "4\n00:01:30,000 --> 00:01:34,000\nCooking pasta needs salted water\n")


def _client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app)


def _allow(on=True):
    import consent
    consent.set_grant("media.transcripts.local", on)


def test_the_permission_is_offered_everywhere_and_undecided(migrated):
    import consent
    import transcripts
    assert consent.CELLS["media.transcripts.local"] == ("windows", "android", "web")
    assert consent.LABELS["media.transcripts.local"]["title"] == "Keep transcripts you save"
    assert "media.transcripts.local" in consent.view()["undecided"] and transcripts.allowed() is False
    c = _client()
    assert c.get("/transcripts").json() == {"allowed": False, "items": []}
    r = c.post("/transcripts/import", files={"file": ("talk.srt", SRT.encode(), "text/plain")})
    assert r.status_code == 403 and "Privacy Center" in r.json()["detail"]
    r = c.post("/transcripts", json={"name": "talk.mp3", "segments": [{"start": 0, "end": 2, "text": "Hello"}]})
    assert r.status_code == 403
    assert not transcripts.folder().exists() or not list(transcripts.folder().iterdir())        # nothing kept


def test_import_view_search_export_rename_delete(migrated):
    import transcripts
    _allow()
    c = _client()
    s = c.post("/transcripts/import", files={"file": ("talk.srt", SRT.encode(), "text/plain")}).json()
    assert s["name"] == "talk" and s["source"] == "import" and s["format"] == "srt" and s["timed"] and s["segments"] == 4
    items = c.get("/transcripts").json()
    assert items["allowed"] and [x["id"] for x in items["items"]] == [s["id"]]
    rec = c.get(f"/transcripts/{s['id']}").json()
    assert rec["segments"][3] == {"start": 90.0, "end": 94.0, "text": "Cooking pasta needs salted water"}
    assert [x["time"] for x in rec["sections"]] == ["00:01", "01:30"]                            # a long pause starts a section
    m = c.get(f"/transcripts/{s['id']}/search", params={"q": "vector"}).json()["matches"]
    assert [(x["time"], x["index"]) for x in m] == [("00:05", 1)]
    r = c.get(f"/transcripts/{s['id']}/export", params={"fmt": "vtt"})
    assert r.status_code == 200 and r.text.startswith("WEBVTT") and "attachment" in r.headers["content-disposition"]
    md = c.get(f"/transcripts/{s['id']}/export", params={"fmt": "md"}).text
    assert "[01:30] Cooking pasta needs salted water" in md and "_Sections: 00:01" in md
    again = c.post("/transcripts/import", files={"file": ("again.md", md.encode(), "text/markdown")}).json()   # .md round trip
    assert again["format"] == "timed_text" and again["segments"] == 4
    assert [x["start"] for x in c.get(f"/transcripts/{again['id']}").json()["segments"]] == [1.0, 5.0, 50.0, 90.0]
    assert c.put(f"/transcripts/{s['id']}", json={"name": "  Week 3   lecture "}).json()["name"] == "Week 3 lecture"
    assert c.delete(f"/transcripts/{s['id']}").status_code == 400                                 # needs confirm
    assert c.delete(f"/transcripts/{s['id']}", params={"confirm": "true"}).json() == {"deleted": True}
    assert c.get(f"/transcripts/{s['id']}").status_code == 404
    assert c.get("/transcripts/../../etc").status_code == 404 and c.get("/transcripts/abc").status_code == 404
    files = [p.name for p in transcripts.folder().iterdir()]
    assert files == [f"{again['id']}.json"]                                                       # only text, one file each
    kept = json.loads((transcripts.folder() / files[0]).read_text(encoding="utf-8"))
    assert set(kept) == {"schema", "id", "name", "source", "format", "timed", "language", "duration", "created", "segments", "scenes"}


def test_untimed_text_and_bad_files(migrated):
    _allow()
    c = _client()
    s = c.post("/transcripts/import", files={"file": ("notes.txt", b"First paragraph\nstill first\n\nSecond paragraph", "text/plain")}).json()
    assert s["timed"] is False and s["format"] == "text" and s["segments"] == 2
    assert c.get(f"/transcripts/{s['id']}").json()["sections"] == []
    r = c.get(f"/transcripts/{s['id']}/export", params={"fmt": "srt"})
    assert r.status_code == 422 and ".md only" in r.json()["detail"]
    assert c.post("/transcripts/import", files={"file": ("a.mp3", b"ID3", "audio/mpeg")}).status_code == 422
    assert c.post("/transcripts/import", files={"file": ("empty.txt", b"  \n ", "text/plain")}).status_code == 422
    assert c.post("/transcripts/import", files={"file": ("big.txt", b"x" * (5 * 1024 * 1024 + 1), "text/plain")}).status_code == 422
    u16 = "WEBVTT\n\n00:01.000 --> 00:02.000\nनमस्ते दुनिया\n".encode("utf-16")
    v = c.post("/transcripts/import", files={"file": ("hindi.vtt", u16, "text/vtt")}).json()
    assert v["format"] == "vtt" and v["preview"] == "नमस्ते दुनिया"


def test_saving_a_whisper_result_keeps_text_times_and_scenes(migrated):
    _allow()
    c = _client()
    body = {"name": "lecture.mp4", "language": "en", "duration": 125.5,
            "segments": [{"start": 0, "end": 4.2, "text": " Hello  class "}, {"start": 5, "end": 9, "text": ""}, {"start": 70, "end": 75, "text": "RAG"}],
            "scenes": [{"start": 0, "end": 60, "text": "A title slide"}, {"start": 60, "end": 125.5}]}
    s = c.post("/transcripts", json=body).json()
    assert s["source"] == "whisper" and s["segments"] == 2 and s["scenes"] == 2 and s["duration"] == 125.5
    rec = c.get(f"/transcripts/{s['id']}").json()
    assert rec["segments"][0]["text"] == "Hello class" and rec["scenes"][1] == {"start": 60.0, "end": 125.5}
    md = c.get(f"/transcripts/{s['id']}/export", params={"fmt": "md"}).text
    assert "_Scenes: 00:00 A title slide · 01:00_" in md
    assert c.post("/transcripts", json={**body, "segments": [{"start": 0, "end": 1, "text": " "}]}).status_code == 422
    _allow(False)                                                                                   # off again: nothing new kept
    assert c.post("/transcripts", json=body).status_code == 403
    assert len(c.get("/transcripts").json()["items"]) == 1                                         # saved ones stay until deleted


# --------------------------------------------------------------------------- video scenes (D9)
def test_scene_cuts_follow_strong_picture_changes():
    import numpy as np
    import video_scenes as vs
    dark, light = np.zeros((36, 64)), np.full((36, 64), 200.0)
    samples = [(0.0, dark), (1.0, dark), (2.5, light), (3.0, dark + 5), (6.0, dark), (8.0, light)]
    sc = vs.cut(samples, 10.0)
    assert [(x["start"], x["end"]) for x in sc] == [(0.0, 2.5), (2.5, 8.0), (8.0, 10.0)]          # 3.0 is too soon after 2.5
    assert vs.cut([], 5.0) == [] and vs.cut([(0.0, dark)], 4.0) == [{"start": 0.0, "end": 4.0}]
    assert len(vs.cut([(float(i * 3), light if i % 2 else dark) for i in range(1000)], 3000, max_scenes=5)) == 5


def _video(path, colours, seconds=3, fps=5):
    import av
    import numpy as np
    with av.open(str(path), "w") as box:
        st = box.add_stream("mpeg4", rate=fps)
        st.width, st.height, st.pix_fmt = 160, 96, "yuv420p"
        st.codec_context.gop_size = fps                                    # a keyframe every second
        for colour in colours:
            for _ in range(seconds * fps):
                img = np.zeros((96, 160, 3), dtype=np.uint8)
                img[:, :] = colour
                for pkt in st.encode(av.VideoFrame.from_ndarray(img, format="rgb24")):
                    box.mux(pkt)
        for pkt in st.encode():
            box.mux(pkt)


def test_scenes_of_a_real_video_from_keyframes(tmp_path):
    import video_scenes as vs
    p = tmp_path / "clip.mp4"
    _video(p, [(20, 20, 20), (230, 230, 230), (20, 20, 20)])
    r = vs.scenes(str(p), keep_frames=2)
    assert [round(x["start"]) for x in r["scenes"]] == [0, 3, 6] and round(r["scenes"][-1]["end"]) == 9
    assert sorted(r["frames"]) == [0, 1] and max(r["frames"][0].size) <= vs.FRAME_SIDE           # frames only for described scenes
    assert vs.scenes(str(p))["frames"] == {}                                                       # not describing: no frames kept


def test_describe_stops_cleanly_without_an_image_model(tmp_path, monkeypatch):
    import asyncio
    import vision
    import video_scenes as vs
    p = tmp_path / "clip.mp4"
    _video(p, [(20, 20, 20), (230, 230, 230)])
    r = vs.scenes(str(p), keep_frames=vs.DESCRIBE_MAX)

    async def no_model(*a, **k):
        raise LookupError("No image model is installed yet.")
    monkeypatch.setattr(vision, "ask", no_model)
    assert asyncio.run(vs.describe(r)) == {"described": 0, "note": "No image model is installed yet."}
    calls = []

    async def fake(b64, q, model=None):
        calls.append(q)
        return {"answer": f"  Scene  {len(calls)} ", "model": "m", "stored": False}
    monkeypatch.setattr(vision, "ask", fake)
    assert asyncio.run(vs.describe(r))["described"] == 2 and [x["text"] for x in r["scenes"]] == ["Scene 1", "Scene 2"]
