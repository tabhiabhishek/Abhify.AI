/* 7.3.3 personal memory management rules for the Web app (same rules as backend/memory_review.py; shared cases in
   backend/tests/data/memory_review_cases.json). Pure: no storage, no network. */

export const DAY = 86400000;

export function norm(text) { return String(text || '').toLowerCase().replace(/[^\p{L}\p{N}\s_]/gu, ' ').split(/\s+/).filter(Boolean).join(' '); }

const REMEMBER = /^\s*(?:please\s+)?(?:remember(?:\s+that)?\b|don'?t\s+forget\b|note\s+(?:that|down)\b|keep\s+in\s+mind\b|save\s+(?:this|that)\b)/i;
export function isRememberRequest(text) { return REMEMBER.test(String(text || '')); }

export function retention(current, days, now) {
  if (days === null || days === undefined) return current ?? null;
  if (days <= 0) return null;
  return now + days * DAY;
}

export function expired(m, now) { return m.expires_at !== null && m.expires_at !== undefined && m.expires_at < now; }

export function review(memories, lastClosed, now, staleDays = 90) {
  const since = Math.max(lastClosed || 0, now - 7 * DAY);
  const learned = [...memories].sort((a, b) => b.created_at - a.created_at).filter((m) => m.created_at >= since).map((m) => m.id);
  const expiring = memories.filter((m) => m.expires_at !== null && m.expires_at !== undefined && m.expires_at >= now && m.expires_at <= now + 14 * DAY).map((m) => m.id);
  const gone = memories.filter((m) => expired(m, now)).map((m) => m.id);
  const stale = memories.filter((m) => !expired(m, now) && (m.last_used_at || m.updated_at) < now - staleDays * DAY).map((m) => m.id);
  const groups = new Map();
  for (const m of [...memories].sort((a, b) => a.id - b.id)) { const k = norm(m.content); groups.set(k, [...(groups.get(k) || []), m.id]); }
  const duplicates = [...groups.values()].filter((ids) => ids.length > 1);
  const something = learned.length || expiring.length || gone.length || stale.length || duplicates.length;
  return { due: (now - (lastClosed || 0)) >= 7 * DAY && Boolean(something), learned, expiring, expired: gone, stale, duplicates };
}
