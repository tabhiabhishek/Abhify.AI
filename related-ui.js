/* 10.0 dev.4 (approved plan 2.3): the Related panel. The same links the Knowledge Graph finds for one item (recorded links
   first, then suggested ones), behind the same Privacy Center switches, each opening where it lives. Windows app only (the
   Graph's links are built on this computer); on the Web the panel stays empty.
   Uses app.js globals ($, esc, api, PLATFORM, openConversation, openMemory, switchTab, openProjects, showProject, openTranscripts). */
const KIND = { conversation: 'Chat', memory: 'Memory', lesson: 'Lesson', story: 'STAR story', project: 'Project', document: 'Document',
  research: 'Research', goal: 'Goal', note: 'Note', task: 'To-do', transcript: 'Transcript' };
const WHY = { yours: 'linked by you', recorded: 'recorded link', confirmed: 'confirmed by you', suggested: 'suggested: shared words' };

/** The other end of every link to [focus] (pure; tested): [{id, kind, title, ref, why}], recorded links first. */
export function relatedItems(res, focus, max = 8) {
  const rank = { yours: 0, recorded: 1, confirmed: 2, suggested: 3 };
  return (res?.links || []).filter((l) => l.a === focus || l.b === focus)
    .sort((x, y) => (rank[x.kind] ?? 4) - (rank[y.kind] ?? 4) || (y.score || 0) - (x.score || 0))
    .map((l) => { const id = l.a === focus ? l.b : l.a, it = res.items?.[id] || {}; return { id, kind: it.kind, title: it.title || id, ref: it.ref, why: WHY[l.kind] || l.kind }; })
    .filter((x, i, all) => all.findIndex((y) => y.id === x.id) === i).slice(0, max);
}

export function relatedHtml(list) {
  if (!list.length) return '<p class="muted small">Nothing related found yet.</p>';
  return `<ul class="list small">${list.map((x, i) => `<li><button type="button" class="linkish" data-rel="${i}">${esc(x.title)}</button> <span class="src">· ${esc(KIND[x.kind] || x.kind || '')} · ${esc(x.why)}</span></li>`).join('')}</ul>`;
}

function open(x) {
  const go = { conversation: () => openConversation(x.ref), memory: () => openMemory(), lesson: () => switchTab('study'), story: () => switchTab('study'),
    project: async () => { await openProjects(); showProject(x.ref); }, document: () => document.getElementById('openKnowledge')?.click(),
    research: () => window.openResearch?.(), goal: () => window.openGoals?.(), transcript: () => openTranscripts(x.ref) }[x.kind];
  go?.();
}

/** Fills [box] with what is related to [focus] ("project:abc", "transcript:…"). */
export async function fill(box, focus) {
  if (!box) return;
  if (PLATFORM === 'web') { box.innerHTML = ''; return; }
  box.innerHTML = '<p class="muted small">Finding related items…</p>';
  try {
    const list = relatedItems(await api(`/graph/connections?focus=${encodeURIComponent(focus)}&limit=20`), focus);
    box.innerHTML = relatedHtml(list);
    box.onclick = (e) => { const b = e.target.closest('[data-rel]'); if (b) open(list[+b.dataset.rel]); };
  } catch { box.innerHTML = '<p class="muted small">Related items are not available right now.</p>'; }
}
