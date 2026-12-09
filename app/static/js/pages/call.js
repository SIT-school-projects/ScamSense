// Call_Page: the phone call test (the call category, added 8 Dec; spec.md sections 3, 4 and 7).
// Reworked 9 Dec to look like a real phone call. The phone on the left shows the caller,
// the call state, a call clock and round call buttons (answer, mute, speak, hang up).
// Hanging up opens the "scam or real?" choice on the phone screen. The transcript, the
// reply box and any notices sit in a panel beside the phone.
//
// One AI phone call: the phone rings, the learner answers, talks (microphone where the
// browser supports speech recognition, or typing), then hangs up with a verdict:
// scam or real. The caller's lines are spoken with the browser's speech synthesis.
// Nothing is recorded: speech is turned into text by the browser, and the server hides
// numbers before the AI sees them.
// All text is in the learner's language (t, plural). Voice and microphone use speechLang().
// If the device has no voice for that language the call is text-only.
import { api, errorText } from "../lib/api.js";
import { initialOf } from "../lib/apps.js";
import { lang, plural, speechLang, t } from "../lib/i18n.js";
import { loginUrl } from "../lib/nav.js";
import { allPassed } from "../lib/views.js";
import { announce, clear, el, showError } from "../ui/dom.js";

const main = document.getElementById("main");
const category = main ? main.dataset.category || "" : "";
const startSection = document.getElementById("call-start");
const startButton = document.getElementById("start-call");
const startMessage = document.getElementById("start-message");
const root = document.getElementById("call-root");

const onUnauthorized = () => location.assign(loginUrl(location.pathname));
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition || null;
const synth = window.speechSynthesis || null;

// Ringtone while the phone rings (app/static/audio). Browsers may block sound that
// starts without a click; the call still works silently if they do.
const RINGTONE_URL = "/static/audio/cyberpunk-2077-phone-call.mp3";
let ringtone = null;

function startRingtone() {
  if (typeof Audio !== "function") return;
  try {
    ringtone = new Audio(RINGTONE_URL);
    ringtone.loop = true;
    ringtone.volume = 0.7;
    const playing = ringtone.play();
    if (playing && typeof playing.catch === "function") playing.catch(() => {});
  } catch {
    ringtone = null;
  }
}

function stopRingtone() {
  if (!ringtone) return;
  try {
    ringtone.pause();
    ringtone.currentTime = 0;
  } catch {
    // nothing to stop
  }
  ringtone = null;
}

function guard(event) {
  event.preventDefault();
  event.returnValue = "";
}

// A voice for the page language, or null. English may use the browser's default voice;
// other languages never do (a voice for another language reads them badly).
function pickVoice() {
  if (!synth) return null;
  const voices = synth.getVoices();
  const wanted = speechLang().replace("_", "-").toLowerCase();
  const base = wanted.slice(0, 2);
  const norm = (v) => String(v.lang || "").replace("_", "-").toLowerCase();
  return voices.find((v) => norm(v) === wanted)
    || (base === "en" ? voices.find((v) => /^en-(sg|gb)/.test(norm(v))) : null)
    || voices.find((v) => norm(v).startsWith(base))
    || (base === "zh" ? voices.find((v) => norm(v).startsWith("cmn")) : null)
    || null;
}

// ---------- Call screen pieces ----------

const SVG_NS = "http://www.w3.org/2000/svg";
const ICON = {
  phone: ["M5 4h3.5l1.8 4.5-2.3 1.4a11.5 11.5 0 0 0 6.1 6.1l1.4-2.3L19 15.5V19a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"],
  speaker: ["M11 5 6 9H3v6h3l5 4z", "M15.5 8.5a5 5 0 0 1 0 7", "M18.5 5.5a9 9 0 0 1 0 13"],
  speakerOff: ["M11 5 6 9H3v6h3l5 4z", "M16 9.5l5 5", "M21 9.5l-5 5"],
  mic: ["M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z", "M5 11a7 7 0 0 0 14 0", "M12 18v3"],
};

// A small line icon. Decorative: every button also has a visible text label.
function icon(paths) {
  const svg = document.createElementNS(SVG_NS, "svg");
  for (const [name, value] of [["viewBox", "0 0 24 24"], ["width", "26"], ["height", "26"],
    ["aria-hidden", "true"], ["focusable", "false"]]) {
    svg.setAttribute(name, value);
  }
  for (const d of paths) {
    const path = document.createElementNS(SVG_NS, "path");
    for (const [name, value] of [["d", d], ["fill", "none"], ["stroke", "currentColor"], ["stroke-width", "2"],
      ["stroke-linecap", "round"], ["stroke-linejoin", "round"]]) {
      path.setAttribute(name, value);
    }
    svg.appendChild(path);
  }
  return svg;
}

// A round call button with its label underneath, like a phone's call screen.
function roundButton(text, paths, kind) {
  const iconBox = el("span", { class: "call-btn__icon", "aria-hidden": "true" }, icon(paths));
  const label = el("span", { class: "call-btn__label" }, text);
  const button = el("button", { type: "button", class: ["call-btn", `call-btn--${kind}`] }, iconBox, label);
  return { button, label, iconBox };
}

function setIcon(control, paths) {
  clear(control.iconBox);
  control.iconBox.appendChild(icon(paths));
}

// The phone: caller avatar and name, call state, call clock, call buttons, and a sheet
// that slides up for the scam-or-real choice.
function buildPhone(call) {
  const avatar = el("span", { class: "call-avatar", "aria-hidden": "true" }, initialOf(call.caller_id));
  const state = el("p", { class: "call-phone__state" });
  const clock = el("p", { class: "call-phone__clock", "aria-hidden": "true" });
  const controls = el("div", { class: "call-phone__controls" });
  const sheet = el("div", { class: "call-sheet", role: "group", "aria-label": t("call.hangup") });
  sheet.hidden = true;
  const box = el("div", { class: "call-phone" },
    el("div", { class: "call-phone__screen" },
      el("span", { class: "call-phone__notch", "aria-hidden": "true" }),
      el("div", { class: "call-phone__who" }, avatar,
        el("p", { class: "call-phone__name" }, call.caller_id), state, clock),
      controls, sheet));
  return { box, avatar, state, clock, controls, sheet };
}

// The panel beside the phone: transcript, reply box, notices, then the debrief.
function buildSide(title) {
  const body = el("div", { class: "call-side__body stack" });
  const panel = el("aside", { class: "call-side", "aria-label": title || t("call.result") },
    title ? el("h2", { class: "call-side__title" }, title) : null, body);
  return { panel, body };
}

function layout(phone, side) {
  clear(root);
  root.appendChild(el("div", { class: "call-layout" }, phone.box, side.panel));
}

// The call clock (mm:ss) on the phone screen. Decorative, so hidden from screen readers.
function startClock(node) {
  const began = Date.now();
  let stopped = false;
  const show = () => {
    const s = Math.floor((Date.now() - began) / 1000);
    node.textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  };
  show();
  const id = setInterval(show, 1000);
  return {
    stop() {
      if (stopped) return;
      stopped = true;
      clearInterval(id);
    },
  };
}

// ---------- Flow ----------

async function start() {
  startButton.disabled = true;
  clear(startMessage);
  const { ok, status, data } = await api("POST", "/api/calls/start", undefined, { onUnauthorized, timeoutMs: 45000 });
  if (ok && data && data.attempt_id) {
    ring(data);
    return;
  }
  if (status === 401) return;
  let box;
  if (status === 403) {
    box = el("div", { class: "notice", role: "alert" }, el("p", {}, t("call.locked")),
      el("p", {}, el("a", { href: `/training/${encodeURIComponent(category)}` }, t("call.go_training"))));
    announce(t("call.locked"));
  } else {
    const text = errorText(status, data);
    box = el("div", { class: "error-box", role: "alert" }, el("p", {}, text));
    announce(text);
  }
  startMessage.appendChild(box);
  startButton.disabled = false;
}

// The phone rings; answering is a click, which also lets the browser play speech.
function ring(call) {
  startSection.hidden = true;
  root.hidden = false;
  const phone = buildPhone(call);
  phone.avatar.classList.add("call-avatar--ringing");
  phone.state.classList.add("call-phone__state--ringing");
  phone.state.textContent = t("call.incoming");
  const answer = roundButton(t("call.answer"), ICON.phone, "answer");
  const silence = roundButton(t("call.silence"), ICON.speakerOff, "mute");
  silence.button.addEventListener("click", () => {
    stopRingtone();
    silence.button.disabled = true;
    answer.button.focus();
  }, { once: true });
  phone.controls.append(silence.button, answer.button);

  const side = buildSide(t("call.transcript"));
  side.body.append(
    el("p", { class: "muted" }, t("call.side_waiting")),
    el("p", { class: "muted" }, t("call.id_note")));

  layout(phone, side);
  answer.button.focus();
  announce(t("call.incoming_from", { name: call.caller_id }));
  startRingtone();
  answer.button.addEventListener("click", () => {
    stopRingtone();
    inCall(call);
  }, { once: true });
}

function inCall(call) {
  const base = `/api/calls/${encodeURIComponent(call.attempt_id)}`;
  let ended = Boolean(call.ended);
  let busy = false;
  let muted = !synth;
  let listening = null;

  window.addEventListener("beforeunload", guard);

  // Phone: state, clock and call buttons.
  const phone = buildPhone(call);
  phone.state.textContent = t("call.on_call");
  const clock = startClock(phone.clock);
  const mute = synth ? roundButton(t("call.mute"), ICON.speaker, "mute") : null;
  if (mute) mute.button.setAttribute("aria-pressed", "false");
  const mic = Recognition ? roundButton(t("call.mic"), ICON.mic, "mic") : null;
  if (mic) mic.button.setAttribute("aria-pressed", "false");
  const hangup = roundButton(t("call.hangup"), ICON.phone, "end");
  for (const control of [mute, mic, hangup]) {
    if (control) phone.controls.appendChild(control.button);
  }

  // The scam-or-real choice, shown on the phone when the learner hangs up.
  const scamButton = el("button", { type: "button" }, t("call.hangup_scam"));
  const realButton = el("button", { type: "button", class: "button--secondary" }, t("call.hangup_real"));
  const backButton = el("button", { type: "button", class: "button--link" }, t("call.back_to_call"));
  phone.sheet.append(
    el("p", {}, el("strong", {}, t("call.decide_prompt"))),
    el("div", { class: "actions" }, scamButton, realButton, backButton));

  // Side panel: transcript, reply box and notices.
  const transcript = el("ol", { class: "call-transcript", "aria-live": "polite", "aria-label": t("call.transcript") });
  const input = el("input", { type: "text", id: "call-input", maxlength: "500", autocomplete: "off",
    "aria-label": t("call.reply_aria") });
  const send = el("button", { type: "submit" }, t("call.send"));
  const replyForm = el("form", { class: "call-reply", novalidate: true }, input, send);
  const turnsText = el("p", { class: "muted" });
  const message = el("div", { class: "form-message" });
  const side = buildSide(t("call.transcript"));
  side.body.append(
    transcript,
    el("label", { for: "call-input" }, mic ? t("call.reply_label_speak") : t("call.reply_label_type")),
    replyForm, turnsText, message);

  layout(phone, side);

  // The browser has no voice for this language: say so once, and carry on as text.
  if (synth && lang() !== "en" && synth.getVoices().length > 0 && !pickVoice()) {
    message.appendChild(el("div", { class: "notice", role: "status" }, el("p", {}, t("call.no_voice"))));
  }

  function speak(text) {
    if (muted || !synth) return;
    const voice = pickVoice();
    if (!voice && lang() !== "en") return;
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text);
    if (voice) u.voice = voice;
    u.lang = voice ? voice.lang : speechLang();
    u.rate = 0.95;
    synth.speak(u);
  }

  function addLine(who, text) {
    transcript.appendChild(el("li", { class: ["call-line", who === "caller" ? "call-line--caller" : "call-line--you"] },
      el("span", { class: "call-line__who" }, who === "caller" ? call.caller_id : t("call.you")), text));
    transcript.scrollTop = transcript.scrollHeight;
    if (who === "caller") speak(text);
  }

  function openSheet() {
    phone.sheet.hidden = false;
    backButton.hidden = ended; // once the caller has hung up there is no call to go back to
    scamButton.focus();
  }

  function closeSheet() {
    if (ended || busy) return;
    phone.sheet.hidden = true;
    hangup.button.focus();
  }

  function refresh(turnsLeft) {
    const canTalk = !ended && !busy;
    input.disabled = !canTalk;
    send.disabled = !canTalk;
    if (mic) mic.button.disabled = !canTalk;
    hangup.button.disabled = busy;
    scamButton.disabled = busy;
    realButton.disabled = busy;
    backButton.disabled = busy;
    if (ended) {
      phone.state.textContent = t("call.ended");
      phone.box.classList.add("call-phone--ended");
      clock.stop();
      turnsText.textContent = t("call.hung_up");
    } else if (typeof turnsLeft === "number") {
      turnsText.textContent = plural("call.turns_left", turnsLeft);
    }
  }

  async function reply(text) {
    text = text.trim();
    if (!text || busy || ended) return;
    busy = true;
    refresh();
    clear(message);
    phone.state.textContent = t("call.speaking");
    const { ok, status, data } = await api("POST", `${base}/say`, { text }, { onUnauthorized, timeoutMs: 45000 });
    busy = false;
    phone.state.textContent = t("call.on_call");
    if (ok && data) {
      input.value = "";
      addLine("you", data.heard);
      if (data.numbers_hidden) {
        message.appendChild(el("div", { class: "notice", role: "status" },
          el("p", {}, t("call.numbers_hidden"))));
      }
      addLine("caller", data.line);
      ended = Boolean(data.ended);
      refresh(data.turns_left);
      if (ended) openSheet();
      else input.focus();
      return;
    }
    if (status === 401) return;
    if (status === 409) {
      ended = true;
      refresh();
      openSheet();
      return;
    }
    const failText = status === 410 ? t("call.lost") : errorText(status, data);
    showError(message, failText, status === 410 ? null : () => reply(text));
    refresh();
  }

  replyForm.addEventListener("submit", (event) => {
    event.preventDefault();
    reply(input.value);
  });

  if (mic) {
    const micOff = () => {
      listening = null;
      mic.label.textContent = t("call.mic");
      mic.button.classList.remove("call-btn--listening");
      mic.button.setAttribute("aria-pressed", "false");
    };
    mic.button.addEventListener("click", () => {
      if (listening) {
        listening.stop();
        return;
      }
      if (synth) synth.cancel(); // don't let the microphone hear the caller's voice
      const rec = new Recognition();
      rec.lang = speechLang();
      rec.interimResults = true;
      rec.maxAlternatives = 1;
      let finalText = "";
      rec.onresult = (event) => {
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const r = event.results[i];
          if (r.isFinal) finalText += r[0].transcript;
          else interim += r[0].transcript;
        }
        input.value = (finalText + interim).trim();
      };
      rec.onerror = (event) => {
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
          message.appendChild(el("div", { class: "notice", role: "status" },
            el("p", {}, t("call.mic_blocked"))));
        } else if (event.error === "language-not-supported") {
          message.appendChild(el("div", { class: "notice", role: "status" },
            el("p", {}, t("call.mic_language"))));
        }
      };
      rec.onend = () => {
        micOff();
        if (finalText.trim()) reply(finalText);
      };
      listening = rec;
      mic.label.textContent = t("call.listening");
      mic.button.classList.add("call-btn--listening");
      mic.button.setAttribute("aria-pressed", "true");
      try {
        rec.start();
      } catch {
        micOff();
      }
    });
  }

  if (mute) {
    mute.button.addEventListener("click", () => {
      muted = !muted;
      if (muted && synth) synth.cancel();
      mute.label.textContent = muted ? t("call.unmute") : t("call.mute");
      setIcon(mute, muted ? ICON.speakerOff : ICON.speaker);
      mute.button.setAttribute("aria-pressed", String(muted));
    });
  }

  hangup.button.addEventListener("click", openSheet);
  backButton.addEventListener("click", closeSheet);
  phone.sheet.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeSheet();
  });

  async function decideCall(verdict) {
    if (busy) return;
    busy = true;
    refresh();
    if (listening) listening.stop();
    if (synth) synth.cancel();
    phone.state.textContent = t("call.hanging_up");
    const { ok, status, data } = await api("POST", `${base}/verdict`, { verdict }, { onUnauthorized, timeoutMs: 45000 });
    if (ok && data) {
      window.removeEventListener("beforeunload", guard);
      clock.stop();
      debrief(data, call, phone.clock.textContent);
      return;
    }
    if (status === 401) return;
    busy = false;
    phone.state.textContent = ended ? t("call.ended") : t("call.on_call");
    refresh();
    showError(message, status === 410 ? t("call.lost") : errorText(status, data),
      status === 410 ? null : () => decideCall(verdict));
  }
  scamButton.addEventListener("click", () => decideCall("scam"));
  realButton.addEventListener("click", () => decideCall("real"));

  addLine("caller", call.line);
  refresh(call.turns_left);
  if (ended) openSheet();
  else input.focus();
  announce(t("call.answered", { name: call.caller_id, line: call.line }));
}

// After the verdict: the phone shows the ended call, the panel shows the result.
async function debrief(r, call, duration) {
  const passed = Boolean(r.passed);
  const wasScam = r.caller_was === "scam";
  const flags = Array.isArray(r.red_flags) ? r.red_flags : [];
  const good = Array.isArray(r.good_moves) ? r.good_moves : [];
  const gave = Array.isArray(r.what_they_gave) ? r.what_they_gave : [];

  let everyPassed = false;
  if (passed) {
    const progress = await api("GET", "/api/progress", undefined, { onUnauthorized });
    everyPassed = progress.ok && allPassed(progress.data);
  }
  const links = [];
  if (!passed) links.push(el("a", { class: "button", href: location.pathname }, t("call.try_another")));
  links.push(el("a", { class: ["button", passed ? "" : "button--secondary"], href: "/dashboard#testing" }, t("call.dashboard")));
  if (everyPassed) links.push(el("a", { class: "button", href: "/certificate" }, t("call.certificate")));

  const resultText = passed ? t("call.passed") : t("call.not_passed");
  const callerWas = wasScam
    ? t("call.caller_was_scam", { name: r.caller_id })
    : t("call.caller_was_real", { name: r.caller_id });

  const phone = buildPhone({ caller_id: r.caller_id || call.caller_id });
  phone.box.classList.add("call-phone--ended");
  phone.state.textContent = t("call.ended");
  phone.clock.textContent = duration || "";

  const side = buildSide(null);
  side.body.appendChild(
    el("section", { class: ["qreview", "stack", passed ? "qcard--correct" : "qcard--incorrect"] },
      el("h2", { tabindex: "-1" }, t("call.result"), " ",
        el("span", { class: ["status", passed ? "status--ok" : "status--bad"] }, resultText)),
      el("p", {}, el("strong", {}, callerWas), " ",
        r.your_verdict === "scam" ? t("call.you_said_scam") : t("call.you_said_real")),
      el("p", {}, r.summary),
      r.gave_details && gave.length > 0
        ? el("div", { class: "error-box" }, el("p", {}, el("strong", {}, t("call.gave_away")), " ", gave.join(", ")))
        : null,
      flags.length > 0
        ? [el("h3", {}, wasScam ? t("call.flags_scam") : t("call.flags_real")),
            el("ul", {}, flags.map((f) => el("li", {}, f)))]
        : null,
      good.length > 0 ? [el("h3", {}, t("call.good_moves")), el("ul", {}, good.map((g) => el("li", {}, g)))] : null,
      r.tip ? el("p", {}, el("strong", {}, t("call.tip")), " ", r.tip) : null,
      el("p", { class: "muted" }, t("call.unsure")),
      el("div", { class: "actions" }, links)));

  layout(phone, side);
  const heading = root.querySelector(".call-side h2");
  if (heading) heading.focus();
  announce(t("call.result_announce", { result: resultText, summary: r.summary }));
}

if (startButton && startMessage && root) {
  startButton.addEventListener("click", start);
  window.addEventListener("pagehide", stopRingtone);
  if (synth) synth.getVoices(); // some browsers load voices lazily
}
