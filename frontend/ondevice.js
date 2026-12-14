/* =====================================================================
   ondevice.js: "Abhify Lite": the AI runs ON THIS DEVICE (phone or computer browser), no PC needed.

   * Engine: WebLLM 0.2.85 on the device's GPU through WebGPU, vendored with pinned hashes
     (vendor/webllm/VENDORED.md). The model libraries (WebAssembly) are served from this app, never
     fetched from a third-party code host. Loaded lazily: PC-mode users never download it.
   * Model weights: downloaded ONCE, only after the user confirms (sizes shown), from
     huggingface.co/mlc-ai over HTTPS, and kept in the browser's cache. Nothing the user types
     leaves the device.
   * Data: conversations and memories in this browser's IndexedDB. Clearing site data removes them.
   ===================================================================== */
const VENDOR = new URL('./vendor/webllm/', import.meta.url);
const LIB = 'web-llm-0.2.85.js';

/** Small models only: what fits a phone. Sizes measured from each model's ndarray-cache.json. */
export const MODELS = {
  'Qwen2.5-1.5B-Instruct-q4f16_1-MLC': {
    label: 'Qwen 2.5 · 1.5B', lib: 'Qwen2-1.5B-Instruct-q4f16_1_cs1k-webgpu.wasm', downloadMB: 869, memoryMB: 1630,
    note: 'Better answers; for phones with 6 GB RAM or more.',
  },
  'Llama-3.2-1B-Instruct-q4f16_1-MLC': {
    label: 'Llama 3.2 · 1B', lib: 'Llama-3.2-1B-Instruct-q4f16_1_cs1k-webgpu.wasm', downloadMB: 695, memoryMB: 880,
    note: 'Lighter; for most phones (and iPhones, which don\'t report their memory).',
  },
  // 9.0 (owner's 9.4 list): stronger models for devices that report 8 GB of memory or more (Chrome caps the report at 8).
  // Sizes from huggingface.co/mlc-ai; memory from WebLLM's own figures (estimates, not measured on this device).
  'Qwen2.5-3B-Instruct-q4f16_1-MLC': {
    label: 'Qwen 2.5 · 3B', lib: 'Qwen2.5-3B-Instruct-q4f16_1_cs1k-webgpu.wasm', downloadMB: 1748, memoryMB: 2505, minMemoryGB: 8,
    note: 'Stronger answers and many languages; for computers and phones with 8 GB of memory or more.',
  },
  'Llama-3.2-3B-Instruct-q4f16_1-MLC': {
    label: 'Llama 3.2 · 3B', lib: 'Llama-3.2-3B-Instruct-q4f16_1_cs1k-webgpu.wasm', downloadMB: 1817, memoryMB: 2264, minMemoryGB: 8,
    note: 'Stronger answers in English; for computers and phones with 8 GB of memory or more.',
  },
};

/** 9.0: every model with whether it fits this browser and why (pure). The default pick (chooseModel) is unchanged. */
export function listModels({ webgpu, deviceMemory, storageFreeMB }) {
  return Object.entries(MODELS).map(([id, m]) => {
    const why = !webgpu ? 'this browser has no WebGPU'
      : deviceMemory !== undefined && deviceMemory < (m.minMemoryGB || (m.memoryMB > 1000 ? 6 : 4)) ? `needs about ${m.minMemoryGB || (m.memoryMB > 1000 ? 6 : 4)} GB of memory; this device reports ${deviceMemory} GB`
        : deviceMemory === undefined && m.minMemoryGB ? 'this browser doesn\'t report its memory, so the larger models aren\'t offered'
          : storageFreeMB != null && storageFreeMB < m.downloadMB * 1.1 ? `needs about ${Math.ceil(m.downloadMB * 1.1)} MB of browser storage; ${storageFreeMB} MB free`
            : null;
    return { modelId: id, ...m, fits: !why, why };
  });
}

/** Pure: choose a model from what the browser reports. deviceMemory is in GB, rounded and capped at 8
 *  by Chrome; Safari and Firefox don't report it (undefined). storageFreeMB (7.0.2): what the browser says this site
 *  may still store (StorageManager.estimate); a model is only offered when it fits with 10 % headroom. */
export function chooseModel({ webgpu, deviceMemory, storageFreeMB }) {
  if (!webgpu) {
    return { ok: false, reason: 'This browser can\'t run the AI on this device (no WebGPU). Use Chrome on Android 12+, or Safari on iOS 26+, or connect to your computer instead.' };
  }
  if (deviceMemory !== undefined && deviceMemory < 4) {
    return { ok: false, reason: `This device reports about ${deviceMemory} GB of memory, too little for an on-device AI model. Connect to your computer instead.` };
  }
  let id = deviceMemory !== undefined && deviceMemory >= 6 ? 'Qwen2.5-1.5B-Instruct-q4f16_1-MLC' : 'Llama-3.2-1B-Instruct-q4f16_1-MLC';
  const known = storageFreeMB !== undefined && storageFreeMB !== null;
  if (known && storageFreeMB < MODELS[id].downloadMB * 1.1) id = 'Llama-3.2-1B-Instruct-q4f16_1-MLC';
  if (known && storageFreeMB < MODELS[id].downloadMB * 1.1) {
    return { ok: false, reason: `This browser lets the site store about ${storageFreeMB} MB; the smallest model needs about ${Math.ceil(MODELS[id].downloadMB * 1.1)} MB. Free some space or connect to your computer instead.` };
  }
  return { ok: true, modelId: id, ...MODELS[id] };
}

/** 7.0.2: what this browser can tell about the device, each fact labelled. Browsers can't see the real CPU, RAM or GPU
 *  model: navigator.deviceMemory is a rounded estimate that browsers may cap, hardwareConcurrency is the number of
 *  logical processors the browser exposes, and the GPU adapter's info is what the browser chooses to reveal. */
export async function capabilities(nav = navigator, win = globalThis) {
  const facts = [];
  const fact = (label, value, source) => facts.push({ label, value: value ?? 'not reported', source: value == null ? 'unavailable' : source });
  fact('Secure context (HTTPS or localhost)', win.isSecureContext ? 'yes' : 'no (WebGPU and storage need it)', 'verified');
  fact('WebAssembly', typeof win.WebAssembly === 'object' ? 'supported' : 'not supported', 'verified');
  let adapter = null;
  if (nav.gpu) adapter = await nav.gpu.requestAdapter().catch(() => null);
  fact('WebGPU', nav.gpu ? (adapter ? 'available' : 'API present, but no usable GPU adapter') : 'not supported by this browser', 'verified');
  if (adapter) {
    const info = adapter.info || {};
    const name = [info.vendor, info.architecture, info.description].filter(Boolean).join(' · ');
    fact('GPU adapter (as reported by the browser)', name || null, 'estimate');
    fact('GPU max buffer size', adapter.limits?.maxBufferSize ? `${Math.round(adapter.limits.maxBufferSize / 1048576)} MB` : null, 'verified');
  }
  fact('Logical processors', nav.hardwareConcurrency || null, 'estimate');
  fact('Device memory', nav.deviceMemory !== undefined ? `about ${nav.deviceMemory} GB (rounded and possibly capped by the browser)` : null, 'estimate');
  let storageFreeMB = null;
  const est = await nav.storage?.estimate?.().catch(() => null);
  if (est?.quota) storageFreeMB = Math.floor((est.quota - (est.usage || 0)) / 1e6);
  fact('Storage this site may use', storageFreeMB !== null ? `about ${storageFreeMB} MB` : null, 'estimate');
  fact('Cross-origin isolated', win.crossOriginIsolated ? 'yes' : 'no (not needed for WebGPU)', 'verified');
  return { facts, webgpu: Boolean(adapter), deviceMemory: nav.deviceMemory, storageFreeMB };
}

/** Pure: the messages sent to the on-device model (system prompt + memories + recent history). */
export function buildMessages(userText, history = [], memories = [], userName = '', assistantName = 'Abhify') {
  const who = assistantName && assistantName !== 'Abhify' ? `${assistantName}, the user's AI assistant in the Abhify.AI app (the user chose the name ${assistantName})` : 'Abhify, the AI assistant of the Abhify.AI app';
  let system = `You are ${who}, a friendly AI/ML learning companion running entirely on the user's own device. `
    + 'Be concise and clear; use short paragraphs or bullet points. If you are not sure, say so instead of inventing facts. '
    + 'You have no internet access and no access to documents on this device.';
  if (userName) system += ` The user's name is ${userName}.`;
  if (memories.length) system += '\n\nThings the user asked you to remember:\n' + memories.slice(-20).map((m) => `- ${m.content}`).join('\n');
  const recent = history.slice(-8).map((m) => ({ role: m.role === 'user' ? 'user' : 'assistant', content: m.content }));
  return [{ role: 'system', content: system }, ...recent, { role: 'user', content: userText }];
}

/** Pure: "remember that …" / "remember: …" → the fact to store, else null. */
export function memoryCommand(text) {
  const m = String(text).trim().match(/^(?:please\s+)?remember(?:\s+that)?[:,]?\s+(.{3,300})$/i);
  return m ? m[1].trim().replace(/[.!]+$/, '') : null;
}

/* ---------------------------------------------------------------- engine */
let webllm = null;
let engine = null;
let loadedId = null;

async function lib() {
  webllm ??= await import(new URL(LIB, VENDOR).href);
  return webllm;
}

async function appConfig(modelId) {
  const w = await lib();
  const rec = w.prebuiltAppConfig.model_list.find((m) => m.model_id === modelId);
  if (!rec) throw new Error(`Unknown model ${modelId}`);
  return { model_list: [{ ...rec, model_lib: new URL(MODELS[modelId].lib, VENDOR).href }] };   // our pinned copy
}

export async function support(preferred = null) {
  const c = await capabilities();
  const pick = chooseModel(c);
  const want = preferred && listModels(c).find((m) => m.modelId === preferred && m.fits);     // 9.0: your choice, if it fits
  return { ...c, ...(want ? { ok: true, ...want } : pick), choices: listModels(c) };
}

/** 7.0.2: a real answer from the loaded model before the app calls it ready. */
export async function selfTest() {
  const t = Date.now();
  const reply = await chat([{ role: 'user', content: 'Reply with exactly: OK' }]);
  return { ok: Boolean(reply && reply !== '…'), reply: String(reply).slice(0, 40), seconds: Math.round((Date.now() - t) / 100) / 10 };
}

export async function isDownloaded(modelId) {
  const w = await lib();
  return w.hasModelInCache(modelId, await appConfig(modelId)).catch(() => false);
}

export async function load(modelId, onProgress = () => {}) {
  if (engine && loadedId === modelId) return;
  const w = await lib();
  engine = await w.CreateMLCEngine(modelId, {
    appConfig: await appConfig(modelId),
    initProgressCallback: (p) => onProgress({ progress: p.progress, text: p.text }),
  });
  loadedId = modelId;
}

export function ready() { return Boolean(engine); }
/** 8.13: frees the model's (graphics) memory; the files stay downloaded and it loads again on the next question. */
export async function release() { if (engine) { try { await engine.unload(); } catch { /* already gone */ } } engine = null; loadedId = null; }
export function loadedModel() { return loadedId; }

export async function chat(messages, { maxTokens = 600, json = false } = {}) {   // 7.2 Study: longer lessons, JSON answers
  if (!engine) throw new Error('The on-device AI isn\'t loaded yet.');
  const r = await engine.chat.completions.create({ messages, temperature: 0.3, max_tokens: Math.min(2000, maxTokens),
    ...(json ? { response_format: { type: 'json_object' } } : {}) });
  return r.choices[0]?.message?.content?.trim() || '…';
}

export async function remove(modelId) {
  const w = await lib();
  if (engine && loadedId === modelId) { await engine.unload(); engine = null; loadedId = null; }
  await w.deleteModelAllInfoInCache(modelId, await appConfig(modelId));
}

/* ---------------------------------------------------------------- device-local storage (IndexedDB) */
const DB_NAME = 'abhify-device', DB_VERSION = 1;
let dbp = null;

function db() {
  dbp ??= new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const d = req.result;
      d.createObjectStore('messages', { keyPath: 'id', autoIncrement: true }).createIndex('cid', 'cid');
      d.createObjectStore('memories', { keyPath: 'id', autoIncrement: true });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return dbp;
}

async function tx(store, mode, fn) {
  const d = await db();
  return new Promise((resolve, reject) => {
    const t = d.transaction(store, mode);
    const out = fn(t.objectStore(store));
    t.oncomplete = () => resolve(out && 'result' in out ? out.result : out);
    t.onerror = () => reject(t.error);
  });
}

export const local = {
  addMessage: (cid, role, content) => tx('messages', 'readwrite', (s) => s.add({ cid, role, content, at: Date.now() })),
  history: (cid) => tx('messages', 'readonly', (s) => s.index('cid').getAll(cid)),
  allMessages: () => tx('messages', 'readonly', (s) => s.getAll()),            // 7.3.4: local search in this browser
  addMemory: (content, extra = {}) => { const now = Date.now();      // 7.3.3: details live in the record itself (no schema change)
    return tx('memories', 'readwrite', (s) => s.add({ content, at: now, created_at: now, updated_at: now, category: 'general',
      source_detail: 'saved from chat when you asked', ...extra })); },
  memories: () => tx('memories', 'readonly', (s) => s.getAll()),
  updateMemory: async (id, fields) => {
    const cur = await tx('memories', 'readonly', (s) => s.get(id));
    if (!cur) return null;
    const next = { ...cur, ...fields, updated_at: 'content' in fields || 'purpose' in fields || 'expires_at' in fields ? Date.now() : (cur.updated_at ?? cur.at) };
    await tx('memories', 'readwrite', (s) => s.put(next));
    return next;
  },
  deleteMemory: (id) => tx('memories', 'readwrite', (s) => s.delete(id)),
  clearAll: () => Promise.all([tx('messages', 'readwrite', (s) => s.clear()), tx('memories', 'readwrite', (s) => s.clear())]),
};
