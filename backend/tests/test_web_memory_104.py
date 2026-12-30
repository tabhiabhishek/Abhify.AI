"""10.4.0-dev.2 (B7, B8): the Web app uses only the memories a question needs (the Windows rule: up to 8 memories all of
them, more: pinned + the best word matches), never "the last 20" in every answer; and its personal search finds words in
Hindi and other scripts. Synthetic data only."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _run(script: str) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    out = subprocess.run([node, "--input-type=commonjs", "-e", f"(async () => {{ {script} }})().catch((e) => {{ console.error(e); process.exit(1); }})"],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.stdout.strip(), out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_only_relevant_memories_go_into_an_answer():
    mod = (ROOT / "frontend" / "memory-checks.js").resolve().as_uri()
    r = _run(f"""
const m = await import({json.dumps(mod)});
const mems = Array.from({{ length: 15 }}, (_, i) => ({{ id: i, content: 'Synthetic filler fact number ' + i, importance: 2 }}));
mems.push({{ id: 100, content: 'मुझे हिंदी में पढ़ना पसंद है', importance: 2 }});
mems.push({{ id: 101, content: 'I am learning Kotlin coroutines', importance: 2 }});
mems.push({{ id: 102, content: 'Pinned synthetic fact', pinned: true }});
const ids = (q, list = mems) => m.relevantMemories(q, list).map((x) => x.id);
console.log(JSON.stringify({{
  kotlin: ids('Explain Kotlin coroutines'), hindi: ids('हिंदी में पढ़ना'), none: ids('weather tomorrow'),
  few: ids('anything', mems.slice(0, 5)), cap: m.relevantMemories('synthetic filler fact number', mems).length }}));
""")
    assert r["kotlin"] == [102, 101]
    assert r["hindi"] == [102, 100]
    assert r["none"] == [102]                       # nothing matches: only the pinned one (not the last 20)
    assert r["few"] == [0, 1, 2, 3, 4]              # 8 or fewer: all of them, as on Windows
    assert r["cap"] == 5                            # pinned + at most 4 matches


def test_web_wiring_uses_relevant_memories_and_unicode_search():
    js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert ".slice(-20);   // 7.3.3" not in js
    assert "mk.relevantMemories(text, live)" in js
    assert "q.toLowerCase().match(/[a-z0-9]{2,}/g)" not in js
    assert "q.toLowerCase().match(/[\\p{L}\\p{M}\\p{N}]{2,}/gu)" in js
    r = _run("""
const q = 'मेरी हिंदी नोट्स';
const words = q.toLowerCase().match(/[\\p{L}\\p{M}\\p{N}]{2,}/gu) || [];
console.log(JSON.stringify({ words, hit: words.filter((w) => 'आज की हिंदी नोट्स'.includes(w)).length }));
""")
    assert r["words"] == ["मेरी", "हिंदी", "नोट्स"] and r["hit"] == 2
