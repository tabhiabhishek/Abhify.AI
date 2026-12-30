"""Generates backend/tests/data/voice_metrics_cases.json from voice_metrics (the reference); JS/Kotlin ports must
reproduce it. Every expectation below was worked out by hand and is asserted before the file is written.
Run: python backend/tests/make_voice_metrics_cases.py"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import voice_metrics as vm  # noqa: E402

OUT = pathlib.Path(__file__).parent / "data" / "voice_metrics_cases.json"

# ---------------------------------------------------------------- normalization: (input, danda, expected)
NORM = [
    ("Hello, World!", True, "hello world"),
    ("  Open   the\tnotes.  ", True, "open the notes"),
    ("Don't stop", True, "don't stop"),
    ("Don\u2019t stop", True, "don't stop"),                     # curly apostrophe unified
    ("'quoted' words", True, "quoted words"),                    # apostrophe at a word edge is punctuation
    ("Install scikit-learn now", True, "install scikit learn now"),
    ("scikit\u2011learn", True, "scikit learn"),                 # non-breaking hyphen
    ("well - known", True, "well known"),
    ("\u201cPyTorch\u201d vs. TensorFlow", True, "pytorch vs tensorflow"),
    ("Version 3.5 at 10:30, costs 1,000.", True, "version 3.5 at 10:30 costs 1,000"),
    ("five 5", True, "five 5"),                                   # numbers left as written
    ("R&D + AI", True, "r d ai"),
    ("मेरा नोट खोलो।", True, "मेरा नोट खोलो"),
    ("मेरा नोट खोलो।", False, "मेरा नोट खोलो ।"),
    ("कल बारिश होगी॥ ठीक है", True, "कल बारिश होगी ठीक है"),
    ("क्या आप हिंदी समझते हैं?", True, "क्या आप हिंदी समझते हैं"),   # virama, anusvara, matras kept in the word
    ("क\u200dष", True, "कष"),                                      # zero-width joiner dropped
    ("Abhi, kal ka reminder laga do!", True, "abhi kal ka reminder laga do"),
    ("", True, ""),
    (None, True, ""),
    ("?!...", True, ""),
]
for text, danda, want in NORM:
    got = vm.normalize(text, danda)
    assert got == want, (text, got, want)
assert vm.normalize("क्या") == "क्या" and len(vm.normalize("क्या")) == 4   # क ् य ा: 4 code points

# ---------------------------------------------------------------- WER/CER: (ref, hyp, hand-checked word counts)
PAIRS = [
    # ref, hyp, (wer, subs, ins, dels, ref_words)
    ("open my notes", "open my notes", (0.0, 0, 0, 0, 3)),
    ("Open my notes.", "open my NOTES", (0.0, 0, 0, 0, 3)),                       # case + punctuation don't count
    ("open my notes", "open the notes", (round(1 / 3, 6), 1, 0, 0, 3)),
    ("open my notes", "open notes", (round(1 / 3, 6), 0, 0, 1, 3)),
    ("open my notes", "please open my notes", (round(1 / 3, 6), 0, 1, 0, 3)),
    ("open my notes", "", (1.0, 0, 0, 3, 3)),
    ("", "", (0.0, 0, 0, 0, 0)),
    ("", "thank you", (1.0, 0, 2, 0, 0)),
    ("install scikit-learn", "install scikit learn", (0.0, 0, 0, 0, 3)),
    ("install scikit-learn", "install psychic learn", (round(1 / 3, 6), 1, 0, 0, 3)),
    ("deploy it on Kubernetes", "deploy it on cuban at ease", (0.75, 1, 2, 0, 4)),
    ("I don't know", "I dont know", (round(1 / 3, 6), 1, 0, 0, 3)),
    ("मेरा नोट खोलो।", "मेरा नोट खोलो", (0.0, 0, 0, 0, 3)),
    ("मेरा नोट खोलो", "मेरा नोट खोल दो", (round(2 / 3, 6), 1, 1, 0, 3)),
    ("आज मौसम कैसा है", "आज मौसम कैसे है", (0.25, 1, 0, 0, 4)),
    ("Abhi, kal ka reminder laga do", "abhi kal ka remainder laga do", (round(1 / 6, 6), 1, 0, 0, 6)),
    ("Abhi, kal ka reminder laga do", "अभी कल का रिमाइंडर लगा दो", (1.0, 6, 0, 0, 6)),   # script mismatch = all wrong
    ("a b c d", "b c d e", (0.5, 0, 1, 1, 4)),
    ("five apples", "5 apples", (0.5, 1, 0, 0, 2)),
]
CER_CHECKS = {   # (ref, hyp) -> (cer errors, ref_chars), hand-counted
    ("open my notes", "open my notes"): (0, 13),
    ("open my notes", "open the notes"): (3, 13),       # "my" -> "the": 2 subs + 1 ins
    ("", ""): (0, 0),
    ("", "ab"): (2, 0),
    ("आज मौसम कैसा है", "आज मौसम कैसे है"): (1, 15),   # ा -> े ; आज(2)+मौसम(4)+कैसा(4)+है(2)+3 spaces = 15
    ("abc", "abd"): (1, 3),
    ("kitten", "sitting"): (3, 6),
}
cases = []
for ref, hyp, (w, s, i, d, n) in PAIRS:
    r = vm.wer(ref, hyp)
    assert (r["wer"], r["subs"], r["ins"], r["dels"], r["ref_words"]) == (w, s, i, d, n), (ref, hyp, r)
    c = vm.cer(ref, hyp)
    if (ref, hyp) in CER_CHECKS:
        assert (c["errors"], c["ref_chars"]) == CER_CHECKS[(ref, hyp)], (ref, hyp, c)
    cases.append({"ref": ref, "hyp": hyp, "norm_ref": vm.normalize(ref), "norm_hyp": vm.normalize(hyp), "wer": r, "cer": c})
for (ref, hyp), (e, n) in CER_CHECKS.items():
    c = vm.cer(ref, hyp)
    assert (c["errors"], c["ref_chars"]) == (e, n), (ref, hyp, c)
    if not any(x["ref"] == ref and x["hyp"] == hyp for x in cases):
        cases.append({"ref": ref, "hyp": hyp, "norm_ref": vm.normalize(ref), "norm_hyp": vm.normalize(hyp),
                      "wer": vm.wer(ref, hyp), "cer": c})
assert vm.cer("", "ab")["cer"] == 1.0 and vm.cer("kitten", "sitting")["cer"] == 0.5

# tie-break: "a b" vs "b a" costs 2 either as 2 subs or as 1 del + 1 ins; backtrace prefers diagonal -> 2 subs
tie = vm.wer("a b", "b a")
assert (tie["subs"], tie["ins"], tie["dels"]) == (2, 0, 0), tie
cases.append({"ref": "a b", "hyp": "b a", "norm_ref": "a b", "norm_hyp": "b a", "wer": tie, "cer": vm.cer("a b", "b a")})

# ---------------------------------------------------------------- corpus aggregation
AGG_ROWS = [
    {"ref": "open my notes", "hyp": "open the notes", "lang": "en", "category": "command"},          # 1 err / 3
    {"ref": "deploy it on Kubernetes", "hyp": "deploy it on cuban at ease", "lang": "en", "category": "technical"},  # 3 / 4
    {"ref": "आज मौसम कैसा है", "hyp": "आज मौसम कैसा है", "lang": "hi", "category": "question"},        # 0 / 4
    {"ref": "Abhi, kal ka reminder laga do", "hyp": "abhi kal ka remainder laga do", "lang": "hinglish", "category": "command"},  # 1 / 6
]
agg = vm.aggregate(AGG_ROWS)
assert agg["overall"]["errors"] == 5 and agg["overall"]["ref_words"] == 17 and agg["overall"]["wer"] == round(5 / 17, 6)
assert agg["by_lang"]["en"]["wer"] == round(4 / 7, 6) and agg["by_lang"]["hi"]["wer"] == 0.0
assert agg["by_category"]["command"]["errors"] == 2 and agg["by_category"]["command"]["ref_words"] == 9
assert vm.aggregate([])["overall"]["wer"] is None

RTF = [(10.0, 2.5, 0.25), (4.0, 6.0, 1.5), (0, 1.0, None), (None, 1.0, None), (2.0, 0.0, 0.0)]
for a, p, want in RTF:
    assert vm.rtf(a, p) == want, (a, p)

data = {
    "_note": "Generated by backend/tests/make_voice_metrics_cases.py from backend/voice_metrics.py; do not edit by hand.",
    "normalize": [{"text": t, "danda": d, "expected": e} for t, d, e in NORM],
    "pairs": cases,
    "aggregate": {"rows": AGG_ROWS, "expected": agg},
    "rtf": [{"audio": a, "processing": p, "expected": w} for a, p, w in RTF],
}
OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"wrote {OUT} ({len(cases)} pairs, {len(NORM)} normalization cases)")
