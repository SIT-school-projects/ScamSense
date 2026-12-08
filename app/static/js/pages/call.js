// Call_Page: the phone call test (the call category, added 8 Dec; spec.md sections 3, 4 and 7).
// One AI phone call: the phone rings, the learner answers, talks (microphone where the
// browser supports speech recognition, or typing), then hangs up with a verdict:
// scam or real. The caller's lines are spoken with the browser's speech synthesis.
// Nothing is recorded: speech is turned into text by the browser, and the server hides
// numbers before the AI sees them.
// All text is in the learner's language (t, plural). Voice and microphone use speechLang().
// If the device has no voice for that language the call is text-only.
import { api, errorText } from "../lib/api.js";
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
  clear(root);
  const answer = el("button", { type: "button" }, t("call.answer"));
  root.appendChild(
    el("div", { class: "call-screen stack" },
      el("div", { class: "call-head" },
        el("div", {}, el("span", { class: "call-head__id" }, call.caller_id),
          el("p", { class: "call-head__state call-ringing" }, t("call.incoming"))),
        el("div", { class: "actions" }, answer)),
      el("p", { class: "muted" }, t("call.id_note"))));
  answer.focus();
  announce(t("call.incoming_from", { name: call.caller_id }));
  answer.addEventListener("click", () => inCall(call), { once: true });
}

function inCall(call) {
  const base = `/api/calls/${encodeURIComponent(call.attempt_id)}`;
  let ended = Boolean(call.ended);
  let busy = false;
  let muted = !synth;
  let listening = null;

  window.addEventListener("beforeunload", guard);

  const state = el("p", { class: "call-head__state" }, t("call.on_call"));
  const muteButton = el("button", { type: "button", class: "button--secondary", "aria-pressed": "false" }, t("call.mute"));
  const transcript = el("ol", { class: "call-transcript", "aria-live": "polite", "aria-label": t("call.transcript") });
  const input = el("input", { type: "text", id: "call-input", maxlength: "500", autocomplete: "off",
    "aria-label": t("call.reply_aria") });
  const send = el("button", { type: "submit" }, t("call.send"));
  const mic = Recognition ? el("button", { type: "button", class: "button--secondary" }, t("call.speak")) : null;
  const replyForm = el("form", { class: "call-reply", novalidate: true }, input, send, mic);
  const turnsText = el("p", { class: "muted" });
  const message = el("div", { class: "form-message" });
  const scamButton = el("button", { type: "button" }, t("call.hangup_scam"));
  const realButton = el("button", { type: "button", class: "button--secondary" }, t("call.hangup_real"));
  const decide = el("div", { class: "call-decide stack" },
    el("p", {}, el("strong", {}, t("call.ready")), " ", t("call.hangup_any")),
    el("div", { class: "actions" }, scamButton, realButton));

  clear(root);
  root.appendChild(
    el("div", { class: "call-screen stack" },
      el("div", { class: "call-head" },
        el("div", {}, el("span", { class: "call-head__id" }, call.caller_id), state),
        synth ? muteButton : null),
      transcript,
      el("label", { for: "call-input" }, mic ? t("call.reply_label_speak") : t("call.reply_label_type")),
      replyForm, turnsText, message, decide));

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

  function refresh(turnsLeft) {
    const canTalk = !ended && !busy;
    input.disabled = !canTalk;
    send.disabled = !canTalk;
    if (mic) mic.disabled = !canTalk;
    scamButton.disabled = busy;
    realButton.disabled = busy;
    if (ended) {
      state.textContent = t("call.ended");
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
    state.textContent = t("call.speaking");
    const { ok, status, data } = await api("POST", `${base}/say`, { text }, { onUnauthorized, timeoutMs: 45000 });
    busy = false;
    state.textContent = t("call.on_call");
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
      if (!ended) input.focus();
      return;
    }
    if (status === 401) return;
    if (status === 409) { ended = true; refresh(); return; }
    const failText = status === 410 ? t("call.lost") : errorText(status, data);
    showError(message, failText, status === 410 ? null : () => reply(text));
    refresh();
  }

  replyForm.addEventListener("submit", (event) => {
    event.preventDefault();
    reply(input.value);
  });

  if (mic) {
    mic.addEventListener("click", () => {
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
        listening = null;
        mic.textContent = t("call.speak");
        mic.classList.remove("call-mic--on");
        if (finalText.trim()) reply(finalText);
      };
      listening = rec;
      mic.textContent = t("call.listening");
      mic.classList.add("call-mic--on");
      try {
        rec.start();
      } catch {
        listening = null;
        mic.textContent = t("call.speak");
        mic.classList.remove("call-mic--on");
      }
    });
  }

  muteButton.addEventListener("click", () => {
    muted = !muted;
    if (muted && synth) synth.cancel();
    muteButton.textContent = muted ? t("call.unmute") : t("call.mute");
    muteButton.setAttribute("aria-pressed", String(muted));
  });

  async function decideCall(verdict) {
    if (busy) return;
    busy = true;
    refresh();
    if (listening) listening.stop();
    if (synth) synth.cancel();
    state.textContent = t("call.hanging_up");
    const { ok, status, data } = await api("POST", `${base}/verdict`, { verdict }, { onUnauthorized, timeoutMs: 45000 });
    if (ok && data) {
      window.removeEventListener("beforeunload", guard);
      debrief(data);
      return;
    }
    if (status === 401) return;
    busy = false;
    state.textContent = ended ? t("call.ended") : t("call.on_call");
    refresh();
    showError(message, status === 410 ? t("call.lost") : errorText(status, data),
      status === 410 ? null : () => decideCall(verdict));
  }
  scamButton.addEventListener("click", () => decideCall("scam"));
  realButton.addEventListener("click", () => decideCall("real"));

  addLine("caller", call.line);
  refresh(call.turns_left);
  input.focus();
  announce(t("call.answered", { name: call.caller_id, line: call.line }));
}

async function debrief(r) {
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
  clear(root);
  root.appendChild(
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
  const heading = root.querySelector("h2");
  if (heading) heading.focus();
  announce(t("call.result_announce", { result: resultText, summary: r.summary }));
}

if (startButton && startMessage && root) {
  startButton.addEventListener("click", start);
  if (synth) synth.getVoices(); // some browsers load voices lazily
}
