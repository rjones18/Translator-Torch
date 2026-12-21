// Pure helpers shared by app.js and the Node tests (no DOM access here).

export const HISTORY_LIMIT = 10;
export const SPEEDS = [0.75, 1, 1.25];

// "12 / 1,000", plus whether the text is over the limit.
export function counter(text, max) {
  const n = [...text].length; // count characters, not UTF-16 code units (emoji, CJK)
  return { label: `${n.toLocaleString("en-US")} / ${max.toLocaleString("en-US")}`, over: n > max };
}

// Newest first, no duplicates of the same text + language pair, capped.
export function addToHistory(history, entry, limit = HISTORY_LIMIT) {
  const same = (h) => h.text === entry.text && h.target === entry.target;
  return [entry, ...history.filter((h) => !same(h))].slice(0, limit);
}

// History comes from localStorage, so treat it as untrusted: keep only well-formed entries.
export function parseHistory(raw, languages) {
  try {
    const list = JSON.parse(raw ?? "[]");
    if (!Array.isArray(list)) return [];
    return list.filter((h) =>
      h && typeof h.text === "string" && typeof h.translation === "string" &&
      typeof h.target === "string" && languages.has(h.target)
    ).slice(0, HISTORY_LIMIT);
  } catch {
    return [];
  }
}

// The languages you translate into most recently, for one-tap chips. Excludes the current one.
export function recentTargets(history, current, n = 4) {
  const seen = new Set([current]);
  const out = [];
  for (const h of history) {
    if (!seen.has(h.target)) {
      seen.add(h.target);
      out.push(h.target);
      if (out.length === n) break;
    }
  }
  return out;
}

// Swapping puts the translation in the input and flips the languages. With "Detect language"
// selected, the detected language becomes the new target.
export function swap({ source, target, detected, text, translation }) {
  const from = source === "auto" ? detected : source;
  if (!from) return null;
  return { source: target, target: from, text: translation || text, translation: "" };
}

// Share links carry the text and languages in the URL fragment, so they never reach the server
// or its logs.
export function shareUrl(base, { text, source, target }) {
  const params = new URLSearchParams({ text, from: source, to: target });
  return `${base.split("#")[0]}#${params}`;
}

export function parseShare(hash, languages, max) {
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  const text = (params.get("text") ?? "").slice(0, max * 2);
  const from = params.get("from");
  const to = params.get("to");
  if (!text.trim() || !languages.has(to)) return null;
  return { text, source: from === "auto" || languages.has(from) ? from : "auto", target: to };
}

export function nextSpeed(current) {
  return SPEEDS[(SPEEDS.indexOf(current) + 1) % SPEEDS.length];
}
