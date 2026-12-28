"""Generates backend/tests/data/media_cases.json from media_core (the reference); the JS and Kotlin ports must reproduce
it. Hand-checked expectations are asserted first. Run: python backend/tests/make_media_cases.py"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import media_core as mc  # noqa: E402
import transcripts  # noqa: E402  (its .md layout is pinned for the phone, which saves transcripts as this text)

OUT = pathlib.Path(__file__).parent / "data" / "media_cases.json"

# ---------------------------------------------------------------- times
CLOCKS = [0, 5.9, 59.99, 60, 760.4, 3599, 3600, 3725.2, 36000, -3]
assert mc.clock(760.4) == "12:40" and mc.clock(3725.2) == "1:02:05" and mc.clock(-3) == "00:00"
SUBTIMES = [0, 1.0, 62.5, 62.4996, 3725.25, 0.0005]
assert mc.sub_time(62.5) == "00:01:02,500" and mc.sub_time(62.5, True) == "00:01:02.500" and mc.sub_time(0.0005) == "00:00:00,001"
TIMES = ["12:40", "1:02:03", "00:01:02,500", "00:01:02.5", "01:02.25", "12:75", "1:61:00", "abc", "", "99:00", " 3:04 "]
assert mc.parse_time("1:02:03") == 3723 and mc.parse_time("00:01:02.5") == 62.5 and mc.parse_time("12:75") is None

# ---------------------------------------------------------------- subtitles
SRT = ("﻿1\r\n00:00:01,000 --> 00:00:03,500\r\n<i>Hello</i> &amp; welcome\r\nto the course\r\n\r\n"
       "2\r\n00:00:04,000 --> 00:00:06,000\r\n{\\an8}RAG means retrieval augmented generation.\r\n\r\n"
       "3\r\n00:00:07,000 --> 00:00:07,500\r\n\r\n\r\n"
       "4\r\n00:00:02,000 --> 00:00:01,000\r\nOut of order\r\n")
VTT = ("WEBVTT - lecture\n\nNOTE written by hand\n\nSTYLE\n::cue { color: lime }\n\n"
       "intro\n00:01.000 --> 00:03.000 align:start position:10%\n<v Speaker>First line</v>\n\n"
       "00:00:10.250 --> 00:00:12.000\nSecond &lt;b&gt; line\nwraps here\n\n"
       "00:00:13.000 --> bad\nbroken cue\n")
SUBS = [SRT, VTT, "", "just some text\nwithout times", "1\n00:00:01,000 --> 00:00:02,000\n\n"]
s = mc.parse_subtitles(SRT)
assert [x["start"] for x in s] == [1.0, 2.0, 4.0] and s[0]["text"] == "Hello & welcome to the course"
assert s[1] == {"start": 2.0, "end": 2.0, "text": "Out of order"} and s[2]["text"] == "RAG means retrieval augmented generation."
v = mc.parse_subtitles(VTT)
assert v == [{"start": 1.0, "end": 3.0, "text": "First line"}, {"start": 10.25, "end": 12.0, "text": "Second <b> line wraps here"}]
assert mc.to_srt(v) == "1\n00:00:01,000 --> 00:00:03,000\nFirst line\n\n2\n00:00:10,250 --> 00:00:12,000\nSecond <b> line wraps here\n"
assert mc.to_vtt([]) == "WEBVTT\n\n" and mc.to_srt([]) == ""
assert mc.to_vtt(v).endswith("Second &lt;b&gt; line wraps here\n")                    # WebVTT escapes < > &
assert mc.parse_subtitles(mc.to_vtt(v)) == v and mc.parse_subtitles(mc.to_srt(s)) == s

# ---------------------------------------------------------------- tables read from images or pasted
LINES = ["Month Sales Cost\nJan 1,250 980\nFeb 1 ,400 1,020\nMar 1,600 1,100", "Region\tTarget\tActual\nNorth\t40\t38\nSouth  55  61",
         "Total revenue for the year 12,34,567", "", "just words here\nno numbers at all", "2024 120\n2025 150\n2026 175",
         "  \n\nQ1 10%  \nQ2 12.5%"]
assert mc.rows_from_lines(LINES[0]) == [["Month", "Sales", "Cost"], ["Jan", "1,250", "980"], ["Feb", "1,400", "1,020"], ["Mar", "1,600", "1,100"]]
assert mc.rows_from_lines(LINES[1]) == [["Region", "Target", "Actual"], ["North", "40", "38"], ["South", "55", "61"]]
assert mc.rows_from_lines(LINES[2]) == [["Total revenue for the year", "12,34,567"]]
assert mc.rows_from_lines(LINES[4]) == [["just", "words", "here"], ["no numbers at all"]]
assert mc.rows_from_lines(LINES[5]) == [["2024", "120"], ["2025", "150"], ["2026", "175"]]                     # a year is a label
assert mc.chart_series(mc.rows_from_lines(LINES[0]))["kind"] == "line"                                          # months: a line
assert mc.chart_series(mc.rows_from_lines(LINES[1]))["kind"] == "bar"

SHEETS = ["[Sheet: Sales]\nA1=Month | B1=Sales | C1=Cost\nA2=Jan | B2=1250 | C2=980\nA3=Feb | C3=1020\n[Sheet: Other]\nA1=x | B1=1",
          "A1=Region | B1=Q1\nA2=North | B2=40 | AA2=far", "", "[Sheet: Empty]\n"]
assert mc.rows_from_cells(SHEETS[0]) == [["Month", "Sales", "Cost"], ["Jan", "1250", "980"], ["Feb", "", "1020"]]   # first sheet only
assert mc.rows_from_cells(SHEETS[1])[1][26] == "far" and len(mc.rows_from_cells(SHEETS[1])[1]) == 27
assert mc.rows_from_cells("") == [] and mc.rows_from_cells(SHEETS[3]) == []

TEXTS = ["Month,Sales\nJan,10\nFeb,12", "Jan 1,250\nFeb 1 ,400", "Region\tTarget\nNorth\t40", "Name;Score\nAsha;81\nRavi;77",
         "Item,Price\nTea,10\nCoffee", ""]
assert mc.rows_from_text(TEXTS[0]) == [["Month", "Sales"], ["Jan", "10"], ["Feb", "12"]]
assert mc.rows_from_text(TEXTS[1]) == [["Jan", "1,250"], ["Feb", "1,400"]]                                       # not split at the comma
assert mc.rows_from_text(TEXTS[3]) == [["Name", "Score"], ["Asha", "81"], ["Ravi", "77"]]
assert mc.rows_from_text(TEXTS[4]) == mc.rows_from_lines(TEXTS[4])                                              # ragged: not CSV

# ---------------------------------------------------------------- imported transcripts (.srt, .vtt, .txt)
MD_EXPORT = "# Transcript: talk.mp3\n\n_Length 01:00 · language en · transcribed on this computer (Whisper)_\n\n[00:00] Hello there\n[00:12] Second part\nwraps on\n[01:02:03] Late"
COPIED = "0:12\nWelcome to the course\n0:15\nToday: <b>RAG</b>\n\n10:30am is not a time stamp\n"
DASHES = "00:05 – dash line\n00:01 - first\n[00:10]no space\n0:20: colon"
TRANSCRIPTS = [MD_EXPORT, COPIED, DASHES, "Para one\nline two\n\nPara two", "just one\nline", "", "   \n\n",
               "[00:05] only one timed line", SRT, VTT, "a --> b\nnot a cue", "﻿line\r\nnext\r\n"]
r = mc.parse_transcript(MD_EXPORT)
assert r["format"] == "timed_text" and [(x["start"], x["end"]) for x in r["segments"]] == [(0, 12), (12, 3723), (3723, 3723)]
assert r["segments"][1]["text"] == "Second part wraps on"                                  # a line without a time joins the one before
r = mc.parse_transcript(COPIED)
assert [x["text"] for x in r["segments"]] == ["Welcome to the course", "Today: RAG 10:30am is not a time stamp"]
assert [x["start"] for x in mc.parse_transcript(DASHES)["segments"]] == [1, 5, 10, 20]       # sorted by time
assert [x["text"] for x in mc.parse_transcript(DASHES)["segments"]] == ["first", "dash line", "no space", "colon"]
assert mc.parse_transcript("Para one\nline two\n\nPara two") == {"format": "text", "timed": False, "segments": [
    {"start": 0.0, "end": 0.0, "text": "Para one line two"}, {"start": 0.0, "end": 0.0, "text": "Para two"}]}
assert [x["text"] for x in mc.parse_transcript("just one\nline")["segments"]] == ["just one", "line"]   # one paragraph: per line
assert mc.parse_transcript("")["segments"] == [] and mc.parse_transcript("   \n\n")["segments"] == []
assert mc.parse_transcript("[00:05] only one timed line")["format"] == "text"             # one stamp is not a timed transcript
assert mc.parse_transcript(SRT)["format"] == "srt" and mc.parse_transcript(VTT)["format"] == "vtt"
assert mc.parse_transcript(SRT)["segments"] == mc.parse_subtitles(SRT)
assert mc.parse_transcript("a --> b\nnot a cue")["format"] == "text"
assert [x["text"] for x in mc.parse_transcript("﻿line\r\nnext\r\n")["segments"]] == ["line", "next"]

MARKDOWNS = [
    {"name": "talk", "timed": True, "language": None, "duration": 94.0, "scenes": [],
     "segments": mc.parse_transcript(MD_EXPORT)["segments"]},
    {"name": "notes", "timed": False, "language": None, "duration": 0.0, "scenes": [], "segments": [{"start": 0.0, "end": 0.0, "text": "First"}, {"start": 0.0, "end": 0.0, "text": "Second"}]},
    {"name": "lecture.mp4", "timed": True, "language": "hi", "duration": 3725.0, "scenes": [{"start": 0.0, "end": 60.0, "text": "A title slide"}, {"start": 60.0, "end": 90.0}],
     "segments": [{"start": i * 30.0, "end": i * 30.0 + 29.5, "text": (f"Retrieval augmented generation part {i}." if i < 4 else f"Cooking pasta needs salted water {i}.")} for i in range(8)]},
    {"name": "short clip", "timed": True, "language": "en", "duration": 4.5, "scenes": [],
     "segments": [{"start": 0.5, "end": 2.0, "text": "One"}, {"start": 2.5, "end": 4.5, "text": "Two & <three>"}]},
]
assert transcripts.markdown(MARKDOWNS[3]) == "# Transcript: short clip\n\n_Length 00:04 · language en_\n\n[00:00] One\n[00:02] Two & <three>\n"
m = transcripts.markdown(MARKDOWNS[0])
assert m == ("# Transcript: talk\n\n_Length 01:34 · language unknown_\n\n_Sections: 00:00 Hello there · 1:02:03 Late_\n\n"
             "[00:00] Hello there\n[00:12] Second part wraps on\n[1:02:03] Late\n")
assert transcripts.markdown(MARKDOWNS[1]) == "# Transcript: notes\n\nFirst\n\nSecond\n"
assert "_Scenes: 00:00 A title slide · 01:00_" in transcripts.markdown(MARKDOWNS[2])
assert [x["start"] for x in mc.parse_transcript(transcripts.markdown(MARKDOWNS[2]))["segments"]] == [i * 30.0 for i in range(8)]   # imports back

# ---------------------------------------------------------------- sections and search
RAG = "Retrieval augmented generation finds passages with vector search and embeddings"
COOK = "Cooking pasta needs boiling salted water and fresh tomatoes"
TOPIC = [{"start": i * 10.0, "end": i * 10.0 + 9, "text": RAG if i < 8 else COOK} for i in range(16)]
PAUSE = [{"start": i * 10.0 + (20 if i >= 7 else 0), "end": i * 10.0 + 6 + (20 if i >= 7 else 0), "text": RAG} for i in range(12)]
SHORTPAUSE = [{"start": 0.0, "end": 5.0, "text": RAG}, {"start": 15.0, "end": 20.0, "text": COOK}]
LONG = [{"start": i * 30.0, "end": i * 30.0 + 29.5, "text": f"{RAG} part {i}. More words follow here."} for i in range(30)]
SECTIONS = [TOPIC, PAUSE, SHORTPAUSE, LONG, [], [{"start": 0.0, "end": 1.0, "text": "  "}]]
t = mc.sections(TOPIC)
assert [(x["first"], x["last"], x["why"]) for x in t] == [(0, 7, "topic"), (8, 15, "end")] and t[1]["time"] == "01:20"
assert [x["why"] for x in mc.sections(PAUSE)] == ["pause", "end"] and len(mc.sections(SHORTPAUSE)) == 1   # a pause before a minute: kept
assert [(x["first"], x["last"], x["why"]) for x in mc.sections(LONG)] == [(0, 20, "length"), (21, 29, "end")]   # 21 x 30 s passes 600 s
assert mc.sections(LONG)[0]["title"] == "Retrieval augmented generation finds passages with vector…"
SEARCHES = [(TOPIC, "vector search"), (TOPIC, '"salted water"'), (TOPIC, '"water salted"'), (TOPIC, "PASTA tomatoes"), (s, "rag"),
            (s, ""), (s, '""'), (TOPIC, "vector", 2), (TOPIC, "nothing here")]
assert [x["index"] for x in mc.search(TOPIC, '"salted water"')] == list(range(8, 16)) and mc.search(TOPIC, '"water salted"') == []
assert len(mc.search(TOPIC, "vector", 2)) == 2 and mc.search(s, "rag")[0]["time"] == "00:04"

# ---------------------------------------------------------------- citations
CITES = [{"name": "report.pdf", "page": 3}, {"name": "lecture.mp4", "kind": "transcript", "start": 760.4},
         {"name": "lecture.mp4", "kind": "video_scene", "start": 3725}, {"name": "photo.png", "kind": "image_text"},
         {"name": " ", "kind": "document"}, {"name": "notes.md"}, {"name": "talk.m4a", "kind": "transcript"}]
assert [mc.cite(c) for c in CITES[:4]] == ["report.pdf, page 3", "lecture.mp4, 12:40", "lecture.mp4, scene at 1:02:05", "photo.png, image text"]
CHECKS = [("As said at 00:02 and [lecture.mp4, 00:05].", s), ("At 12:40 and 1:02:03, ratio 3:1, 12:40 again", s),
          ("No times at all", s), ("At 00:09", s), ("At 00:06 then 00:08", [{"start": 4.0, "end": 6.0, "text": "x"}]), ("At 99:99", s)]
assert mc.check_times("As said at 00:02 and [lecture.mp4, 00:05].", s) == {"ok": True, "cited": [2.0, 5.0], "missing": []}
assert mc.check_times("At 00:06 then 00:08", [{"start": 4.0, "end": 6.0, "text": "x"}])["missing"] == []          # within 2 s
assert mc.check_times("At 00:09", s) == {"ok": False, "cited": [9.0], "missing": [9.0]}
assert mc.cited_times("At 12:40 and 1:02:03, ratio 3:1, 12:40 again") == [760.0, 3723.0]

# ---------------------------------------------------------------- charts from data
CSVS = ['Month,Sales,"Cost, total"\r\nJan,"1,200",300\nFeb,900,(40)\n\n', "a;b;c\n1;2;3\n", "x\ty\n1\t2\n", 'q,"say ""hi""",z\n',
        "", "one\n", 'a,"multi\nline",c\n']
assert mc.parse_csv(CSVS[0]) == [["Month", "Sales", "Cost, total"], ["Jan", "1,200", "300"], ["Feb", "900", "(40)"]]
assert mc.parse_csv(CSVS[3]) == [["q", 'say "hi"', "z"]] and mc.parse_csv(CSVS[6]) == [["a", "multi\nline", "c"]]
assert len(mc.parse_csv("1\n" * 900)) == mc.CSV_MAX_ROWS
NUMBERS = ["1,250", "1,00,000", "₹ 400", "12.5%", "-3", "(40)", "Rs.250", "$1,234.50", "1.2.3", "", "abc", "12,34", ".5", "7."]
assert [mc.number(x) for x in NUMBERS[:8]] == [1250, 100000, 400, 12.5, -3, -40, 250, 1234.5] and mc.number("12,34") is None
MONTHLY = [["Month", "Sales", "Cost"], ["Jan", "120", "50"], ["Feb", "90", "60"], ["Mar", "420", "100"], ["Apr", "", "80"], ["Notes", "", ""]]
TEAMS = [["Team", "Wins"], ["Red", "5"], ["Blue", "7"], ["Green", "7"]]
NOHEAD = [["2024", "10"], ["2025", "12"], ["2026", "9"]]
NEG = [["City", "Change"], ["Pune", "-4"], ["Delhi", "6"]]
MANY = [["Day", "n"]] + [[f"2026-01-{d:02d}", str(d)] for d in range(1, 31)]
CHARTS = [(MONTHLY, None, 50), (TEAMS, None, 50), (TEAMS, "pie", 50), (NOHEAD, None, 50), (NEG, "pie", 50), (MANY, None, 10),
          ([["a", "b"], ["c", "d"]], None, 50), ([], None, 50), (TEAMS, "line", 50), ([["Name", "A", "B", "C", "D", "E"], ["x", "1", "2", "3", "4", "5"]], None, 50)]
ch = mc.chart_series(MONTHLY)
assert ch["kind"] == "line" and ch["labels"] == ["Jan", "Feb", "Mar", "Apr"] and ch["skipped"] == 1
assert ch["series"] == [{"name": "Sales", "values": [120, 90, 420, None]}, {"name": "Cost", "values": [50, 60, 100, 80]}]
assert ch["text"] == "Line chart of Sales, Cost by Month, 4 points: highest Mar (420), lowest Feb (90)."
assert mc.chart_series(TEAMS)["text"] == "Bar chart of Wins by Team, 3 points: highest Blue (7), lowest Red (5)."   # a tie: the first one
assert mc.chart_series(TEAMS, "pie")["kind"] == "pie" and mc.chart_series(NEG, "pie")["kind"] == "bar"
assert mc.chart_series(NOHEAD)["kind"] == "line" and mc.chart_series(NOHEAD)["series"][0]["name"] == "Column 2"
assert mc.chart_series(MANY, None, 10)["truncated"] is True and len(mc.chart_series(MANY, None, 10)["labels"]) == 10
assert mc.chart_series([]) == {"error": "no_numbers"}
LABELS = ["Jan", "january 2026", "Sept", "mar-25", "Mango", "2026-12", "2026-12-23", "23/12/2026", "Q3 2026", "2026 Q1", "Total", "Decimal"]
assert [mc._datelike(x) for x in LABELS] == [True, True, True, True, False, True, True, True, True, True, False, True]   # "Decimal" starts like "dec"

# ---------------------------------------------------------------- model fit
QWEN_VL = {"name": "qwen2.5vl:3b", "memory_gb": 4.7, "download_gb": 2.98}
MOON = {"name": "moondream:1.8b", "memory_gb": 3.2, "download_gb": 1.62}
DEVICES = [{"ram_gb": 16, "vram_gb": 0, "disk_free_gb": 50}, {"ram_gb": 8, "vram_gb": 0, "disk_free_gb": 50},
           {"ram_gb": 6, "vram_gb": 0, "disk_free_gb": 50}, {"ram_gb": 32, "vram_gb": 8, "disk_free_gb": 2.5},
           {"ram_gb": 8, "vram_gb": 6, "disk_free_gb": None}, {"ram_gb": 4, "vram_gb": 0, "disk_free_gb": 0}]
FITS = [(m, d) for m in (QWEN_VL, MOON, {**QWEN_VL, "installed": True}, {"name": "x", "memory_gb": 0}) for d in DEVICES]
assert mc.model_fit(QWEN_VL, DEVICES[0]) == {"fits": True, "comfortable": True, "where": "cpu", "reason": "Runs in memory (16 GB)."}
assert mc.model_fit(QWEN_VL, DEVICES[1])["comfortable"] is False and mc.model_fit(QWEN_VL, DEVICES[2])["fits"] is False
assert mc.model_fit(QWEN_VL, DEVICES[3])["reason"] == "Needs 4 GB of free disk space; this device has 2.5 GB."
assert mc.model_fit({**QWEN_VL, "installed": True}, DEVICES[3])["where"] == "gpu"
assert mc.model_fit(QWEN_VL, DEVICES[2])["reason"] == "Needs about 6.7 GB of memory; this device has 6 GB."
BESTS = [([QWEN_VL, MOON], d) for d in DEVICES] + [([], DEVICES[0])]
assert mc.best_fit([QWEN_VL, MOON], DEVICES[1]) == "moondream:1.8b" and mc.best_fit([QWEN_VL, MOON], DEVICES[5]) is None
assert mc.best_fit([QWEN_VL, MOON], DEVICES[2]) == "moondream:1.8b"                 # moondream fits (not comfortably) on 6 GB

cases = {
    "about": "9.9 Multimodal 2.0 media rules. Generated by tests/make_media_cases.py from media_core.py; the JS and Kotlin ports must match.",
    "clock": [{"seconds": x, "clock": mc.clock(x)} for x in CLOCKS],
    "sub_time": [{"seconds": x, "srt": mc.sub_time(x), "vtt": mc.sub_time(x, True)} for x in SUBTIMES],
    "parse_time": [{"text": x, "seconds": mc.parse_time(x)} for x in TIMES],
    "subtitles": [{"text": x, "segments": mc.parse_subtitles(x)} for x in SUBS],
    "transcripts": [{"text": x, "transcript": mc.parse_transcript(x)} for x in TRANSCRIPTS],
    "markdown": [{"record": r, "markdown": transcripts.markdown(r)} for r in MARKDOWNS],
    "lines": [{"text": x, "rows": mc.rows_from_lines(x)} for x in LINES],
    "cells": [{"text": x, "rows": mc.rows_from_cells(x)} for x in SHEETS],
    "texts": [{"text": x, "rows": mc.rows_from_text(x)} for x in TEXTS],
    "write": [{"segments": g, "srt": mc.to_srt(g), "vtt": mc.to_vtt(g)} for g in (s, v, [], [{"start": 0, "end": 1, "text": " "}])],
    "sections": [{"segments": g, "sections": mc.sections(g)} for g in SECTIONS],
    "search": [{"segments": c[0], "query": c[1], "limit": c[2] if len(c) > 2 else mc.SEARCH_LIMIT,
                "matches": mc.search(c[0], c[1], c[2] if len(c) > 2 else mc.SEARCH_LIMIT)} for c in SEARCHES],
    "cite": [{"source": c, "text": mc.cite(c)} for c in CITES],
    "check": [{"text": a, "segments": g, "check": mc.check_times(a, g)} for a, g in CHECKS],
    "csv": [{"text": x, "rows": mc.parse_csv(x)} for x in CSVS],
    "number": [{"cell": x, "number": mc.number(x)} for x in NUMBERS],
    "datelike": [{"label": x, "datelike": mc._datelike(x)} for x in LABELS],
    "charts": [{"rows": r, "kind": k, "max_points": n, "chart": mc.chart_series(r, k, n)} for r, k, n in CHARTS],
    "fit": [{"model": m, "device": d, "fit": mc.model_fit(m, d)} for m, d in FITS],
    "best": [{"models": ms, "device": d, "best": mc.best_fit(ms, d)} for ms, d in BESTS],
}
OUT.write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print(f"wrote {OUT} ({sum(len(v) for v in cases.values() if isinstance(v, list))} cases)")
