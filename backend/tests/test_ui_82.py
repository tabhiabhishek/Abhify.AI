"""8.2.0 (owner-approved audit fixes, Web/Windows): one name per thing, one row of Home shortcuts (pin any page), Customize
can hide whole sections, the launcher lists every page, the sidebar "Tools" button (it only reopened the launcher) is gone,
recent items lead the search box, and a three-card tour shows once. No page or feature was removed."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
F = ROOT / "frontend"


def _r(n):
    return (F / n).read_text(encoding="utf-8")


def test_one_name_per_thing():
    html, app = _r("index.html"), _r("app.js")
    assert "<span>Chat</span>" in html.split('data-tab="chat"')[1].split("</button>")[0]
    assert "AI Task Runner</h2>" not in html and "<h2>AI tasks</h2>" in html
    assert '<h2 id="modelLibTitle">AI models</h2>' in html
    assert "🔧 Run setup again" in html and "🔧 Models &amp; setup" not in html          # the wizard button no longer says "Models"
    for old in ("'Knowledge folder', 'Documents this computer", "'Memory & history', 'What Abhify", "'AI Task Runner', 'Multi-step",
                "'AI models & setup', 'Installed", "['Career', [['Question Bank'"):
        assert old not in app, old
    assert "['Study practice', [['Question Bank'" in app


def test_launcher_lists_every_page_and_tools_is_gone():
    html, app = _r("index.html"), _r("app.js")
    launcher = html[html.index('id="launcher"'):html.index('class="muted small launch-hint"')]
    gos = re.findall(r'class="launch-item" data-go="(\w+)"', launcher)
    side = re.findall(r'class="side-btn side-go side-only" data-go="(\w+)"', html)
    assert "tools" not in side and "tools" not in gos
    assert set(side) <= set(gos)                                                     # every sidebar page is in the launcher
    for k in ("home", "chat", "study", "news", "interview", "mcq", "memory", "performance", "settings"):
        assert k in gos, k
    assert len(gos) == len(set(gos))                                                 # each page once
    assert "study: () => switchTab('study')" in app and "$('.launch-item[data-go=\"vision\"]')?.classList.toggle('hidden', PLATFORM === 'web');" in app


def test_home_has_one_launch_row_and_customize_covers_sections_and_shortcuts():
    css, app, os_ui = _r("styles.css"), _r("app.js"), _r("os-ui.js")
    assert ".home-tools #openTasks, .home-tools #openProjects { display: none; }" in css and "#homeHero .home-actions { display: none; }" in css
    assert "#chatAgentBtn { display: none; }" in css
    assert "const HOME_SECTIONS = [['homeShortcuts', 'Shortcuts'], ['homeHub', 'Today with Abhi'], ['homeReview', 'Your review'], ['homeDash', 'Cards'], ['homeBriefing', 'Your briefing']];" in app
    assert "hidden: saved ? (saved.hidden || []) : HOME_DEFAULT_HIDDEN.slice()" in app          # a saved layout is kept exactly
    assert "export const DEFAULT_SHORTCUTS = ['chat', 'study', 'documents', 'tasks', 'focus', 'calendar', 'news', 'voicefirst'];" in os_ui
    assert "export function setPinnedShortcuts(keys)" in os_ui and "osModule.setPinnedShortcuts(" in app
    for k in ("'projects'", "'goals'", "'skills'", "'research'", "'memory'", "'models'", "'interview'", "'mcq'", "'overview'", "'actions'"):
        assert f"[{k}," in os_ui, k                                                  # every page can be pinned


def test_recent_items_lead_search_and_the_tour_shows_once():
    app = _r("app.js")
    assert "else out.unshift(...(palConvs || []).slice(0, 5).map((c) => [c.title, 'Recent chat'" in app
    assert "const TOUR_KEY = 'abhify_tour_v1';" in app and "store.set(TOUR_KEY, '1'); box.remove();" in app
    assert "else { setTimeout(maybeShowTour, 1200);" in app                          # never during first-run setup
    assert "if (navigator.webdriver || /HeadlessChrome/.test(navigator.userAgent)) return;" in app


def test_8_2_1_no_default_user_name_and_backup_checkpoint():
    """8.2.1: a new Windows install has no user name (it was "Abhi", the assistant's own name, sent to the AI as the
    user's name); a saved name is kept. After an update the app says which pre-upgrade backup the installer made."""
    import database
    assert database.DEFAULT_PREFS["user_name"] == ""
    app = _r("app.js")
    assert "else { setTimeout(maybeShowTour, 1200); updateCheckpoint(); }" in app
    assert "find((b) => /pre-upgrade/i.test(b.name || ''))" in app and "store.set('abhify_seen_version', v);" in app
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "permissions:\n  contents: read" in ci and "testDebugUnitTest lintDebug" in ci and "python -m pytest" in ci
