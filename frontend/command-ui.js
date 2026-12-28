/* 10.0 dev.3: the command center in chat (approved plan 2.2, D4/D5), Windows and Web. The shared intent rules
   (intent-core.js) decide; nothing is sent anywhere to decide.
   - open a page and search: read-only, so they run at once and say what they did;
   - start an AI task, create a project, a study plan: proposals. The right page opens pre-filled (or an agent plan is
     offered) and nothing happens until you press Start, Create or Plan it.
   - "how do I …" questions about a page: the normal answer, with an Open button for that page first.
   Uses app.js globals ($, esc, addMsg, toast, LAUNCH, PAGES, pageKey, PLATFORM, openPalette, openTasks, pickTemplate,
   openProjects, agentOffer, speak, voice). */
import { classify, guideTarget } from './intent-core.js';

const web = () => PLATFORM === 'web';
const page = (id) => (PAGES || []).find((d) => d.id === id);

function say(html, spoken, speakAnswer) {
  addMsg('bot', `<div class="app-reply" role="status">${html}</div>`);
  if (speakAnswer && voice?.first) speak(spoken, 'action');
}

/** Returns true when the message was a command (handled here); false to answer it normally. */
export async function handle(text, speakAnswer = false) {
  const it = classify(text, PAGES || []);
  if (!it) {
    const target = guideTarget(text, PAGES || []), d = target && page(target), key = d && pageKey(d);
    if (key && LAUNCH[key]) {                                            // answered as usual, with a way there
      const b = addMsg('bot', `<div class="app-reply"><button type="button" class="btn btn-ghost btn-sm" data-cmd-open="${esc(key)}">Open ${esc(d.label)}</button></div>`);
      b.querySelector('[data-cmd-open]')?.addEventListener('click', () => LAUNCH[key]());
    }
    return false;
  }
  if (it.intent === 'open') {
    const d = page(it.target), key = d && pageKey(d);
    if (!key || !LAUNCH[key]) return false;                               // not a page of this app: answer normally
    say(`Opened <b>${esc(d.label)}</b>.`, `Opening ${d.label}.`, speakAnswer);
    LAUNCH[key]();
    return true;
  }
  if (it.intent === 'search') {
    const where = it.scope === 'documents' ? ' in your documents' : it.scope === 'notes' ? ' in your notes' : '';
    say(`Searching for “${esc(it.query)}”${where}. Results are in the search panel.`, `Searching for ${it.query}.`, speakAnswer);
    openPalette(it.query);
    return true;
  }
  if (it.intent === 'task' && !web()) {
    say('Opened <b>AI tasks</b> with your request. Choose what it should read, then press <b>Start</b>; nothing runs before that.',
      'I opened AI tasks with your request. Press Start when it looks right.', speakAnswer);
    await openTasks();
    try { pickTemplate('custom'); $('#taskReq').value = it.request; $('#taskReq').focus(); } catch { /* the page shows its own error */ }
    return true;
  }
  if (it.intent === 'project') {
    say(`Opened <b>Projects</b> with the name “${esc(it.name)}”. Press <b>Create</b> to make it.`, 'I opened Projects with that name. Press Create to make it.', speakAnswer);
    await openProjects();
    const box = $('#projName'); if (box) { box.value = it.name; box.focus(); }
    return true;
  }
  if (it.intent === 'study_plan' || it.intent === 'task') {               // the Web app's AI tasks are agent workflows
    const ask = it.intent === 'study_plan'
      ? `ask the learning agent to create a learning plan for ${it.topic} over ${it.days} days`
      : `ask the productivity agent to ${it.request}`;
    return agentOffer(ask, speakAnswer);                                   // the offer card: nothing runs until Plan it, then Start
  }
  return false;
}
