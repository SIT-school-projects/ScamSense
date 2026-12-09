// "Is this a scam?" page: sends a pasted message and/or a screenshot to /api/check and shows
// the answer. Nothing is stored in the browser. All text is added with textContent (via el()).

import { errorText } from "../lib/api.js";
import { t, plural } from "../lib/i18n.js";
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
const pasteButton = document.getElementById("check-paste");
const counter = document.getElementById("check-count");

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


function updateCount() {
  if (!counter) return;
  const max = Number(form.dataset.maxText) || 2000;
  counter.textContent = t("check.counter", { n: textBox.value.length, max });
}

async function pasteFromClipboard() {
  try {
    const text = await navigator.clipboard.readText();
    if (text) {
      textBox.value = text.slice(0, Number(form.dataset.maxText) || 2000);
      updateCount();
    }
  } catch {
    // Permission refused or no clipboard access: the person can still paste by hand.
  }
  textBox.focus();
}

// Official pages only: https and a Singapore government host or ScamAlert.
function officialUrl(value) {
  try {
    const url = new URL(String(value));
    const host = url.hostname.toLowerCase();
    const ok = host.endsWith(".gov.sg") || host === "scamalert.sg" || host.endsWith(".scamalert.sg");
    return url.protocol === "https:" && ok ? url.href : null;
  } catch {
    return null;
  }
}

// One plain sentence per finding code. Literal keys so the translation tests can find them.
function linkFinding(finding) {
  const param = finding.param === null || finding.param === undefined ? "" : String(finding.param);
  switch (finding.code) {
    case "ip_address": return t("check.link_f_ip_address");
    case "punycode": return t("check.link_f_punycode");
    case "lookalike": return t("check.link_f_lookalike", { domain: param });
    case "brand_elsewhere": return t("check.link_f_brand_elsewhere", { brand: param });
    case "at_sign": return t("check.link_f_at_sign");
    case "reported_official": return t("check.link_f_reported_official");
    case "shortener": return t("check.link_f_shortener");
    case "suspicious_tld": return t("check.link_f_suspicious_tld");
    case "no_https": return t("check.link_f_no_https");
    case "many_subdomains": return t("check.link_f_many_subdomains");
    case "long_random": return t("check.link_f_long_random");
    case "message_brand_mismatch": return t("check.link_f_message_brand_mismatch", { brand: param });
    case "gov_sg": return t("check.link_f_gov_sg");
    case "known_brand": return t("check.link_f_known_brand", { brand: param });
    default: return t("check.finding_unknown");
  }
}

function phoneFinding(finding) {
  const param = finding.param === null || finding.param === undefined ? "" : String(finding.param);
  switch (finding.code) {
    case "sg_mobile": return t("check.phone_f_sg_mobile");
    case "sg_landline": return t("check.phone_f_sg_landline");
    case "sg_toll_free": return t("check.phone_f_sg_toll_free");
    case "overseas": return t("check.phone_f_overseas", { code: param });
    case "hotline_1799": return t("check.phone_f_hotline_1799");
    case "unusual": return t("check.phone_f_unusual");
    default: return t("check.finding_unknown");
  }
}

function pill(verdict) {
  if (verdict === "danger") return { kind: "danger", mark: "\u2715", text: t("check.pill_danger") };
  if (verdict === "warning") return { kind: "warning", mark: "!", text: t("check.pill_warning") };
  if (verdict === "info") return { kind: "info", mark: "i", text: t("check.pill_info") };
  return { kind: "unknown", mark: "?", text: t("check.pill_unknown") };
}

// The address is shown as plain text only. It is never a link, so nobody can tap it by mistake.
function itemRow(item, describe, noneText) {
  const p = pill(item.verdict);
  const findings = Array.isArray(item.findings) ? item.findings : [];
  const lines = findings.map((finding) => {
    const text = describe(finding);
    const official = finding.code === "reported_official" ? officialUrl(finding.param) : null;
    return el("li", {}, text,
      official ? [" ", el("a", { href: official, target: "_blank", rel: "noopener noreferrer" },
        t("check.official_read"))] : null);
  });
  return el("li", { class: "check-item check-item--" + p.kind },
    el("div", { class: "check-item__top" },
      el("code", { class: "check-item__address" }, String(item.display || "")),
      el("span", { class: "check-pill check-pill--" + p.kind },
        el("span", { class: "check-pill__mark", "aria-hidden": "true" }, p.mark),
        el("span", {}, p.text))),
    lines.length
      ? el("ul", { class: "check-list" }, lines)
      : (item.verdict === "unknown" || !item.verdict ? el("p", { class: "check-item__none" }, noneText) : null));
}

function linksSection(links) {
  if (!Array.isArray(links) || !links.length) return null;
  return el("section", { class: "check-items" },
    el("h3", {}, plural("check.links_h", links.length, { n: links.length })),
    el("p", { class: "check-note" }, t("check.links_note")),
    el("ul", { class: "check-items__list" },
      links.map((item) => itemRow(item, linkFinding, t("check.link_none")))));
}

function phonesSection(phones) {
  if (!Array.isArray(phones) || !phones.length) return null;
  return el("section", { class: "check-items" },
    el("h3", {}, plural("check.phones_h", phones.length, { n: phones.length })),
    el("p", { class: "check-note" }, t("check.phones_note")),
    el("ul", { class: "check-items__list" },
      phones.map((item) => itemRow(item, phoneFinding, t("check.phone_none")))));
}

// Steps for someone who already acted. Open when the verdict is scam or unsure.
function recoverPanel(open) {
  return el("details", { class: "check-recover", open: open },
    el("summary", {}, t("check.recover_h")),
    el("p", {}, t("check.recover_intro")),
    el("ol", { class: "check-steps" },
      el("li", {}, t("check.recover_1")),
      el("li", {}, t("check.recover_2")),
      el("li", {}, t("check.recover_3")),
      el("li", {}, t("check.recover_4")),
      el("li", {}, t("check.recover_5"), " ",
        el("a", { href: "https://www.scamshield.gov.sg", target: "_blank", rel: "noopener noreferrer" },
          "scamshield.gov.sg"))));
}

function renderResult(data) {
  const info = verdictInfo(data.verdict);
  const kind = ["scam", "legit"].includes(data.verdict) ? data.verdict : "unsure";
  const parts = [
    el("h2", { class: "check-verdict", tabindex: "-1" },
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
  const linkSection = linksSection(data.links);
  if (linkSection) parts.push(linkSection);
  const phoneSection = phonesSection(data.phones);
  if (phoneSection) parts.push(phoneSection);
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
  parts.push(recoverPanel(kind !== "legit"));
  parts.push(el("button", { type: "button", class: "button button--secondary", on: { click: reset } },
    t("check.again")));
  clear(resultBox);
  resultBox.className = "check-result check-result--" + kind;
  for (const part of parts) resultBox.appendChild(part);
  resultBox.hidden = false;
  const heading = resultBox.querySelector("h2");
  if (heading) heading.focus();
  announce(info.text);
}

function reset() {
  textBox.value = "";
  updateCount();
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
  textBox.addEventListener("input", updateCount);
  updateCount();
  if (pasteButton && navigator.clipboard && typeof navigator.clipboard.readText === "function") {
    pasteButton.hidden = false;
    pasteButton.addEventListener("click", pasteFromClipboard);
  }
  fileInput.addEventListener("change", onFileChosen);
  removeButton.addEventListener("click", () => { clearPreview(); showMessage(""); });
  form.addEventListener("submit", onSubmit);
}
