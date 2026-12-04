/* 8.11 voice interruption (barge-in), the Web / Windows rule: "has the user started talking while Abhi speaks?"
   Same rule as backend/tests/make_barge_cases.py (reference) and Android voice/BargeIn.kt; checked against
   backend/tests/data/barge_cases.json. The microphone runs with the browser's echo cancellation; this is the second guard
   so Abhi doesn't hear itself: the first 300 ms learn the level that is there anyway (room + any echo that leaks through)
   and only a level clearly above it (3x, at least 0.02), held for 300 ms, counts. Pure: no audio, no network. */

export const BARGE = { minLevel: 0.02, factor: 3.0, minMs: 300, calibMs: 300, gapMs: 120, floorCap: 0.08 };

export function makeBargeIn(p = BARGE) {
  let start = null, floor = p.initFloor ?? null, run = null, lastHi = 0;   // 8.13: an optional starting floor (Web only; default unchanged)
  return {
    /** level: RMS of the microphone (0..1); now: ms. → 'calibrating' | 'quiet' | 'rising' | 'barge' */
    feed(level, now) {
      if (start === null) start = now;
      if (now - start < p.calibMs) { floor = floor === null ? level : floor * 0.7 + level * 0.3; return 'calibrating'; }
      const f = Math.min(floor ?? 0, p.floorCap);
      const thr = Math.max(p.minLevel, f * p.factor);
      if (level >= thr) {
        if (run === null) run = now;
        lastHi = now;
        return now - run >= p.minMs ? 'barge' : 'rising';
      }
      if (run !== null && now - lastHi <= p.gapMs) return 'rising';
      run = null;
      floor = f * 0.95 + level * 0.05;
      return 'quiet';
    },
  };
}

/** The conversation states shown to the user (one word each). */
export const VOICE_STATES = ['idle', 'listening', 'processing', 'speaking', 'interrupted'];
