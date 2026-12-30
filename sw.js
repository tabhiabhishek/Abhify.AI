/* =====================================================================
   sw.js: Abhify.AI service worker

   Strategy
   * App shell (HTML, CSS, JS, icons): precached on install and served
     cache-first, so the app opens instantly and works with no network.
   * Navigations: network-first, falling back to the cached index.html.
   * API calls (/health, /chat, /news, ...): never cached here. app.js
     caches the content it needs in localStorage and shows Offline Mode.

   Bump CACHE_VERSION whenever shell files change, so users get the update.
   ===================================================================== */
const CACHE_VERSION = 'abhify-v10.5.0-dev.1';
// 5.6 Neural UI (7.0: Synapse, fonts bundled): the shell changed within the same app version, so the cache name carries a shell revision too
// (installed browsers drop the old cache and fetch the new shell). Bump SHELL_REV whenever shell files change.
const SHELL_REV = 'study1050.1';
const CACHE_NAME = `${CACHE_VERSION}+${SHELL_REV}`;
const SHELL = [
  './',
  './index.html',
  './styles.css',
  './app.js',
  './ondevice.js',          // small; the vendored engine (vendor/webllm) is cached on first use only
  './datasync-ui.js',       // 7.2 Data & Sync screen and the browser vault/sync engine (no network of their own)
  './vault.js',
  './sync-core.js',
  './study-ui.js',          // 7.2 Study tab: courses, practice, interview plan, STAR stories
  './study-core.js',
  './learning-core.js',     // 9.8: review scheduler, job gaps, dashboard series (shared with Windows and Android)
  './interview-bank.json',  // 9.8: written practice-interview questions with answer outlines
  './consent.js',          // 7.3 M1: Privacy Center rules (Web app / on-device)
  './memory-core.js',       // 7.3.3: memory review rules (Web app)
  './productivity-ui.js',   // 7.4: Calendar and Focus pages
  './ics-core.js',          // 7.4: .ics parsing and repeats (Web app)
  './focus-core.js',        // 7.4: Focus Mode rules (Web app)
  './hub-ui.js',            // 7.5: Today with Abhi, Goals & habits, the Web briefing
  './personal-context.js',  // 9.6 dev.2: unified personal context and the reply-language rule (in-browser AI)
  './memory-checks.js',     // 9.6 dev.3: memory checks (contradictions, duplicates, corrections)
  './workflow-core.js',     // 9.7 dev.1: shared workflow rules (Agent Workspace)
  './workflow-engine.js',   // 9.7 dev.2: the Web app's own workflow engine (in-browser AI)
  './agents.json',          // 9.7 dev.1: agent catalogue (read-only)
  './hub-core.js',          // 7.5: goal, habit, agenda and briefing rules (Web app)
  './career-ui.js',         // 7.6: Skills & jobs (My skills, weekly report, saved jobs)
  './skills-core.js',       // 7.6: skill mastery, weekly report and job match rules
  './research-ui.js',       // 7.7: research notebooks
  './workspace-ui.js',      // 9.7: the Agent Workspace screen
  './research-core.js',     // 7.7: sources, citation check, freshness
  './actions-ui.js',        // 7.8: Abhi actions (preview, confirm, activity log, undo)
  './actions-core.js',      // 7.8: phrase patterns, permission and log rules
  './os-ui.js',             // 8.0: Abhi overview, monthly review, habit reminders
  './app-guide.js',         // 8.9: the app guide for the on-device AI
  './app-guide.md',
  './os-core.js',           // 8.0: voice-first, AI suggestions, plans, monthly review, reminder rules
  './voice-core.js',        // 8.11: voice interruption (barge-in) rule
  './privacy-core.js',      // 9.0: AI Privacy Firewall rule + the Web network gateway
  './privacy-cases.json',   // 9.0: synthetic privacy checks (Settings → Test Privacy Firewall)
  './vision-ui.js',         // 7.9: Ask about an image (Windows app, local image model)
  './media-core.js',        // 9.9: shared media rules (subtitles, sections, search, citations, charts)
  './media-ui.js',          // 9.9 dev.3: Transcripts
  './chart-ui.js',          // 9.9 dev.5: Chart this
  './running-ui.js',        // 10.0 dev.2: Running now
  './command-ui.js',        // 10.0 dev.3: the command center in chat
  './integrations-ui.js',   // 10.0 dev.4: Integrations
  './related-ui.js',        // 10.0 dev.4: the Related panel
  './perf-ui.js',           // 10.2 (P5): the Performance Center
  './perf-core.js',
  './assist-core.js',       // 10.3 (P5-P7): understanding requests (the same cases as Windows and the phone)
  './assist-ui.js',
  './vocab-core.js',        // 10.3 (P1): personal vocabulary rules
  './vocab-ui.js',
  './bench-ui.js',          // 10.3 (P4): record benchmark clips (Windows)
  './web-backup.js',        // 10.0 dev.5: the Web app's backup file
  './recovery-kit.js',      // 10.4.0-dev.3: the Personal Recovery Kit (works offline)
  './recovery-kit-ui.js',
  './intent-core.js',       // 10.0 dev.1: command center rules
  './destinations.json',    // 10.0 dev.1: the one list of pages
  './connectors.json',      // 10.0 dev.1: outside connections
  './study-local.js',       // Study without a backend (Web app / on-device): this browser's storage only
  './study-tracks.json',
  './skills-taxonomy.json',
  './mock-data.js',
  './manifest.json',
  './favicon.ico',
  './brand/logo-mark-96.png',
  './fonts/Inter.ttf',        // 7.0 Synapse type: bundled so the shell renders offline (SIL OFL, fonts/OFL-*.txt)
  './fonts/SpaceGrotesk.ttf',
  './fonts/JetBrainsMono.ttf',
  './brand/logo-320.png',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/maskable-512.png',
  './icons/apple-touch-icon.png',
];
const OPTIONAL_SHELL = new Set(['./mock-data.js']);   // 8.0: not in the standalone Web package (see install)
const API_PATHS = ['/health', '/ping', '/router', '/chat', '/news', '/generate-question', '/generate-mcq', '/transcribe', '/voice',
                   '/knowledge', '/progress', '/memory', '/privacy', '/preferences', '/calendar', '/focus', '/goals', '/habits', '/hub', '/research', '/actions', '/os', '/vision', '/ocr', '/conversations', '/system', '/setup',
                   '/backup', '/storage', '/companion', '/updates', '/models', '/tasks', '/workflows', '/agents', '/projects', '/suggestions', '/discover', '/briefing', '/search', '/plan', '/skills', '/agent', '/eval', '/career', '/realtime', '/providers', '/identity', '/datasync', '/learn', '/graph', '/routines', '/media', '/transcripts', '/running', '/integrations', '/recovery-kit', '/docs', '/redoc', '/openapi.json'];   // 8.5-8.7: /graph, /routines, /media

self.addEventListener('install', (event) => {
  // cache: 'reload' bypasses the browser's HTTP cache, so a new service worker always stores the current app files
  // 8.0 fix: the standalone Web package leaves out mock-data.js (desktop sample data). With addAll, that single 404 made the
  // whole install fail ("redundant"), so the Web app had no offline cache. Optional files may be missing; any other missing
  // file still fails the install, as before.
  // Each file: fetch (bypassing the HTTP cache), require HTTP 200 unless optional, then put (put replaces an existing
  // entry). If a put is rejected but the entry is in the cache anyway, that is enough. A missing required file still fails.
  event.waitUntil(caches.open(CACHE_NAME).then((c) => Promise.all(SHELL.map((u) => {
    const req = new Request(u, { cache: 'reload' });
    return fetch(req).then((res) => {
      if (!res.ok) throw new Error(`${u}: HTTP ${res.status}`);
      return c.put(req, res).catch((e) => c.match(req).then((hit) => { if (!hit) throw e; }));
    }).catch((e) => { if (!OPTIONAL_SHELL.has(u)) throw e; });
  }))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  // Remove caches from older versions.
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;                            // POSTs go straight to the network
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;             // cross-origin API / links: untouched
  if (API_PATHS.some((p) => url.pathname === p || url.pathname.startsWith(p + '/'))) return;

  // Page navigations: try the network (fresh deploys), fall back to the cached shell.
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        // 8.0 readiness fix: clone before the page reads the body (cloning later threw "Response body is already used", so the
        // offline copy of the page never refreshed), and never store an error page as the offline shell
        .then((res) => { if (res.ok) { const copy = res.clone(); caches.open(CACHE_NAME).then((c) => c.put('./index.html', copy)); } return res; })
        .catch(() => caches.match('./index.html'))
    );
    return;
  }

  // Static assets: cache-first, then network (and remember the result).
  event.respondWith(
    caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open(CACHE_NAME).then((c) => c.put(req, copy)); }
      return res;
    }))
  );
});
