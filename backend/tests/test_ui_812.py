"""8.12 premium look and feel (Web/Windows): Appearance (theme, accent, density, text size, motion), settings categories,
toast kinds, name chips, voice favourites with the online note, the Jarvis-like natural voice, sidebar groups. Checked in
Chrome with screenshots (see the 8.12 report); here the wiring is pinned so later changes keep it."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent.parent
APP = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")


def test_8_12_appearance_controls_and_tokens():
    for el in ('id="apTheme"', 'id="apAccent"', 'id="apDensity"', 'id="apText"', 'id="apMotion"', 'id="apHome"'):
        assert el in HTML
    for a in ("violet", "teal", "green", "amber", "rose"):
        assert f':root[data-accent="{a}"]' in CSS and f':root[data-theme="light"][data-accent="{a}"]' in CSS
    assert ':root[data-density="compact"]' in CSS and ':root[data-textsize="xl"]' in CSS and ':root[data-motion="reduce"]' in CSS
    assert "applyAppearance();" in APP and "function renderAppearance()" in APP


def test_8_12_settings_are_shown_by_category_without_changing_their_markup():
    assert "const SET_CATS = [" in APP and "function buildSettingsCats()" in APP and "function showSettingsCat(cat)" in APP
    assert "buildSettingsCats(); showSettingsCat(" in APP and "showSettingsFor($('#aiPersonalization'))" in APP
    for title in ("Appearance", "AI & models", "Answer style", "AI personalization", "Voice & audio", "Live information", "System & your data", "General", "Application"):
        assert f"'{title}'" in APP                                                   # every heading belongs to a category
    i = HTML.index('id="setToken"'); j = HTML.index('<h3 class="set-h" id="aiPersonalization">')
    assert i < HTML.index('id="testApi"') < j                                        # Test connection sits with the connection settings


def test_8_12_toasts_have_a_kind():
    assert "function toastKind(msg)" in APP and "t.className = `toast t-${k}`" in APP
    assert ".toast.t-err" in CSS and ".toast .t-bar" in CSS and "@keyframes toastBar" in CSS


def test_8_12_names_voices_and_sidebar():
    assert "const ID_SUGGESTIONS = ['Abhify', 'Abhi'];" in APP and "data-id-custom" in APP
    assert 'id="voiceFavs"' in HTML and "function renderVoiceFavs(" in APP and "abhify_online_voice_ok" in APP
    assert '<option value="jarvis">Calm UK male (Jarvis-like style)</option>' in HTML and "voice: 'en-gb-male'" in APP
    assert "const SIDE_GROUPS = [" in APP and ".side-sub" in CSS


def test_8_12_name_chips_on_android_match():
    kt = (ROOT / "android" / "app" / "src" / "main" / "java" / "ai" / "abhify" / "android" / "chat" / "Identity.kt").read_text(encoding="utf-8")
    assert 'val SUGGESTIONS = listOf("Abhify", "Abhi")' in kt


def test_8_12_opening_shows_the_fixed_brand_text_and_never_blocks():
    assert 'id="launch"' in HTML and '<span>Think.</span> <span>Learn.</span> <span>Create.</span> <span>Achieve.</span>' in HTML
    assert 'aria-label="Abhify.AI. Think. Learn. Create. Achieve."' in HTML
    head = HTML[HTML.index('id="launch"'):HTML.index('<!-- 7.0 Synapse core')]
    assert "min = short ? (r ? 600 : 1200) : (r ? 1200 : 2400), max = short ? 3000 : 4500" in head and "prefers-reduced-motion: reduce" in head and "abhify_motion" in head
    assert "html.intro .launch {" in CSS and ".launch { display: none; }" in CSS                  # only on the first load of a session
    assert "setTimeout(() => $('#launch')?.remove(), 6000);" in APP                             # always gone, even without CSS


def test_8_12_android_tagline_is_the_fixed_brand_text():
    kt = (ROOT / "android" / "app" / "src" / "main" / "java" / "ai" / "abhify" / "android" / "ui" / "Components.kt").read_text(encoding="utf-8")
    assert 'const val TAGLINE = "Think. Learn. Create. Achieve."' in kt
