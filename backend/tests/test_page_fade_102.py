"""10.2 (owner's choice 2026-12-29): page entry on Windows and Web is a short opacity fade (about 120 ms) with no
movement, Home included; reduced motion gets no animation at all. Measured before: 340 ms per tab, Home about 550 ms."""
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[2] / "frontend" / "styles.css").read_text(encoding="utf-8")


def _rule(selector_regex: str) -> str:
    m = re.search(selector_regex + r"\s*\{([^}]*)\}", CSS)
    assert m, selector_regex
    return m.group(1)


def test_the_page_entry_is_a_120ms_fade_without_movement():
    assert "--dur-page: 120ms;" in CSS
    kf = re.search(r"@keyframes pageIn \{(.*?)\}\s*\}", CSS).group(1)
    assert "opacity: 0" in kf and "transform" not in kf
    assert "animation: pageIn var(--dur-page)" in _rule(r"\.panel\.active")
    assert CSS.count("animation: pageIn var(--dur-page)") == 2          # tabs and the desktop full pages
    assert "animation: pageIn var(--dur-slow)" not in CSS


def test_home_has_no_staggered_entry():
    assert not re.search(r"#tab-home\.active\s*>\s*[^{]*\{[^}]*animation", CSS)


def test_reduced_motion_turns_every_animation_off():
    m = re.search(r"@media \(prefers-reduced-motion: reduce\) \{\s*\*, \*::before, \*::after \{ animation: none !important;", CSS)
    assert m


def test_the_motion_tokens_other_parts_use_are_unchanged():
    assert "--dur-base: 220ms; --dur-slow: 340ms; --dur-emphasis: 340ms" in CSS


APP = (Path(__file__).resolve().parents[2] / "frontend" / "app.js").read_text(encoding="utf-8")


def test_entry_animations_play_once_and_never_replay_on_a_tab_switch():
    """Showing a page again restarts the CSS animations inside it: chat bubbles and news cards used to slide in again on
    every visit. An item that has played its entry animation is marked .entered and stays still."""
    assert ".msg.entered, .ncard.entered, .model-rec.entered, .whats-new.entered { animation: none; }" in CSS
    assert "const ENTRY_ANIMS = new Set(['msgIn', 'wnIn']);" in APP
    assert "e.target.matches?.('.msg, .ncard, .model-rec, .whats-new')) e.target.classList.add('entered')" in APP
    assert ".msg { display: flex; animation: msgIn" in CSS          # a new message still animates when it arrives
