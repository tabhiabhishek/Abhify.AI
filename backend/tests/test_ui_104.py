"""10.4 UI/UX (Windows and Web): shaped loading placeholders (P1), safe optimistic switches (P2), Home's reserved shape
(P3), 24 px targets (P4), distinct "nothing here" states (P5) and keyboard focus after a page switch (P6).
The shared helpers run in Node, cut out of app.js; the rest is checked in the source."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FE = ROOT / "frontend"
APP = (FE / "app.js").read_text(encoding="utf-8")
CSS = (FE / "styles.css").read_text(encoding="utf-8")
STUDY = (FE / "study-ui.js").read_text(encoding="utf-8")


def _node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    return node


def _helpers() -> str:
    return APP[APP.index("const STATE_KINDS"):APP.index("function timeAgo(")]


def _run(body: str) -> dict:
    script = f"""
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const toasts = []; const toast = (m) => toasts.push(String(m));
{_helpers()}
const out = {{}};
{body}
out.toasts = toasts;
console.log(JSON.stringify(out));
"""
    r = subprocess.run([_node(), "--input-type=module", "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_states_are_distinct_and_an_error_is_never_empty():
    out = _run("""
for (const k of ['empty', 'nomatch', 'loading', 'offline', 'unavailable', 'permission', 'error', 'ok']) out[k] = stateHtml(k, 'T <b>', 'x');
out.btn = stateHtml('error', 'T', '', true, { label: 'Try <again>', attr: 'data-retry-x' });
out.off = failState(new Error('offline'), 'Your chats', true);
out.net = failState(new TypeError('Failed to fetch'), 'Projects');
out.err = failState(new Error('HTTP 500'), 'Projects');
""")
    kinds = ["empty", "nomatch", "loading", "offline", "unavailable", "permission", "error", "ok"]
    for k in kinds:
        assert f'data-state="{k}"' in out[k]
        assert "T &lt;b&gt;" in out[k] and "<b>T <b>" not in out[k]          # text is escaped
    assert out["error"].count('role="alert"') == 1
    assert all('role="status"' in out[k] for k in kinds if k != "error")
    assert 'aria-busy="true"' in out["loading"]
    assert len({re.search(r'class="state ([a-z]*)', out[k]).group(1) for k in kinds}) == len(kinds)   # each kind looks different
    assert "Try &lt;again&gt;" in out["btn"] and "data-retry-x" in out["btn"] and 'type="button"' in out["btn"]
    assert 'data-state="offline"' in out["off"] and "isn&#39;t" not in out["off"]
    assert 'data-state="offline"' in out["net"]
    assert 'data-state="error"' in out["err"] and "HTTP 500" in out["err"]


def test_placeholders_are_shaped_announced_once_and_hidden_for_a_fast_load():
    out = _run("""
for (const s of ['card', 'list', 'lesson', 'stats']) out[s] = skeleton(3, s);
out.def = skeleton(2); out.zero = skeleton(0, 'list');
""")
    assert out["card"].count('class="skeleton sk-card"') == 3 and out["list"].count('class="sk-row"') == 3 and out["stats"].count('class="sk-tile"') == 3
    assert out["lesson"].count('class="sk-lesson"') == 3 and out["def"].count('class="skeleton sk-card"') == 2 and out["zero"].count('class="sk-row"') == 1
    for s in ("card", "list", "lesson", "stats"):
        assert out[s].count('role="status"') == 1 and 'aria-busy="true"' in out[s] and 'aria-label="Loading"' in out[s]
    assert "@keyframes skelShow" in CSS and "skelShow 150ms" in CSS                              # appear only after 150 ms
    assert ":root[data-motion=\"reduce\"] .skeleton, :root[data-motion=\"reduce\"] .skel-line { background: var(--raised) !important; }" in CSS
    assert ".skeleton, .skel-line { background: var(--raised) !important; }" in CSS               # still with the system setting too


def test_optimistic_switch_saves_rolls_back_and_ignores_a_double_tap():
    out = _run("""
const log = [];
out.ok = await optimistic({ key: 'a', apply: () => log.push('apply'), commit: async () => log.push('commit'), revert: () => log.push('revert') });
out.okLog = log.splice(0);
out.fail = await optimistic({ key: 'b', apply: () => log.push('apply'), commit: async () => { throw new Error('offline'); }, revert: () => log.push('revert'), failText: "Couldn't save the lesson" });
out.failLog = log.splice(0);
let release; const slow = new Promise((r) => { release = r; });
let commits = 0;
const first = optimistic({ key: 'c', apply() {}, revert() {}, commit: async () => { commits++; await slow; } });
out.second = await optimistic({ key: 'c', apply() {}, revert() {}, commit: async () => { commits++; } });
release(); out.first = await first; out.commits = commits;
out.after = await optimistic({ key: 'c', apply() {}, revert() {}, commit: async () => { commits++; } });
out.busyLeft = optimisticBusy.size;
""")
    assert out["ok"] is True and out["okLog"] == ["apply", "commit"]
    assert out["fail"] is False and out["failLog"] == ["apply", "revert"]
    assert any("Couldn't save the lesson" in t and "Nothing was changed" in t for t in out["toasts"])
    assert out["second"] is False and out["first"] is True and out["commits"] == 1
    assert out["after"] is True and out["busyLeft"] == 0


def test_optimistic_is_used_only_for_small_reversible_switches():
    uses = re.findall(r"optimistic\(\{ key: `([a-z-]+):", APP + STUDY)
    assert sorted(set(uses)) == ["exercise", "lesson", "mem-pin"]
    for word in ("delete", "remove", "restore", "export", "backup", "purge", "wipe"):
        assert not any(word in u for u in uses)
    mem = APP[APP.index("async function memoryAction"):APP.index("async function memoryKeep")]
    assert "if (!confirm('Delete this memory?')) return;\n      await s.remove(id);" in mem          # delete still asks, then waits
    assert 'aria-pressed="${Boolean(m.pinned)}"' in APP


def test_home_reserves_its_shape_from_heights_only():
    shape = APP[APP.index("const HOME_SHAPE_LS"):APP.index("function putHtml(")]
    assert "minHeight" in shape and "aria-busy" in shape
    assert "heights[id] = el.classList.contains('hidden') || el.classList.contains('user-hidden') ? 0 : Math.round(el.getBoundingClientRect().height);" in shape
    assert "all[homeShapeBand(home.clientWidth)] = heights;" in shape                                  # heights only, never content
    assert "if (keys.length > 16) delete all[keys[0]];" in shape
    assert "homeReserve();" in APP and "if (homeLoad.count === 1) homeSettle();" in APP


def test_failed_home_and_history_loads_are_not_shown_as_empty():
    assert "failState(conv.reason, 'Your chats', true)" in APP and "failState(proj.reason, 'Projects', true)" in APP
    assert "Projects are not available here" not in APP
    assert "stateHtml('nomatch', 'No chat title matches'" in APP
    assert "failState(e, 'Your chats', true, { label: 'Try again', attr: 'data-hist-retry' })" in APP
    assert "stateHtml('offline', 'No news saved on this device yet'" in APP


def test_small_targets_and_keyboard_focus_after_switching_pages():
    assert ".s-switch input, .s-pref-card input, .s-check input, .agent-prop input { width: 24px; height: 24px;" in CSS
    assert "switchTab(b.dataset.tab, { keyboard: e.detail === 0 })" in APP
    fn = APP[APP.index("function focusPageHeading"):APP.index("function switchTab(")]
    assert "tabindex', '-1'" in fn and "preventScroll: true" in fn
    assert "} else if (opts.keyboard) requestAnimationFrame(() => focusPageHeading(name));" in APP


def test_home_shape_is_reserved_before_the_first_paint_with_the_same_rules():
    html = (FE / "index.html").read_text(encoding="utf-8")
    inline = [s for s in re.findall(r"<script>(.*?)</script>", html, re.S) if "abhify_home_shape_v1" in s]
    assert len(inline) == 1
    js = inline[0]
    assert html.index("abhify_home_shape_v1") < html.index('id="tab-news"') and html.index('id="homeReview"') < html.index("abhify_home_shape_v1")
    ids_inline = re.search(r"var ids = (\[.*?\]);", js).group(1).replace("'", '"')
    ids_app = re.search(r"const HOME_SHAPE_IDS = (\[.*?\]);", APP).group(1).replace("'", '"')
    assert json.loads(ids_inline) == json.loads(ids_app)                                          # one list, two copies in step
    assert "Math.round(w / 40)" in js and "Math.round(Math.max(0, Number(width) || 0) / 40)" in APP   # the same width bands
    assert "Math.min(h, 1600)" in js and "h < 8" in js and "catch (e)" in js
    assert "document.documentElement.setAttribute('data-home-reserved', '1')" in js
    assert "if (document.documentElement.dataset.homeReserved) return;" in APP
    assert "[data-reserved] { contain: layout; box-sizing: border-box; }" in CSS
    from web_headers import inline_script_hashes                                                    # the CSP allows it by hash
    assert len(inline_script_hashes(html)) == len(re.findall(r"<script>(.*?)</script>", html, re.S))


def test_home_header_lines_keep_their_height_while_filling_in():
    assert '#homeDate:empty::before { content: "\\a0"; }' in CSS
    assert ".search-trigger > span { min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }" in CSS
    assert "if ($('#tab-home')?.classList.contains('active')) { renderHub(); renderHome80(); }" in APP
