// "Is this a scam?" page: sends a pasted message and/or a screenshot to /api/check and shows
// the answer. Nothing is stored in the browser. All text is added with textContent (via el()).

import { errorText } from "../lib/api.js";
import { t } from "../lib/i18n.js";
import { el, clear, announce } from "../ui/dom.js";
import { displayName } from "../main.js";

const TYPES = ["image/png", "image/jpeg", "image/webp"];
const TIMEOUT_MS = 90000;

const form = document.getElementById("check-form");
const textBox = document.getElementById("check-text");
const fileInput = document.getElementById("check-image");
const uploadLabel = document.getElementById("check-image-label");
const preview = document.getElementById("check-preview");
const previewImg = document.getElementById("check-preview-img");
const removeButton = document.getElementById("check-remove");
const errorBox = document.getElementById("check-error");
const submit = document.getElementById("check-submit");
const loading = document.getElementById("check-loading");
const resultBox = document.getElementById("check-result");

let previewUrl = null;

function maxMb() {
  return Number(form.dataset.maxMb) || 4;
}

function showMessage(text) {
  errorBox.textContent = text || "";
  errorBox.hidden = !text;
  if (text) announce(text);
}

function clearPreview() {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = null;
  fileInput.value = "";
  previewImg.removeAttribute("src");
  preview.hidden = true;
  uploadLabel.textContent = t("check.upload");
}

function onFileChosen() {
  showMessage("");
  const file = fileInput.files && fileInput.files[0];
  if (!file) {
    clearPreview();
    return;
  }
  if (!TYPES.includes(file.type)) {
    clearPreview();
    showMessage(t("check.err_type"));
    return;
  }
  if (file.size > maxMb() * 1024 * 1024) {
    clearPreview();
    showMessage(t("check.err_size", { mb: maxMb() }));
    return;
  }
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = URL.createObjectURL(file);
  previewImg.src = previewUrl;
  preview.hidden = false;
  uploadLabel.textContent = t("check.upload_change");
}

function verdictInfo(verdict) {
  if (verdict === "scam") {
    return { text: t("check.verdict_scam"), icon: t("check.icon_scam"), signs: t("check.signs_scam"), mark: "!" };
  }
  if (verdict === "legit") {
    return { text: t("check.verdict_legit"), icon: t("check.icon_legit"), signs: t("check.signs_legit"), mark: "✓" };
  }
  return { text: t("check.verdict_unsure"), icon: t("check.icon_unsure"), signs: t("check.signs_unsure"), mark: "?" };
}

function list(items) {
  return el("ul", { class: "check-list" }, items.map((item) => el("li", {}, item)));
}

function renderResult(data) {
  const info = verdictInfo(data.verdict);
  const kind = ["scam", "legit"].includes(data.verdict) ? data.verdict : "unsure";
  const parts = [
    el("h2", { class: "check-verdict" },
      el("span", { class: "check-verdict__icon", "aria-hidden": "true" }, info.mark),
      el("span", { class: "visually-hidden" }, info.icon + ": "),
      el("span", {}, info.text)),
  ];
  if (data.signs && data.signs.length) {
    parts.push(el("h3", {}, info.signs), list(data.signs));
  }
  if (data.what_to_do && data.what_to_do.length) {
    parts.push(el("h3", {}, t("check.next")), list(data.what_to_do));
  }
  if (data.advisory) {
    parts.push(el("div", { class: "check-advisory" },
      el("h3", {}, t("check.advisory_h")),
      el("p", { lang: data.advisory.lang }, el("strong", {}, data.advisory.title)),
      data.advisory.summary ? el("p", { lang: data.advisory.lang }, data.advisory.summary) : null,
      el("a", { href: data.advisory.source_url, target: "_blank", rel: "noopener noreferrer" },
        t("check.advisory_read"))));
  }
  if (data.lesson) {
    parts.push(el("p", { class: "check-lesson" },
      el("a", { href: "/training/" + encodeURIComponent(data.lesson) },
        t("check.lesson", { name: displayName(data.lesson) }))));
  }
  if (data.read_text) {
    parts.push(el("details", { class: "check-read" },
      el("summary", {}, t("check.read_text")),
      el("p", {}, data.read_text)));
  }
  parts.push(el("button", { type: "button", class: "button button--secondary", on: { click: reset } },
    t("check.again")));
  clear(resultBox);
  resultBox.className = "check-result check-result--" + kind;
  for (const part of parts) resultBox.appendChild(part);
  resultBox.hidden = false;
  resultBox.focus();
  announce(info.text);
}

function reset() {
  textBox.value = "";
  clearPreview();
  showMessage("");
  clear(resultBox);
  resultBox.hidden = true;
  textBox.focus();
}

function setBusy(busy) {
  submit.disabled = busy;
  loading.hidden = !busy;
  form.setAttribute("aria-busy", busy ? "true" : "false");
  if (busy) announce(t("check.checking"));
}

async function send(body) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch("/api/check", {
      method: "POST", body, credentials: "same-origin", signal: controller.signal,
    });
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    return { ok: response.ok, status: response.status, data };
  } catch {
    return { ok: false, status: 0, data: null };
  } finally {
    clearTimeout(timer);
  }
}

async function onSubmit(event) {
  event.preventDefault();
  const text = textBox.value.trim();
  const file = fileInput.files && fileInput.files[0];
  if (!text && !file) {
    showMessage(t("check.err_empty"));
    textBox.focus();
    return;
  }
  showMessage("");
  clear(resultBox);
  resultBox.hidden = true;
  setBusy(true);
  const body = new FormData();
  body.append("text", text);
  if (file) body.append("image", file);
  const reply = await send(body);
  setBusy(false);
  if (reply.ok && reply.data) {
    renderResult(reply.data);
  } else {
    showMessage(errorText(reply.status, reply.data));
  }
}

if (form) {
  fileInput.addEventListener("change", onFileChosen);
  removeButton.addEventListener("click", () => { clearPreview(); showMessage(""); });
  form.addEventListener("submit", onSubmit);
}
