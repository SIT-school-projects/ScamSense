// Message_View builder: draws a question's message as the app it arrives in
// (SMS chat, social DM, email client). All text goes in through el(), so no
// question text is ever parsed as HTML. Unknown categories use the plain
// qcard lines.
import { el } from "./dom.js";
import { subjectOf } from "../lib/message.js";
import { initialOf } from "../lib/apps.js";
import { t } from "../lib/i18n.js";

const KINDS = { sms: "sms", social_media: "dm", email: "email" };

function kindOf(category) {
  return Object.prototype.hasOwnProperty.call(KINDS, category) ? KINDS[category] : null;
}

function senderOf(brand_name) {
  const name = String(brand_name ?? "").trim();
  return name || t("msg.unknown_sender");
}

function domainLine(official_domain) {
  return official_domain ? el("p", { class: "domain" }, t("question.official_domain", { domain: official_domain })) : null;
}

function plainLines({ brand_name, official_domain, message_text }) {
  return [
    brand_name ? el("p", { class: "qcard__brand" }, brand_name) : null,
    domainLine(official_domain),
    el("p", { class: "message" }, message_text ?? ""),
  ];
}

export function messageView(q = {}, category) {
  const { brand_name, official_domain, message_text } = q || {};
  const kind = kindOf(category);
  const text = String(message_text ?? "");

  if (kind === "sms") {
    return el(
      "div",
      { class: "msg msg--sms" },
      el("div", { class: "msg__bar" }, el("span", { class: "msg__sender" }, senderOf(brand_name))),
      el("p", { class: "msg__bubble message" }, text),
      domainLine(official_domain),
    );
  }

  if (kind === "dm") {
    const sender = senderOf(brand_name);
    return el(
      "div",
      { class: "msg msg--dm" },
      el(
        "div",
        { class: "msg__bar" },
        el("span", { class: "msg__avatar", "aria-hidden": "true" }, initialOf(sender)),
        el("span", { class: "msg__sender" }, sender),
      ),
      el("p", { class: "msg__bubble message" }, text),
      domainLine(official_domain),
    );
  }

  if (kind === "email") {
    const { subject, body } = subjectOf(text);
    const from = official_domain
      ? t("msg.from_address", { name: senderOf(brand_name), address: official_domain })
      : t("msg.from_name", { name: senderOf(brand_name) });
    return el(
      "div",
      { class: "msg msg--email" },
      el(
        "div",
        { class: "msg__header" },
        el("p", { class: "msg__from" }, from),
        subject !== null ? el("p", { class: "msg__subject" }, t("msg.subject_line", { subject })) : null,
      ),
      domainLine(official_domain),
      el("p", { class: "msg__body message" }, body),
    );
  }

  return el("div", { class: "msg msg--plain" }, plainLines({ brand_name, official_domain, message_text }));
}

// Placeholder shown while a question is generated. Decorative only, so it is
// hidden from assistive tech; the page's waiting text carries the meaning.
export function messageSkeleton(category) {
  const kind = kindOf(category) || "plain";
  const bar = (extra) => el("span", { class: ["msg__line", extra] });
  let parts;
  if (kind === "sms") {
    parts = [el("div", { class: "msg__bar" }, bar("msg__line--short")), el("div", { class: "msg__bubble" }, bar(), bar(), bar("msg__line--short"))];
  } else if (kind === "dm") {
    parts = [
      el("div", { class: "msg__bar" }, el("span", { class: "msg__avatar" }), bar("msg__line--short")),
      el("div", { class: "msg__bubble" }, bar(), bar(), bar("msg__line--short")),
    ];
  } else if (kind === "email") {
    parts = [
      el("div", { class: "msg__header" }, bar(), bar("msg__line--short")),
      el("div", { class: "msg__body" }, bar(), bar(), bar(), bar("msg__line--short")),
    ];
  } else {
    parts = [bar("msg__line--short"), bar("msg__line--short"), bar(), bar(), bar("msg__line--short")];
  }
  return el("div", { class: `msg msg--${kind} msg--skeleton`, "aria-hidden": "true" }, parts);
}
