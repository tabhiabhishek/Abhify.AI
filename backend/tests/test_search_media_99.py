"""9.9 dev.4 (D11): one knowledge search. Saved transcripts, video scenes and text read from images join local search,
research notebooks and the Knowledge Graph on Windows, each behind its own permission (off until you turn it on);
answers that quote a saved transcript cite its time, and every time an answer mentions is checked against it."""
import pytest

SRT = ("1\n00:00:01,000 --> 00:00:04,000\nRetrieval augmented generation finds passages\n\n"
       "2\n00:01:30,000 --> 00:01:34,000\nCooking pasta needs salted water\n")


@pytest.fixture
def library(migrated, monkeypatch):
    import consent
    import semantic_search
    import transcripts
    consent.set_grant("media.transcripts.local", True)
    consent.set_grant("search.semantic.local", True)
    t = transcripts.import_text("talk.srt", SRT.encode())
    transcripts.save("lecture.mp4", [{"start": 0, "end": 5, "text": "Welcome"}], source="whisper", language="en", duration=120,
                     scenes=[{"start": 0, "end": 60, "text": "A slide about vector databases"}, {"start": 60, "end": 120}])

    def no_index(*a, **k):
        raise RuntimeError("no embedding model in tests")
    monkeypatch.setattr(semantic_search, "_collection", no_index)          # keyword ranking, as without Ollama
    return t


def test_each_media_kind_needs_its_own_permission(library):
    import consent
    import semantic_search as ss
    assert ss.search("salted water")["results"] == []                      # search is on, transcripts are not
    consent.set_grant("search.transcripts.local", True)
    r = ss.search("salted water")
    hit = [x for x in r["results"] if x["kind"] == "transcript"]
    assert r["method"] == "keyword" and hit and hit[0]["title"] == "talk, 01:30" and hit[0]["start"] == 90.0
    assert hit[0]["ref"] == f"{library['id']}@90"
    assert not [x for x in ss.search("vector databases")["results"] if x["kind"] == "video_scene"]
    consent.set_grant("search.video_scenes.local", True)
    sc = [x for x in ss.search("vector databases")["results"] if x["kind"] == "video_scene"]
    assert sc and sc[0]["title"] == "lecture.mp4, scene at 00:00" and sc[0]["start"] == 0.0
    consent.set_grant("search.semantic.local", False)                       # the master switch still wins
    assert ss.search("salted water")["allowed"] is False


def test_transcripts_are_split_into_timed_windows(migrated):
    import semantic_search as ss
    import transcripts
    import consent
    consent.set_grant("media.transcripts.local", True)
    segs = [{"start": i * 10.0, "end": i * 10.0 + 9, "text": f"line {i}"} for i in range(20)]       # 200 s
    transcripts.save("long talk.mp3", segs, source="whisper", language="en", duration=200)
    items = ss._media_items({"transcript": True, "video_scene": False})
    starts = sorted(v["start"] for v in items.values())
    assert starts == [0.0, 60.0, 120.0, 180.0] and all(v["title"].startswith("long talk.mp3, ") for v in items.values())


def test_image_text_from_knowledge_only_with_its_permission(library, monkeypatch):
    import consent
    import knowledge
    import semantic_search as ss
    from langchain_core.documents import Document
    docs = [Document(page_content="Invoice total 1,250", metadata={"source": "Screenshot 2026-12-20 10.00 (image text).md"}),
            Document(page_content="Invoice policy", metadata={"source": "policy.pdf", "page": 0})]
    monkeypatch.setattr(knowledge, "search", lambda q, k=4: docs)
    kinds = [x["kind"] for x in ss.search("invoice")["results"]]
    assert kinds == ["document"]                                            # image text hidden without its permission
    consent.set_grant("search.image_text.local", True)
    r = ss.search("invoice")["results"]
    assert [x["kind"] for x in r] == ["image_text", "document"] and r[0]["title"] == "Screenshot 2026-12-20 10.00 (image text).md, image text"
    consent.set_grant("assistant.documents.local", False)                   # it lives in Knowledge: documents permission too
    assert ss.search("invoice")["results"] == []


def test_notebooks_and_graph_take_transcripts(library):
    import consent
    import graph_service
    import research
    import research_core as rc
    assert {"transcript", "video_scene", "image_text"} <= set(rc.KINDS)
    assert rc.validate_pin({"kind": "transcript", "ref": "abc@90", "title": "talk, 01:30", "excerpt": "Cooking"})["kind"] == "transcript"
    assert not [x for x in graph_service.items() if x["kind"] == "transcript"]
    consent.set_grant("search.transcripts.local", True)
    g = [x for x in graph_service.items() if x["kind"] == "transcript"]
    assert sorted(x["title"] for x in g) == ["Transcript: lecture.mp4", "Transcript: talk"]
    found = research.search("salted water")["results"]
    assert found and found[0]["kind"] == "transcript" and found[0]["title"] == "talk, 01:30"


def test_answers_cite_transcript_times_and_flag_invented_ones(monkeypatch):
    import agent
    import knowledge
    md = "# Transcript: talk\n\n_Length 01:34 · language en_\n\n[00:01] Retrieval augmented generation\n[01:30] Cooking pasta needs salted water\n"
    assert agent.transcript_label("talk (transcript).md", "[01:30] Cooking pasta") == "talk (transcript).md, 01:30"
    assert agent.transcript_label("report.pdf", "[01:30] x") is None
    monkeypatch.setattr(knowledge, "document_text", lambda name, limit=0: md if name == "talk (transcript).md" else None)
    src = ["talk (transcript).md, 01:30"]
    assert agent.check_transcript_times("Salted water is mentioned at 01:30.", src) is None
    assert agent.check_transcript_times("At 01:31 they say it.", src) is None                       # within 2 s of a line
    note = agent.check_transcript_times("It comes up at 05:00 and 01:30.", src)
    assert note == "Check: 05:00 is not a time in the transcript quoted, so that part may be wrong."
    assert agent.check_transcript_times("It comes up at 05:00.", ["report.pdf, page 2"]) is None     # only transcripts are checked
