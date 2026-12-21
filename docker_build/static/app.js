import {
  addToHistory, counter, nextSpeed, parseHistory, parseShare, recentTargets, shareUrl, swap,
} from "./helpers.js";

const $ = (id) => document.getElementById(id);
const form = $("translate-form");
const sourceSel = $("source");
const targetSel = $("target");
const textEl = $("text");
const output = $("translation");
const outputWrap = output.parentElement;
const detectedEl = $("detected");
const counterEl = $("counter");
const errorEl = $("error");
const submitBtn = $("submit");
const listenBtn = $("listen");
const listenLabel = $("listen-label");
const listenSourceBtn = $("listen-source");
const speedBtn = $("speed");
const downloadLink = $("download");
const copyBtn = $("copy");
const shareBtn = $("share");
const chipsEl = $("chips");
const historyList = $("history");
const historySection = $("history-section");
const toastEl = $("toast");

const MAX = Number(counterEl.dataset.max);
const LANGUAGES = new Map([...targetSel.options].map((o) => [o.value, o.textContent]));
const HISTORY_KEY = "translator-torch-history";
const THEME_KEY = "translator-torch-theme";
const TYPING_PAUSE_MS = 700;
const MIN_AUTO_CHARS = 2;

let detected = null;
let lastRequested = "";      // source|target|text of the newest request, to skip repeats
let inFlight = null;         // AbortController of the newest request
let requestSeq = 0;          // ignore responses that arrive after a newer request
let typingTimer = null;
let speed = 1;
let player = null;           // { audio, button }
const audioCache = new Map(); // "lang|text" -> blob URL
let history = load(HISTORY_KEY, (raw) => parseHistory(raw, LANGUAGES), []);

function load(key, parse, fallback) {
  try { return parse(localStorage.getItem(key)); } catch { return fallback; }
}

function save(key, value) {
  try { localStorage.setItem(key, value); } catch { /* private mode or storage blocked */ }
}

// ---------- small UI helpers ----------

let toastTimer;
function toast(message) {
  toastEl.textContent = message;
  toastEl.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastEl.hidden = true; }, 1800);
}

function showError(message) {
  errorEl.textContent = message;
  errorEl.hidden = !message;
}

function sourceLanguage() {
  return sourceSel.value === "auto" ? detected : sourceSel.value;
}

function updateCounter() {
  const { label, over } = counter(textEl.value.trim(), MAX);
  counterEl.textContent = label;
  counterEl.classList.toggle("over", over);
  submitBtn.disabled = over || !textEl.value.trim();
  const src = sourceLanguage();
  listenSourceBtn.hidden = !textEl.value.trim() || over || !LANGUAGES.has(src);
}

function setTranslation(text, target) {
  output.textContent = text;
  output.lang = target;
  listenBtn.disabled = copyBtn.disabled = shareBtn.disabled = !text;
  downloadLink.hidden = true;
  stopAudio();
}

function setDetected(code, name) {
  detected = code;
  const show = sourceSel.value === "auto" && name;
  detectedEl.hidden = !show;
  detectedEl.textContent = show ? `Detected: ${name}` : "";
  updateCounter();
}

function renderChips() {
  chipsEl.replaceChildren(...recentTargets(history, targetSel.value).map((code) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip";
    b.textContent = LANGUAGES.get(code);
    b.addEventListener("click", () => {
      targetSel.value = code;
      targetSel.dispatchEvent(new Event("change"));
    });
    return b;
  }));
}

function renderHistory() {
  historyList.replaceChildren(...history.map((h) => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "history-item";
    const src = document.createElement("span");
    src.className = "history-src";
    src.textContent = h.text;
    const dst = document.createElement("span");
    dst.className = "history-dst";
    const tag = document.createElement("span");
    tag.className = "history-lang";
    tag.textContent = LANGUAGES.get(h.target);
    const translated = document.createElement("span");
    translated.lang = h.target;
    translated.textContent = h.translation;
    dst.append(tag, translated);
    btn.append(src, dst);
    btn.addEventListener("click", () => {
      textEl.value = h.text;
      targetSel.value = h.target;
      lastRequested = `${sourceSel.value}|${h.target}|${h.text}`;
      setTranslation(h.translation, h.target);
      setDetected(null, "");
      renderChips();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
    li.append(btn);
    return li;
  }));
  historySection.hidden = history.length === 0;
  renderChips();
}

// Typing produces many intermediate translations; only keep the one you settled on.
function commitHistory() {
  const translation = output.textContent;
  const text = textEl.value.trim();
  if (!translation || !text) return;
  history = addToHistory(history, { text, translation, source: detected || sourceSel.value, target: output.lang });
  save(HISTORY_KEY, JSON.stringify(history));
  renderHistory();
}

// ---------- API ----------

async function postJSON(url, body, signal) {
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!resp.ok) {
    const data = await resp.json().catch(() => ({}));
    const err = new Error(data.error || "Something went wrong. Try again.");
    err.status = resp.status;
    throw err;
  }
  return resp;
}

async function translate({ auto = false } = {}) {
  const text = textEl.value.trim();
  if (!text || counter(text, MAX).over) return;
  const source = sourceSel.value;
  const target = targetSel.value;
  const key = `${source}|${target}|${text}`;
  if (auto && key === lastRequested) return;
  lastRequested = key;

  inFlight?.abort();
  inFlight = new AbortController();
  const seq = ++requestSeq;
  showError("");
  outputWrap.classList.add("loading");
  form.setAttribute("aria-busy", "true");
  try {
    const resp = await postJSON("/api/translate", { text, source, target }, inFlight.signal);
    const data = await resp.json();
    if (seq !== requestSeq) return;
    setTranslation(data.translation, target);
    setDetected(data.source, data.source_name);
    if (!auto) commitHistory();
  } catch (err) {
    if (err.name === "AbortError" || seq !== requestSeq) return;
    lastRequested = "";
    // While typing, a short fragment often can't be identified yet; wait for more text.
    if (auto && err.status === 422) return;
    showError(err.message);
  } finally {
    if (seq === requestSeq) {
      outputWrap.classList.remove("loading");
      form.removeAttribute("aria-busy");
    }
  }
}

// ---------- audio ----------

function stopAudio() {
  if (!player) return;
  player.audio.pause();
  player.button.classList.remove("playing");
  player.button.style.removeProperty("--progress");
  if (player.button === listenBtn) listenLabel.textContent = "🔊 Listen";
  player = null;
}

async function speak(text, lang, button) {
  if (player?.button === button) return stopAudio();
  stopAudio();
  const key = `${lang}|${text}`;
  showError("");
  button.disabled = true;
  try {
    let url = audioCache.get(key);
    if (!url) {
      const blob = await (await postJSON("/api/speech", { text, lang })).blob();
      url = URL.createObjectURL(blob);
      audioCache.set(key, url);
      if (audioCache.size > 20) {
        const [oldKey, oldUrl] = audioCache.entries().next().value;
        URL.revokeObjectURL(oldUrl);
        audioCache.delete(oldKey);
      }
    }
    if (button === listenBtn) {
      downloadLink.href = url;
      downloadLink.download = `translator-torch-${lang}.mp3`;
      downloadLink.hidden = false;
    }
    const audio = new Audio(url);
    audio.playbackRate = speed;
    audio.addEventListener("timeupdate", () => {
      if (audio.duration) button.style.setProperty("--progress", `${(audio.currentTime / audio.duration) * 100}%`);
    });
    audio.addEventListener("ended", stopAudio);
    player = { audio, button };
    button.classList.add("playing");
    if (button === listenBtn) listenLabel.textContent = "■ Stop";
    await audio.play();
  } catch (err) {
    stopAudio();
    // Some browsers (Safari) block playback that starts after a network wait. The audio is
    // cached now, so the next tap plays it immediately, inside the tap itself.
    showError(err.name === "NotAllowedError" ? "Tap again to play." : err.message || "Couldn't play the audio.");
  } finally {
    button.disabled = false;
  }
}

// ---------- events ----------

form.addEventListener("submit", (e) => {
  e.preventDefault();
  clearTimeout(typingTimer);
  translate();
});

textEl.addEventListener("input", () => {
  updateCounter();
  clearTimeout(typingTimer);
  if (!textEl.value.trim()) {
    inFlight?.abort();
    lastRequested = "";
    setTranslation("", targetSel.value);
    setDetected(null, "");
    return;
  }
  // translate() skips the request if nothing changed since the last one.
  if (textEl.value.trim().length >= MIN_AUTO_CHARS) {
    typingTimer = setTimeout(() => translate({ auto: true }), TYPING_PAUSE_MS);
  }
});

textEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    clearTimeout(typingTimer);
    translate();
  }
});
textEl.addEventListener("blur", commitHistory);
document.addEventListener("visibilitychange", () => { if (document.hidden) commitHistory(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") stopAudio(); });

// Changing either language re-translates so the output always matches the menus.
targetSel.addEventListener("change", () => {
  renderChips();
  if (textEl.value.trim()) translate();
});
sourceSel.addEventListener("change", () => {
  setDetected(null, "");
  if (textEl.value.trim()) translate();
});

listenBtn.addEventListener("click", () => {
  commitHistory();
  speak(output.textContent, output.lang, listenBtn);
});
listenSourceBtn.addEventListener("click", () => speak(textEl.value.trim(), sourceLanguage(), listenSourceBtn));

speedBtn.addEventListener("click", () => {
  speed = nextSpeed(speed);
  speedBtn.textContent = `${speed}×`;
  speedBtn.setAttribute("aria-label", `Playback speed ${speed}×`);
  if (player) player.audio.playbackRate = speed;
});

copyBtn.addEventListener("click", async () => {
  commitHistory();
  try {
    await navigator.clipboard.writeText(output.textContent);
    toast("Copied");
  } catch {
    showError("Couldn't copy. Select the text and copy it manually.");
  }
});

shareBtn.addEventListener("click", async () => {
  commitHistory();
  const url = shareUrl(location.href, { text: textEl.value.trim(), source: sourceSel.value, target: targetSel.value });
  try {
    if (navigator.share) {
      await navigator.share({ title: "Translator Torch", url });
    } else {
      await navigator.clipboard.writeText(url);
      toast("Link copied");
    }
  } catch (err) {
    if (err.name !== "AbortError") showError("Couldn't share. Copy the address bar instead.");
  }
});

$("clear").addEventListener("click", () => {
  commitHistory();
  textEl.value = "";
  textEl.dispatchEvent(new Event("input"));
  textEl.focus();
});

$("swap").addEventListener("click", () => {
  const next = swap({
    source: sourceSel.value, target: targetSel.value, detected,
    text: textEl.value, translation: output.textContent,
  });
  if (!next || !LANGUAGES.has(next.target)) {
    showError("Pick the source language first, then swap.");
    return;
  }
  commitHistory();
  showError("");
  sourceSel.value = next.source;
  targetSel.value = next.target;
  textEl.value = next.text;
  setTranslation("", next.target);
  setDetected(null, "");
  renderChips();
  if (next.text.trim()) translate();
});

$("clear-history").addEventListener("click", () => {
  history = [];
  save(HISTORY_KEY, "[]");
  renderHistory();
});

// ---------- theme ----------

const themeButtons = document.querySelectorAll("[data-theme-choice]");
function applyTheme(choice) {
  if (choice === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = choice;
  themeButtons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.themeChoice === choice)));
}
themeButtons.forEach((b) => b.addEventListener("click", () => {
  applyTheme(b.dataset.themeChoice);
  save(THEME_KEY, b.dataset.themeChoice);
}));
applyTheme(document.documentElement.dataset.theme || "system");

// ---------- start ----------

// Opens a share link, whether it's the page load or a link followed while already on the page.
function openSharedLink() {
  const shared = parseShare(location.hash, LANGUAGES, MAX);
  if (!shared) return;
  commitHistory();
  textEl.value = shared.text;
  sourceSel.value = shared.source;
  targetSel.value = shared.target;
  setTranslation("", shared.target);
  setDetected(null, "");
  renderChips();
  // Drop the fragment once it's loaded, so a refresh doesn't keep re-opening the shared text.
  window.history.replaceState(null, "", location.pathname + location.search);
  translate();
}
window.addEventListener("hashchange", openSharedLink);

updateCounter();
renderHistory();
openSharedLink();
