"""8.11 barge-in: the reference rule for "the user started talking while Abhi speaks", and the cases the Web (voice-core.js) and
Android (BargeIn.kt) detectors must reproduce. Run: python tests/make_barge_cases.py  (writes tests/data/barge_cases.json)

The microphone runs with echo cancellation; this rule is the second guard so Abhi doesn't hear itself: the first CALIB_MS
learn the level that is there anyway (room noise + any echo that got through), and only a level clearly above that
(FACTOR times, at least MIN_LEVEL) held for MIN_MS counts as the user talking. Short dips (GAP_MS) inside speech are allowed.
"""
from __future__ import annotations

import json
from pathlib import Path

MIN_LEVEL, FACTOR, MIN_MS, CALIB_MS, GAP_MS, FLOOR_CAP = 0.02, 3.0, 300, 300, 120, 0.08


class BargeIn:
    def __init__(self):
        self.start = None; self.floor = None; self.run = None; self.last_hi = 0.0

    def feed(self, level: float, now: float) -> str:
        if self.start is None:
            self.start = now
        if now - self.start < CALIB_MS:
            self.floor = level if self.floor is None else self.floor * 0.7 + level * 0.3
            return "calibrating"
        floor = min(self.floor or 0.0, FLOOR_CAP)
        thr = max(MIN_LEVEL, floor * FACTOR)
        if level >= thr:
            if self.run is None:
                self.run = now
            self.last_hi = now
            return "barge" if now - self.run >= MIN_MS else "rising"
        if self.run is not None and now - self.last_hi <= GAP_MS:
            return "rising"
        self.run = None
        self.floor = floor * 0.95 + level * 0.05
        return "quiet"


def run(levels: list[float], step: int = 50) -> list[str]:
    b = BargeIn()
    return [b.feed(lv, i * step) for i, lv in enumerate(levels)]


CASES = {
    "silence": [0.002] * 30,
    "user_talks": [0.003] * 8 + [0.09] * 10,
    "short_cough": [0.003] * 8 + [0.2, 0.2, 0.003, 0.003, 0.003] + [0.003] * 6,
    "speech_with_dips": [0.003] * 8 + [0.08, 0.08, 0.004, 0.08, 0.08, 0.08, 0.08, 0.08],
    "echo_leak_learnt": [0.03] * 8 + [0.05] * 10 + [0.2] * 10,           # echo at 0.03-0.05 never triggers; the user (0.2) does
    "loud_calibration_capped": [0.3] * 8 + [0.25] * 10,                  # floor capped at 0.08 → threshold 0.24: still heard
    "quiet_room_min_level": [0.0] * 8 + [0.015] * 10 + [0.025] * 10,     # below MIN_LEVEL is never speech
    "long_gap_resets": [0.003] * 8 + [0.1] * 4 + [0.003] * 4 + [0.1] * 8,
}

if __name__ == "__main__":
    out = {"params": {"min_level": MIN_LEVEL, "factor": FACTOR, "min_ms": MIN_MS, "calib_ms": CALIB_MS, "gap_ms": GAP_MS, "floor_cap": FLOOR_CAP, "step_ms": 50},
           "cases": [{"name": k, "levels": v, "expect": run(v)} for k, v in CASES.items()]}
    p = Path(__file__).parent / "data" / "barge_cases.json"
    p.write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    for c in out["cases"]:
        print(c["name"], "barge" in c["expect"], c["expect"].index("barge") if "barge" in c["expect"] else "-")
