"""10.2 (owner, 2026-12-29): review cards use the local date, also between midnight and 05:30 India time, when the UTC
date is still yesterday. Fixed instant used below: 2026-12-29 01:00 IST = 2026-12-28 19:30 UTC."""
import json
import os
import shutil
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import hub_core

FRONT = Path(__file__).resolve().parents[2] / "frontend"
NIGHT_UTC_MS = int(datetime(2026, 12, 28, 19, 30, tzinfo=timezone.utc).timestamp() * 1000)


def test_windows_reminder_day_follows_the_pages_offset():
    """os-ui.js sends -getTimezoneOffset() (330 in India); the reminder's "today" is then the local day."""
    assert hub_core.iso_of(hub_core.today(NIGHT_UTC_MS, 330)) == "2026-12-29"
    assert hub_core.iso_of(hub_core.today(NIGHT_UTC_MS, 0)) == "2026-12-28"          # UTC would be yesterday


def test_windows_review_due_and_reminder_agree_on_the_local_day(data_root, monkeypatch):
    """At 01:00 IST a card graded Again comes back on the local day (29th), and the review list and the reminder (with the
    offset the page sends) both count it on that day, not on the UTC day (28th)."""
    import os_service
    import productivity
    import study
    d = study.load()
    d["cards"]["f-night"] = {"front": "Q?", "back": "A", "course": "c1", "lesson": "c1/l1", "module": "m1", "title": "L",
                             "due": "2026-12-29", "times_right": 1, "done": False}
    study.save(d)
    night = date(2026, 12, 29)                          # date.today() on an India PC at 01:00
    assert study.grade_card("f-night", grade="again", today=night)["due"] == "2026-12-29"
    assert study.review_today(night)["count"] == 1
    study.set_review_reminder(True)
    monkeypatch.setattr(productivity, "_now", lambda: NIGHT_UTC_MS)
    rem = [x for x in os_service.check_reminders(330)["due"] if x.get("kind") == "review"]
    assert len(rem) == 1 and rem[0]["count"] == 1 and rem[0]["key"].endswith("2026-12-29"), rem


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_web_study_day_is_the_local_day_at_night_in_india():
    """study-core.todayIso and hub-core's day both give the India date at 01:00 IST (node run with TZ=Asia/Kolkata)."""
    js = f"""
      const sc = await import({json.dumps((FRONT / 'study-core.js').as_uri())});
      const hc = await import({json.dumps((FRONT / 'hub-core.js').as_uri())});
      const t = {NIGHT_UTC_MS};
      const off = -new Date(t).getTimezoneOffset();
      console.log(JSON.stringify({{ study: sc.todayIso(new Date(t)), hub: hc.isoOf(hc.today(t, off)), off }}));
    """
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=60,
                       env={**os.environ, "TZ": "Asia/Kolkata"})
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out == {"study": "2026-12-29", "hub": "2026-12-29", "off": 330}, out
