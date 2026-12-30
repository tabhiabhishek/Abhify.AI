/* 10.3 (P5–P7) Assistant understanding in chat, Windows and Web. Typed and spoken requests pass through here first, so both are
   routed the same way. The rules are assist-core.js (the same cases as the Windows backend and the phone); nothing is sent
   anywhere to decide.
   - Unsure → one short question with choices (never a guess).
   - "find / search / look up" is not always your own things: a general question is answered, "search the web for …" is a
     web search (the existing "Ask every time" check still runs), and "find my …" searches this device.
   - Delete: Abhi finds the item and opens it so you can delete it with its own Delete button. Abhi deletes nothing.
   - Things the app can't do get an honest answer instead of a pretend success.
   - Follow-ups ("which one is faster?") to an ONLINE model: online models get the current message only (9.1), so the follow-up
     is rewritten here into a full question and shown to you to send, edit or cancel. The AI Privacy Firewall still checks it.
   Everything else (open a page, search your things, AI tasks, projects, study plans, Abhi actions) is left to the existing
   command center, which already says what it did.
   Uses app.js globals: $, esc, addMsg, sendChat, openPalette, palFilter, PAGES, state, cloudModel, speak, voice, PLATFORM. */
import { understand, needsClarify, resolveFollowup } from './assist-core.js';

const SEARCH_TYPE = { chat: 'conversation', memory: 'memory', document: 'document', project: 'project', task: 'task' };

function names() {
  const n = ['abhi', 'abhify'];
  try { const own = String(state.assistantName || '').trim().toLowerCase(); if (own && !n.includes(own)) n.push(own); } catch { /* not set */ }
  return n;
}

function card(html, spoken, speakAnswer) {
  const b = addMsg('bot', `<div class="app-reply assist-card" role="status">${html}</div>`);
  if (spoken && speakAnswer && voice?.first) speak(spoken, 'action');
  return b;
}

function chips(options) {
  return `<div class="row assist-chips" role="group" aria-label="Choose one">${options.map((o, i) =>
    `<button type="button" class="btn btn-ghost btn-sm" data-assist-opt="${i}">${esc(o.label)}</button>`).join('')}</div>`;
}

/** Wires the choice buttons of [bubble]; each choice runs once, then the buttons are disabled. */
function onChoice(bubble, options, run) {
  bubble.querySelectorAll('[data-assist-opt]').forEach((btn) => btn.addEventListener('click', () => {
    bubble.querySelectorAll('[data-assist-opt]').forEach((x) => { x.disabled = true; });
    btn.classList.add('active');
    run(options[Number(btn.dataset.assistOpt)]);
  }));
}

function online() {
  try { return Boolean(state.chatModel && cloudModel(state.chatModel)?.cloud); } catch { return false; }
}

/** The "Send as" card for a follow-up rewritten on this device: editable, sent only when you press Send. */
function sendAs(original, rewritten, speakAnswer) {
  const b = card(`<p>Online models only get this message, not the conversation before it, so I wrote your follow-up as a full question. Check it, then send:</p>
    <label class="sr-only" for="assistRw">Question to send</label>
    <textarea id="assistRw" class="assist-rw" rows="2">${esc(rewritten)}</textarea>
    <div class="row"><button type="button" class="btn btn-primary btn-sm" data-assist-send>Send</button>
    <button type="button" class="btn btn-ghost btn-sm" data-assist-orig>Send as typed</button>
    <button type="button" class="btn btn-ghost btn-sm" data-assist-cancel>Cancel</button></div>`,
  'I wrote your follow-up as a full question. Check it on screen and press Send.', speakAnswer);
  const box = b.querySelector('.assist-rw');
  const done = () => b.querySelectorAll('button, textarea').forEach((x) => { x.disabled = true; });
  b.querySelector('[data-assist-send]').addEventListener('click', () => { const t = box.value.trim(); if (!t) return; done(); sendChat(t, { speakAnswer, routed: true }); });
  b.querySelector('[data-assist-orig]').addEventListener('click', () => { done(); sendChat(original, { speakAnswer, routed: true }); });
  b.querySelector('[data-assist-cancel]').addEventListener('click', () => { done(); box.closest('.assist-card').insertAdjacentHTML('beforeend', '<p class="muted">Cancelled. Nothing was sent.</p>'); });
  box.focus();
  return true;
}

/** 'handled' = answered here (a question, a card, an honest "can't"); 'chat' = straight to the answer (skip the command center);
 *  null = the existing path decides. [prev] = {q, a} of the last turn of this chat (the raw answer text). */
export async function route(text, { speakAnswer = false, prev = null } = {}) {
  let u;
  try { u = understand(text, PAGES || [], { names: names(), apps: [], media: false }); } catch { return null; }

  // P7 follow-ups (before anything else: "which one is faster?" is not a command)
  const f = resolveFollowup(u.text || text, prev?.q || '', prev?.a || '');
  if (f.follow_up) {
    if (f.ambiguous) {
      if (f.items.length) {
        const opts = f.items.slice(0, 6).map((it) => ({ label: it }));
        const b = card(`<p>Which one do you mean?</p>${chips(opts)}`, 'Which one do you mean? Choose on screen.', speakAnswer);
        onChoice(b, opts, (o) => sendChat(`${text} (${o.label})`, { speakAnswer, routed: true }));
      } else card('<p>Which one do you mean? Say or type its name, and I\'ll answer about it.</p>', 'Which one do you mean? Please say its name.', speakAnswer);
      return 'handled';
    }
    if (f.rewritten && online()) return sendAs(text, f.rewritten, speakAnswer) ? 'handled' : null;
    return null;                                                       // a local model sees this chat's earlier turns itself
  }

  if (needsClarify(u)) {
    const q = u.clarify?.question || 'What would you like me to do?';
    const opts = u.clarify?.options || [];
    const b = card(`<p>${esc(q)}</p>${opts.length ? chips(opts) : ''}`, q, speakAnswer);
    onChoice(b, opts, (o) => {
      if (o.id === 'personal_search') openPalette(u.query || text);
      else if (o.id === 'web_search') sendChat(`Search the web for ${u.query || text}`, { speakAnswer, routed: true });
      else sendChat(text, { speakAnswer, routed: true });
    });
    return 'handled';
  }

  if (u.category === 'personal_data' && u.op === 'delete') {
    const type = SEARCH_TYPE[u.kind] || '';
    const what = u.target ? `“${esc(u.target)}”` : `your ${esc(u.kind || 'items')}`;
    const pal = PLATFORM !== 'web' && state.apiBase !== null && !state.remote && state.engine !== 'device';
    card(`<p><b>Understood:</b> delete ${esc(u.kind || 'item')} ${u.target ? what : ''}</p>
      <p><b>What happens:</b> I ${pal ? 'search for it here so you can open it' : 'open the search so you can find it'} and delete it with its own <b>Delete</b> button.
      <b>I don't delete anything</b>${u.every ? ', and I never delete many things at once' : ''}.</p>`,
    'I opened the search. Open the item and delete it with its own Delete button.', speakAnswer);
    try { if (palFilter) palFilter.type = type; } catch { /* older palette */ }
    openPalette(u.target || '');
    return 'handled';
  }

  if (u.category === 'unsupported' || u.category === 'system') {
    card(`<p>${esc(u.reason || 'I can\'t do that from Abhify.AI.')}</p>`, u.reason, speakAnswer);
    return 'handled';
  }

  // "search the web for …" and general questions phrased as "find …" go to the answer, not to a search of your own things
  if (u.category === 'web_search' || (u.category === 'knowledge' && u.query !== undefined)) return 'chat';
  return null;
}
