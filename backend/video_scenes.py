"""9.9 dev.3 (D9): scenes of a video on this computer (Windows only, off by default, chosen per video).

Fast path: only the video's keyframes are decoded (PyAV, already installed: `skip_frame = "NONKEY"`), each shrunk to a
64x36 grey thumbnail. A new scene starts where the picture changes strongly (mean pixel difference >= CUT), at least
MIN_SCENE seconds after the previous one. Scene times are therefore keyframe times: within a few seconds of the real cut
in most videos. Optionally, the installed image model describes each scene's first frame in one line (slow: about a
few seconds per scene, so at most DESCRIBE_MAX scenes). Nothing is stored here; frames are kept only in memory.
"""
from __future__ import annotations

import base64
import io
import logging
from typing import Any

log = logging.getLogger("abhify.video")

THUMB = (64, 36)
CUT = 28.0               # mean absolute difference (0-255) that counts as a new scene
MIN_SCENE = 2.0          # seconds
MAX_SCENES = 300
DESCRIBE_MAX = 40
FRAME_SIDE = 768         # the frame handed to the image model
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".wmv", ".mpg", ".mpeg"}
PROMPT = "Describe this video frame in one short sentence: what is shown and any visible title or text."


class Cutter:
    """Decides scene starts one sample at a time (so frames never pile up in memory)."""

    def __init__(self, threshold: float = CUT, min_scene: float = MIN_SCENE, max_scenes: int = MAX_SCENES):
        self.threshold, self.min_scene, self.max_scenes = threshold, min_scene, max_scenes
        self.starts: list[float] = []
        self.prev = None
        self.last = 0.0

    def add(self, t: float, thumb: Any) -> bool:
        """True when this sample opens a new scene (the first sample always does)."""
        import numpy as np
        cur = np.asarray(thumb, dtype=np.float32)
        new = False
        if self.prev is None:
            self.starts.append(0.0)
            new = True
        elif (float(np.abs(cur - self.prev).mean()) >= self.threshold and t - self.starts[-1] >= self.min_scene
              and len(self.starts) < self.max_scenes):
            self.starts.append(round(float(t), 2))
            new = True
        self.prev, self.last = cur, max(self.last, float(t))
        return new

    def scenes(self, duration: float) -> list[dict[str, Any]]:
        end_all = round(max(float(duration or 0), self.last), 2)
        return [{"start": a, "end": max(a, self.starts[k + 1] if k + 1 < len(self.starts) else end_all)} for k, a in enumerate(self.starts)]


def cut(samples: list[tuple[float, Any]], duration: float, **kw: Any) -> list[dict[str, Any]]:
    """Scenes from (time, thumbnail) samples in time order (pure; tested)."""
    c = Cutter(**kw)
    for t, g in samples:
        c.add(t, g)
    return c.scenes(duration) if samples else []


def scenes(path: str, keep_frames: int = 0) -> dict[str, Any]:
    """Blocking (call in a thread). {"scenes": [{"start", "end"}], "frames": {scene index: PIL image}, "duration"}.
    Only keyframes are decoded; a frame is kept only for the first [keep_frames] scenes (for describe())."""
    import av
    c = Cutter()
    frames: dict[int, Any] = {}
    with av.open(path) as box:
        if not box.streams.video:
            return {"scenes": [], "frames": {}, "duration": 0.0}
        st = box.streams.video[0]
        st.codec_context.skip_frame = "NONKEY"
        st.thread_type = "AUTO"
        duration = float(box.duration / 1_000_000) if box.duration else 0.0
        for f in box.decode(st):
            if f.time is None:
                continue
            if c.add(float(f.time), f.reformat(width=THUMB[0], height=THUMB[1], format="gray").to_ndarray()) and len(c.starts) <= keep_frames:
                img = f.to_image()
                img.thumbnail((FRAME_SIDE, FRAME_SIDE))
                frames[len(c.starts) - 1] = img
    return {"scenes": c.scenes(duration) if c.starts else [], "frames": frames, "duration": duration}


async def describe(result: dict[str, Any]) -> dict[str, Any]:
    """Adds a one-line "text" to the first DESCRIBE_MAX scenes with the installed image model. Returns a note."""
    import vision
    out = result["scenes"]
    done = 0
    for k, sc in enumerate(out[:DESCRIBE_MAX]):
        img = result["frames"].get(k)
        if img is None:
            continue
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        try:
            r = await vision.ask(base64.b64encode(buf.getvalue()).decode("ascii"), PROMPT)
        except LookupError as e:                      # no image model installed
            return {"described": 0, "note": str(e)}
        except Exception as e:                        # the model stopped answering: keep what we have
            log.warning("Scene description failed: %s", type(e).__name__)
            return {"described": done, "note": f"Scene descriptions stopped early ({type(e).__name__})."}
        sc["text"] = " ".join(r["answer"].split())[:300]
        done += 1
    note = f"Only the first {DESCRIBE_MAX} scenes were described." if len(out) > DESCRIBE_MAX else None
    return {"described": done, "note": note}
