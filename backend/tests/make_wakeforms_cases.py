"""8.11: the sound-alike rule for wake names (wake_vosk.spoken_forms) on a fixed vocabulary, recorded for the Android port
(voice/WakeForms.kt). Run: python tests/make_wakeforms_cases.py  (writes tests/data/wakeforms_cases.json)"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import wake_vosk as wv  # noqa: E402

# a slice of the small English model's vocabulary (checked with vosk_model_find_word on the real model, 2026-12-03)
VOCAB = sorted({"hey", "hi", "hello", "ok", "okay", "abby", "abbie", "abi", "ab", "fi", "fai", "fy", "phi", "nova", "jarvis", "aira",
                "ira", "druv", "dev", "devi", "raj", "rajah", "maya", "aria", "sam", "computer", "hifi", "be", "five", "fly"})
NAMES = ["Hey Abhi", "Hey Abhify", "Hello Nova", "Hey Dhruv", "Okay computer", "Hey Xqzw", "Hey Aira", "hi Devi", "Hey Raja", "Hey Maaya", ""]

if __name__ == "__main__":
    known = set(VOCAB).__contains__
    out = {"vocab": VOCAB, "cases": [{"phrase": n, "forms": wv.spoken_forms([n], known).get(n, []) if n else []} for n in NAMES],
           "variants": {w: wv._variants(w) for w in ("abhi", "dhruv", "maaya", "fy", "raja")}}
    (HERE / "data" / "wakeforms_cases.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    for c in out["cases"]:
        print(c)
