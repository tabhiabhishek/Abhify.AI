"""9.8: the Learning & Career screens of a Web build in headless Chrome (read-only: the folder is served from a temporary
copy, with a throw-away browser profile; the Study data is synthetic and lives only in that profile). At a phone and a
desktop width it checks, without the AI (nothing is downloaded):
- Study Today: the Due today button, the Reviews card with the 7-day chart and the reminder switch (off);
- Due today: a flashcard shows the four buttons (Again / Hard / Good / Easy) with when it comes back;
- a course's Interview tab, and a practice interview on one module starts at once with a written question;
- Skills & jobs: "What do I still need for this job?" links RAG to the GenAI course's RAG module with Learn / Practise;
- Progress: the calendar, the charts and their text summaries.
No horizontal overflow, no console errors, one host.

Usage: python web_learning_check.py --web <web/standalone or frontend> --out build/release-checks/<version>
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cdplib import Browser  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--web", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--port", type=int, default=9387)
o = ap.parse_args()
out = Path(o.out); out.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp(prefix="abhify-web-learning-")) / "site"
shutil.copytree(o.web, tmp)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{httpd.server_address[1]}/"
prof = tempfile.mkdtemp(prefix="abhify-chrome-")
b = Browser(prof, port=o.port, size="1366,900")
res = {"widths": {}}
OVER = "document.documentElement.scrollWidth - innerWidth"
SEED = """(() => {
  const iso = (k) => { const d = new Date(); d.setDate(d.getDate() + k); const p = (n) => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`; };
  const t = iso(0), now = Date.now();
  const log = []; for (let k = 13; k >= 0; k--) for (let j = 0; j < (k % 3) + 1; j++) log.push({ day: iso(-k), grade: j ? 'good' : 'again', interval: 3, kind: 'card' });
  const cards = {}; for (let i = 0; i < 6; i++) cards['f-' + i] = { front: 'What is retrieval-augmented generation (RAG)? ' + i, back: 'Retrieve passages, then answer from them.', course: 'c-g', lesson: 'c-g/x', module: 'genai-rag', title: 'RAG', due: i < 4 ? t : iso(i), times_right: i % 3, done: false };
  const d = { schema: 1, courses: { 'c-g': { id: 'c-g', track: 'genai', title: 'Generative & Agentic AI Engineer', created: now, done: [], history: [{ at: now - 86400000, kind: 'done', detail: 'x' }, { at: now, kind: 'done', detail: 'y' }], days: {}, scores: {}, wrong: [], prefs: { target: 'LLM / GenAI Engineer', level: 'intermediate', minutes: 60 } } },
    lessons: {}, plan: null, plan_history: [], stories: [], mcq: {}, reviews: {}, activity: [iso(-20), iso(-5), t], cards, seen: [], rounds: {}, review_log: log,
    mocks: [40, 55, 70].map((p, i) => ({ id: 'm-' + i, created: now - (3 - i) * 86400000 * 5, source: 'course', job: null, course_id: 'c-g', course: 'Generative & Agentic AI Engineer', module_id: null, module: null, questions: [], finished: true, summary: { answered: 1, percent: p, means: {}, weakest: null } })) };
  localStorage.setItem('abhify.study.v1', JSON.stringify(d)); return 1; })()"""
try:
    for w, h, mobile in [(390, 844, True), (1366, 900, False)]:
        b.cdp("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)
        b.goto(U, wait=3)
        b.js("sessionStorage.setItem('abhify_intro','1'); localStorage.setItem('abhify_whatsnew_seen','9.0-r2'); 1")
        b.js(SEED)
        b.goto(U, wait=3)
        row = {"overflow": {}}
        b.js("switchTab('study'); 1", wait=0)
        row["today"] = bool(b.wait_for("document.querySelector('#sv-today .s-review .s-forecast')", timeout=25))
        row["due_button"] = b.js("(document.querySelector('#sv-today [data-s=rev-daily]')?.textContent || '').trim()")
        row["reminder_off"] = b.js("document.querySelector('#sv-today [data-s=rev-reminder]')?.checked === false")
        row["overflow"]["today"] = b.js(OVER)
        b.shot(str(out / f"web_learning_{w}_today.png"))
        b.js("document.querySelector('#sv-today [data-s=rev-daily]').click(); 1", wait=0)
        b.wait_for("document.querySelector('#sv-today .s-flash')", timeout=15)
        b.js("document.querySelector('#sv-today .s-flash').click(); 1", wait=1)
        row["four_buttons"] = b.js("[...document.querySelectorAll('#s-grade [data-grade]')].map((x) => x.textContent.replace(/\\s+/g, ' ').trim())")
        row["overflow"]["review"] = b.js(OVER)
        b.shot(str(out / f"web_learning_{w}_review.png"))
        b.js("document.querySelector('#tab-study [data-sv=courses]').click(); 1", wait=2)
        b.js("document.querySelector('#sv-courses [data-s=open-course]').click(); 1", wait=0)
        b.wait_for("document.querySelector('#sv-course [data-tab=interview]')", timeout=15)
        b.js("document.querySelector('#sv-course [data-tab=interview]').click(); 1", wait=0)
        row["interview_tab"] = bool(b.wait_for("document.querySelector('#s-cmock-form')", timeout=15))
        row["overflow"]["course_interview"] = b.js(OVER)
        b.shot(str(out / f"web_learning_{w}_course_interview.png"))
        b.js("document.querySelector('#s-cmock-scope').value = 'genai-rag'; document.querySelector('#s-cmock-n').value = '4'; document.querySelector('#s-cmock-form button[type=submit]').requestSubmit ? document.querySelector('#s-cmock-form').requestSubmit() : document.querySelector('#s-cmock-form button[type=submit]').click(); 1", wait=0)
        row["interview_started"] = bool(b.wait_for("document.querySelector('#sv-mock .s-mock-q')", timeout=15))
        row["interview_head"] = b.js("(document.querySelector('#sv-mock .card p.muted')?.textContent || '').trim()")
        row["overflow"]["interview"] = b.js(OVER)
        b.shot(str(out / f"web_learning_{w}_interview.png"))
        b.js("document.querySelector('#tab-study [data-sv=progress]').click(); 1", wait=0)
        row["progress"] = bool(b.wait_for("document.querySelector('#sv-progress .s-heat') && document.querySelectorAll('#sv-progress svg').length >= 3", timeout=15))
        row["progress_text"] = b.js("[...document.querySelectorAll('#sv-progress [role=img]')].map((x) => x.getAttribute('aria-label'))")
        row["overflow"]["progress"] = b.js(OVER)
        b.shot(str(out / f"web_learning_{w}_progress.png"))
        b.js("import('./career-ui.js').then((m) => m.openSkills('jobs')); 1", wait=0)
        b.wait_for("document.querySelector('#jobCheckForm')", timeout=15)
        b.js("document.querySelector('#jobCheckText').value = 'Senior GenAI Engineer. Required: Python, RAG, Large Language Models and Docker. Nice to have: Kubernetes and LangChain.'; "
             "document.querySelector('#jobCheckForm').requestSubmit(); 1", wait=0)
        row["job_check"] = bool(b.wait_for("document.querySelector('#jobCheckOut .gap-row')", timeout=15))
        row["rag_link"] = b.js("[...document.querySelectorAll('#jobCheckOut .gap-row')].find((r) => r.querySelector('b')?.textContent === 'RAG')?.querySelector('[data-gap=learn]')?.dataset.module || null")
        row["overflow"]["job_check"] = b.js(OVER)
        b.js("document.querySelector('#jobCheckOut').scrollIntoView(); 1", wait=1)
        b.shot(str(out / f"web_learning_{w}_job_check.png"))
        b.js("closeSheet('skillsSheet'); 1", wait=1)
        res["widths"][str(w)] = row
    res["errors"] = b.errors[:20]
    res["hosts"] = sorted({r.split('/')[2] for r in b.requests if r.startswith("http")})
finally:
    b.close(); shutil.rmtree(prof, ignore_errors=True); httpd.shutdown(); httpd.server_close(); shutil.rmtree(tmp.parent, ignore_errors=True)
rows = res["widths"].values()
res["ok"] = bool(rows) and not res["errors"] and all(
    r["today"] and r["due_button"].startswith("Due today") and r["reminder_off"] and len(r["four_buttons"]) == 4 and r["interview_tab"]
    and r["interview_started"] and r["progress"] and r["job_check"] and r["rag_link"] == "genai-rag" and all(v == 0 for v in r["overflow"].values())
    for r in rows) and len(res["hosts"]) == 1
(out / "web_learning_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
sys.exit(0 if res["ok"] else 1)
