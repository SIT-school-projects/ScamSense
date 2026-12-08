// Call_Page: the phone call test (the call category, added 8 Dec; spec.md sections 3, 4 and 7).
// One AI phone call: the phone rings, the learner answers, talks (microphone where the
// browser supports speech recognition, or typing), then hangs up with a verdict:
// scam or real. The caller's lines are spoken with the browser's speech synthesis.
// Nothing is recorded: speech is turned into text by the browser, and the server hides
// numbers before the AI sees them.
import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { allPassed } from "../lib/views.js";
import { announce, clear, el, showError } from "../ui/dom.js";

const LOCKED_TEXT = "Complete training to unlock this test";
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

function pickVoice() {
  if (!synth) return null;
  const voices = synth.getVoices();
  return voices.find((v) => /en[-_]SG/i.test(v.lang)) || voices.find((v) => /en[-_]GB/i.test(v.lang))
    || voices.find((v) => /^en/i.test(v.lang)) || null;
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
    box = el("div", { class: "notice", role: "alert" }, el("p", {}, LOCKED_TEXT),
      el("p", {}, el("a", { href: `/training/${encodeURIComponent(category)}` }, "Go to training")));
    announce(LOCKED_TEXT);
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
  const answer = el("button", { type: "button" }, "Answer");
  root.appendChild(
    el("div", { class: "call-screen stack" },
      el("div", { class: "call-head" },
        el("div", {}, el("span", { class: "call-head__id" }, call.caller_id),
          el("p", { class: "call-head__state call-ringing" }, "Incoming call…")),
        el("div", { class: "actions" }, answer)),
      el("p", { class: "muted" }, "The name on the screen is what the caller ID shows. Scammers can fake it.")));
  answer.focus();
  announce(`Incoming call from ${call.caller_id}`);
  answer.addEventListener("click", () => inCall(call), { once: true });
}

function inCall(call) {
  const base = `/api/calls/${encodeURIComponent(call.attempt_id)}`;
  let ended = Boolean(call.ended);
  let busy = false;
  let muted = !synth;
  let listening = null;

  window.addEventListener("beforeunload", guard);

  const state = el("p", { class: "call-head__state" }, "On call");
  const muteButton = el("button", { type: "button", class: "button--secondary", "aria-pressed": "false" }, "Mute caller");
  const transcript = el("ol", { class: "call-transcript", "aria-live": "polite", "aria-label": "Call transcript" });
  const input = el("input", { type: "text", id: "call-input", maxlength: "500", autocomplete: "off",
    "aria-label": "Your reply" });
  const send = el("button", { type: "submit" }, "Send");
  const mic = Recognition ? el("button", { type: "button", class: "button--secondary" }, "🎤 Speak") : null;
  const replyForm = el("form", { class: "call-reply", novalidate: true }, input, send, mic);
  const turnsText = el("p", { class: "muted" });
  const message = el("div", { class: "form-message" });
  const scamButton = el("button", { type: "button" }, "Hang up: it's a scam");
  const realButton = el("button", { type: "button", class: "button--secondary" }, "It's a real call");
  const decide = el("div", { class: "call-decide stack" },
    el("p", {}, el("strong", {}, "Ready to decide? "), "You can hang up at any time."),
    el("div", { class: "actions" }, scamButton, realButton));

  clear(root);
  root.appendChild(
    el("div", { class: "call-screen stack" },
      el("div", { class: "call-head" },
        el("div", {}, el("span", { class: "call-head__id" }, call.caller_id), state),
        synth ? muteButton : null),
      transcript,
      el("label", { for: "call-input" }, mic ? "Say or type your reply" : "Type your reply"),
      replyForm, turnsText, message, decide));

  function speak(text) {
    if (muted || !synth) return;
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const voice = pickVoice();
    if (voice) u.voice = voice;
    u.rate = 0.95;
    synth.speak(u);
  }

  function addLine(who, text) {
    transcript.appendChild(el("li", { class: ["call-line", who === "caller" ? "call-line--caller" : "call-line--you"] },
      el("span", { class: "call-line__who" }, who === "caller" ? call.caller_id : "You"), text));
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
      state.textContent = "Call ended";
      turnsText.textContent = "The caller has hung up. Decide: scam or real?";
    } else if (typeof turnsLeft === "number") {
      turnsText.textContent = `You can reply ${turnsLeft} more time${turnsLeft === 1 ? "" : "s"}.`;
    }
  }

  async function reply(text) {
    text = text.trim();
    if (!text || busy || ended) return;
    busy = true;
    refresh();
    clear(message);
    state.textContent = "Caller is speaking…";
    const { ok, status, data } = await api("POST", `${base}/say`, { text }, { onUnauthorized, timeoutMs: 45000 });
    busy = false;
    state.textContent = "On call";
    if (ok && data) {
      input.value = "";
      addLine("you", data.heard);
      if (data.numbers_hidden) {
        message.appendChild(el("div", { class: "notice", role: "status" },
          el("p", {}, "We hid the numbers you gave. Remember: never share codes or numbers with a caller.")));
      }
      addLine("caller", data.line);
      ended = Boolean(data.ended);
      refresh(data.turns_left);
      if (!ended) input.focus();
      return;
    }
    if (status === 401) return;
    if (status === 409) { ended = true; refresh(); return; }
    const text410 = status === 410 ? "This call was lost. Please start a new call." : errorText(status, data);
    showError(message, text410, status === 410 ? null : () => reply(text));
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
      rec.lang = "en-SG";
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
            el("p", {}, "The microphone is blocked. You can type your reply instead.")));
        }
      };
      rec.onend = () => {
        listening = null;
        mic.textContent = "🎤 Speak";
        mic.classList.remove("call-mic--on");
        if (finalText.trim()) reply(finalText);
      };
      listening = rec;
      mic.textContent = "Listening… tap to stop";
      mic.classList.add("call-mic--on");
      rec.start();
    });
  }

  muteButton.addEventListener("click", () => {
    muted = !muted;
    if (muted && synth) synth.cancel();
    muteButton.textContent = muted ? "Unmute caller" : "Mute caller";
    muteButton.setAttribute("aria-pressed", String(muted));
  });

  async function decideCall(verdict) {
    if (busy) return;
    busy = true;
    refresh();
    if (listening) listening.stop();
    if (synth) synth.cancel();
    state.textContent = "Hanging up…";
    const { ok, status, data } = await api("POST", `${base}/verdict`, { verdict }, { onUnauthorized, timeoutMs: 45000 });
    if (ok && data) {
      window.removeEventListener("beforeunload", guard);
      debrief(data);
      return;
    }
    if (status === 401) return;
    busy = false;
    state.textContent = ended ? "Call ended" : "On call";
    refresh();
    showError(message, status === 410 ? "This call was lost. Please start a new call." : errorText(status, data),
      status === 410 ? null : () => decideCall(verdict));
  }
  scamButton.addEventListener("click", () => decideCall("scam"));
  realButton.addEventListener("click", () => decideCall("real"));

  addLine("caller", call.line);
  refresh(call.turns_left);
  input.focus();
  announce(`Call answered. ${call.caller_id}: ${call.line}`);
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
  if (!passed) links.push(el("a", { class: "button", href: location.pathname }, "Try another call"));
  links.push(el("a", { class: ["button", passed ? "" : "button--secondary"], href: "/dashboard#testing" }, "Back to dashboard"));
  if (everyPassed) links.push(el("a", { class: "button", href: "/certificate" }, "Get your certificate"));

  clear(root);
  root.appendChild(
    el("section", { class: ["qreview", "stack", passed ? "qcard--correct" : "qcard--incorrect"] },
      el("h2", { tabindex: "-1" }, "Result: ",
        el("span", { class: ["status", passed ? "status--ok" : "status--bad"] }, passed ? "PASSED" : "NOT PASSED")),
      el("p", {}, el("strong", {}, `The caller "${r.caller_id}" was ${wasScam ? "a scammer" : "real"}. `),
        `You said: ${r.your_verdict === "scam" ? "scam" : "real call"}.`),
      el("p", {}, r.summary),
      r.gave_details && gave.length > 0
        ? el("div", { class: "error-box" }, el("p", {}, el("strong", {}, "You gave away: "), gave.join(", ")))
        : null,
      flags.length > 0
        ? [el("h3", {}, wasScam ? "Warning signs the caller used" : "Signs it was a real call"),
            el("ul", {}, flags.map((f) => el("li", {}, f)))]
        : null,
      good.length > 0 ? [el("h3", {}, "What you did well"), el("ul", {}, good.map((g) => el("li", {}, g)))] : null,
      r.tip ? el("p", {}, el("strong", {}, "Tip: "), r.tip) : null,
      el("p", { class: "muted" }, "If you are ever unsure, hang up and call the organisation yourself on its official number."),
      el("div", { class: "actions" }, links)));
  const heading = root.querySelector("h2");
  if (heading) heading.focus();
  announce(`${passed ? "Passed" : "Not passed"}. ${r.summary}`);
}

if (startButton && startMessage && root) {
  startButton.addEventListener("click", start);
  if (synth) synth.getVoices(); // some browsers load voices lazily
}
