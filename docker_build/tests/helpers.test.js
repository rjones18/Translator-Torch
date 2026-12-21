import assert from "node:assert/strict";
import test from "node:test";

import {
  HISTORY_LIMIT, addToHistory, counter, nextSpeed, parseHistory, parseShare, recentTargets, shareUrl, swap,
} from "../static/helpers.js";

test("counter counts characters, not UTF-16 units", () => {
  assert.deepEqual(counter("héllo", 1000), { label: "5 / 1,000", over: false });
  assert.equal(counter("👋🏽", 10).label, "2 / 10"); // emoji + skin tone are 2 code points
  assert.equal(counter("日本語", 2).over, true);
});

test("history is newest first, de-duplicated and capped", () => {
  let h = [];
  for (let i = 0; i < HISTORY_LIMIT + 3; i++) h = addToHistory(h, { text: `t${i}`, target: "es" });
  assert.equal(h.length, HISTORY_LIMIT);
  assert.equal(h[0].text, `t${HISTORY_LIMIT + 2}`);

  h = addToHistory(h, { text: "t5", target: "es", translation: "new" });
  assert.equal(h[0].translation, "new");
  assert.equal(h.filter((e) => e.text === "t5").length, 1);

  h = addToHistory(h, { text: "t5", target: "fr" });
  assert.equal(h.filter((e) => e.text === "t5").length, 2, "same text into another language is kept");
});

test("parseHistory drops malformed or unknown entries", () => {
  const langs = new Map([["es", "Spanish"]]);
  const raw = JSON.stringify([
    { text: "hi", translation: "hola", target: "es" },
    { text: "hi", translation: "salut", target: "fr" },
    { text: 1, translation: "x", target: "es" },
    null,
  ]);
  assert.deepEqual(parseHistory(raw, langs), [{ text: "hi", translation: "hola", target: "es" }]);
  assert.deepEqual(parseHistory("not json", langs), []);
  assert.deepEqual(parseHistory('{"a":1}', langs), []);
  assert.deepEqual(parseHistory(null, langs), []);
});

test("swap flips languages and moves the translation into the input", () => {
  assert.deepEqual(
    swap({ source: "en", target: "es", detected: null, text: "Hello", translation: "Hola" }),
    { source: "es", target: "en", text: "Hola", translation: "" },
  );
  assert.equal(swap({ source: "auto", target: "es", detected: "fr", text: "Salut", translation: "Hola" }).target, "fr");
  assert.equal(swap({ source: "auto", target: "es", detected: null, text: "?", translation: "" }), null);
});

test("recentTargets lists distinct recent languages, excluding the current one", () => {
  const h = ["fr", "es", "fr", "ja", "de", "it", "ko"].map((target) => ({ target }));
  assert.deepEqual(recentTargets(h, "es"), ["fr", "ja", "de", "it"]);
  assert.deepEqual(recentTargets([], "es"), []);
});

test("share links round-trip through the URL fragment", () => {
  const langs = new Map([["es", "Spanish"], ["fr", "French"]]);
  const url = shareUrl("https://t.example/#old", { text: "Où est la gare ? & more", source: "auto", target: "es" });
  assert.ok(url.startsWith("https://t.example/#text="), "text travels in the fragment, not the query");
  const parsed = parseShare(new URL(url).hash, langs, 1000);
  assert.deepEqual(parsed, { text: "Où est la gare ? & more", source: "auto", target: "es" });
});

test("parseShare rejects bad links", () => {
  const langs = new Map([["es", "Spanish"]]);
  assert.equal(parseShare("#text=hi&to=xx", langs, 1000), null);
  assert.equal(parseShare("#to=es", langs, 1000), null);
  assert.equal(parseShare("", langs, 1000), null);
  assert.equal(parseShare("#text=hi&from=<x>&to=es", langs, 1000).source, "auto");
  assert.equal(parseShare(`#text=${"a".repeat(5000)}&to=es`, langs, 1000).text.length, 2000);
});

test("speed cycles 0.75 → 1 → 1.25 → 0.75", () => {
  assert.equal(nextSpeed(1), 1.25);
  assert.equal(nextSpeed(1.25), 0.75);
  assert.equal(nextSpeed(0.75), 1);
});
