// Training_Page: lesson, examples and the mini-question drawn as conversations
// in the App_Shell for the category's app (Requirements 4.1â€“4.11).
import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { appKind, optionText, paragraphsOf } from "../lib/apps.js";
import { subjectOf } from "../lib/message.js";
import { displayName } from "../main.js";
import { el, clear, announce, showError } from "../ui/dom.js";
import { createShell, replyCards } from "../ui/apps.js";
import { t } from "../lib/i18n.js";

const main = document.getElementById("main");
const root = document.getElementById("training-root");
const category = (main && main.dataset.category) || "";
const name = displayName(category);
const COACH = t("trainingpage.coach", { brand: t("brand.name") });
const PROMPT = t("trainingpage.prompt");
const opts = { onUnauthorized: () => location.assign(loginUrl(location.pathname)) };


function isRetryable(status) {
  return status === 0 || status >= 500;
}

// "Training completed" status plus the link to this category's test.
function completedBlock() {
  return el(
    "div",
    { class: "actions" },
    el("span", { class: "status status--ok" }, t("trainingpage.completed")),
    el("a", { href: `/test/${encodeURIComponent(category)}` }, t("trainingpage.take_test", { name })),
  );
}

function exampleSender(example) {
  const s = String((example && example.brand_name) ?? "").trim();
  return s || t("trainingpage.example_sender");
}

// Scam/Legitimate text badge followed by the `why` text.
function verdictNote(example) {
  const verdict = example.verdict === "legit" ? t("option.legit") : example.verdict === "scam" ? t("option.scam") : "";
  const kind = example.verdict === "legit" ? "status--ok" : "status--bad";
  return el(
    "p",
    {},
    verdict ? el("span", { class: `status ${kind}` }, verdict) : null,
    verdict && example.why ? " " : null,
    example.why ?? "",
  );
}

// The example arrives as an incoming message. In the chat-style lessons (SMS, social
// media, phone) the Scam/Legitimate verdict is the learner's reply on the right;
// in mail (and the plain fallback) it stays a reply block from the sender.
function addExample(thread, example, asReply = false) {
  thread.incoming(example, { from: exampleSender(example) });
  if (asReply) thread.outgoing(verdictNote(example));
  else thread.note(verdictNote(example));
}

// Quiz thread: the mini-question, the prompt and the Reply_Cards form.
function fillQuiz(thread, mini, completed) {
  if (completed) thread.note(completedBlock());
  if (!mini) return;
  thread.incoming(mini, { from: exampleSender(mini) });
  thread.note(PROMPT);
  const options = Array.isArray(mini.options) ? mini.options : [];

  function buildForm() {
    const submit = el("button", { type: "submit", disabled: true }, t("trainingpage.send_answer"));
    const form = el(
      "form",
      { class: "stack", novalidate: true },
      replyCards({ name: "mini", legend: t("option.choose_reply"), options }),
      el("div", { class: "actions" }, submit),
    );
    const radios = () => Array.from(form.querySelectorAll('input[name="mini"]'));
    const selected = () => radios().find((r) => r.checked);

    form.addEventListener("change", () => {
      submit.disabled = !selected();
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const choice = selected();
      if (!choice || submit.disabled) return;
      submit.disabled = true;
      clear(thread.status);
      const index = Number(choice.value);

      const { ok, status, data } = await api(
        "POST",
        `/api/training/${encodeURIComponent(category)}/answer`,
        { choice: index },
        opts,
      );

      if (!ok) {
        if (status === 401) return;
        const text = errorText(status, data);
        if (isRetryable(status)) {
          showError(thread.status, text, () => form.requestSubmit());
        } else {
          thread.status.appendChild(el("p", { class: "error-box", role: "alert" }, text));
          announce(text);
        }
        submit.disabled = !selected();
        return;
      }

      thread.outgoing(optionText(options[index] ?? ""));
      const explanation = data && data.explanation ? data.explanation : "";
      if (data && data.correct === true) {
        thread.note([el("p", {}, el("strong", {}, t("trainingpage.correct"))), el("p", {}, explanation), completedBlock()]);
        announce(t("trainingpage.announce_correct", { explanation }));
        thread.compose(null);
      } else {
        thread.note([el("p", {}, el("strong", {}, t("trainingpage.not_quite"))), el("p", {}, explanation)]);
        announce(t("trainingpage.announce_not_quite", { explanation }));
        const next = buildForm();
        thread.compose(next);
        const first = next.querySelector('input[name="mini"]');
        if (first) first.focus();
      }
    });
    return form;
  }

  thread.compose(buildForm());
}

function quizUnread(data) {
  return (data.mini_question ? 2 : 0) + (data.completed === true ? 1 : 0);
}

// Messages / Social: Coach, Examples and Quiz conversations; Coach open.
function renderChat(shell, data) {
  const lesson = Array.isArray(data.lesson) ? data.lesson : [];
  const examples = Array.isArray(data.examples) ? data.examples : [];

  const coach = shell.addConversation({
    id: "coach",
    name: t("trainingpage.coach_name"),
    description: t("trainingpage.desc_coach"),
    preview: lesson.length ? String(lesson[0].heading ?? "") : "",
  });
  // SMS and social media: each heading is the learner's question (right bubble)
  // and the coach answers it. The phone lesson (plain cards) keeps headings as cards.
  const askAsLearner = shell.kind !== "plain";
  for (const section of lesson) {
    const heading = String(section.heading ?? "");
    if (askAsLearner) coach.outgoing(el("strong", {}, heading));
    else coach.incoming(heading, { strong: true });
    for (const para of paragraphsOf(section.body)) coach.incoming(para);
  }

  const exampleThread = shell.addConversation({
    id: "examples",
    name: t("trainingpage.examples_name"),
    description: t("trainingpage.desc_examples"),
    preview: examples.length ? exampleSender(examples[0]) : "",
    unread: examples.length,
  });
  const asReply = shell.kind !== "plain";
  for (const example of examples) addExample(exampleThread, example, asReply);

  const quiz = shell.addConversation({
    id: "quiz",
    name: t("trainingpage.quiz_name"),
    description: t("trainingpage.desc_quiz"),
    preview: data.completed === true ? t("trainingpage.completed") : PROMPT,
    unread: quizUnread(data),
  });
  fillQuiz(quiz, data.mini_question, data.completed === true);

  shell.open("coach");
}

// Mail: one email per lesson section, one per example, then the Quiz email.
function renderMail(shell, data) {
  const lesson = Array.isArray(data.lesson) ? data.lesson : [];
  const examples = Array.isArray(data.examples) ? data.examples : [];
  let firstId = null;

  lesson.forEach((section, i) => {
    const id = `lesson-${i}`;
    const heading = String(section.heading ?? "");
    const paras = paragraphsOf(section.body);
    const thread = shell.addConversation({
      id,
      name: COACH,
      subject: heading,
      preview: paras[0] || "",
      unread: 1,
    });
    thread.incoming(
      paras.map((p) => el("p", {}, p)),
      { from: COACH, subject: heading },
    );
    if (firstId === null) firstId = id;
  });

  examples.forEach((example, i) => {
    const id = `example-${i}`;
    const { subject, body } = subjectOf(example.message_text);
    const thread = shell.addConversation({
      id,
      name: exampleSender(example),
      subject: subject || t("trainingpage.example_message"),
      preview: String(body ?? "").trim().split("\n")[0] || "",
      unread: 1,
    });
    addExample(thread, example);
    if (firstId === null) firstId = id;
  });

  const quiz = shell.addConversation({
    id: "quiz",
    name: t("trainingpage.quiz_name"),
    subject: t("trainingpage.check_understanding"),
    preview: data.completed === true ? t("trainingpage.completed") : PROMPT,
    unread: 1,
  });
  fillQuiz(quiz, data.mini_question, data.completed === true);

  shell.open(firstId ?? "quiz");
}

function render(data) {
  clear(root);
  const title = data.title || name;
  root.appendChild(el("h1", {}, title));
  const shell = createShell({ kind: appKind(category), title });
  if (shell.kind === "mail") renderMail(shell, data);
  else renderChat(shell, data);
  root.appendChild(shell.root);
}

async function load() {
  const { ok, status, data } = await api("GET", `/api/training/${encodeURIComponent(category)}`, undefined, opts);
  if (ok && data) {
    render(data);
    return;
  }
  if (status === 401) return;
  if (isRetryable(status)) {
    showError(root, errorText(status, data), load);
  } else {
    showError(root, errorText(status, data));
  }
}

if (root) load();
