// Activity cards for the dashboard (Requirements 5.2-5.5, 5.7, 5.8, 5.10, 5.13).
//
// CSS class names (to be styled in dash.css):
//   .card-grid                 grid of cards
//   .card-section              a "To do" / "Completed" group (heading + grid)
//   .activity-card             the <a> that covers the whole card
//   .activity-card--training | --test   kind modifier
//   .activity-card--done       completed card
//   .activity-card--locked     muted test card whose training is not done
//   .activity-card__top        row holding icon tile and tag chip
//   .activity-card__icon       coloured icon tile; modifier --messages --social --mail --plain
//   .activity-card__tag        grey chip with the category display name
//   .activity-card__title      title text
//   .activity-card__meta       meta row; children .activity-card__meta-item
//   .activity-card__status     status text line (e.g. "Complete training to unlock")
//   .activity-card__check      check circle for completed cards (holds .visually-hidden "Completed")
//   .activity-card__lock       lock icon wrapper
//
// Pure of page state: display names are passed in as an argument.

import { el } from "./dom.js";
import { appKind } from "../lib/apps.js";
import { t } from "../lib/i18n.js";

const NS = "http://www.w3.org/2000/svg";

// Build an inline SVG element tree from [tag, attrs, ...children] specs.
function svg(tag, attrs, ...children) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, String(v));
  for (const c of children) if (c) node.appendChild(c);
  return node;
}

function icon(...paths) {
  return svg(
    "svg",
    {
      viewBox: "0 0 24 24",
      width: 20,
      height: 20,
      fill: "none",
      stroke: "currentColor",
      "stroke-width": 2,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "aria-hidden": "true",
      focusable: "false",
    },
    ...paths.map((d) => svg("path", { d })),
  );
}

const PATHS = {
  messages: ["M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"],
  social: [
    "M17 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2",
    "M10 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z",
    "M21 20v-2a4 4 0 0 0-3-3.9",
    "M16 3.1a3.5 3.5 0 0 1 0 6.8",
  ],
  mail: ["M3 6h18v12H3z", "M3 7l9 6 9-6"],
  phone: ["M5 4h3.5l1.8 4.5-2.3 1.4a11.5 11.5 0 0 0 6.1 6.1l1.4-2.3L19 15.5V19a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"],
  plain: ["M12 3l8 3v6c0 4.5-3.2 8.2-8 9-4.8-.8-8-4.5-8-9V6z"],
  lock: ["M5 11h14v10H5z", "M8 11V7a4 4 0 0 1 8 0v4"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  book: ["M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z", "M4 5v16"],
  help: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.5", "M12 17h.01"],
  list: ["M8 6h13", "M8 12h13", "M8 18h13", "M3 6h.01", "M3 12h.01", "M3 18h.01"],
  target: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"],
  star: ["M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"],
};

/** Category icon (inline SVG) for a category key; generic shield otherwise. */
export function categoryIcon(category) {
  return icon(...PATHS[appKind(category)]);
}

function metaItem(iconName, text) {
  return el("span", { class: "activity-card__meta-item" }, icon(...PATHS[iconName]), text);
}

/**
 * Build one Activity_Card anchor.
 * @param {{kind:string, category:string, title:string, locked:boolean, done:boolean, bestText:string}} item
 * @param {(category:string)=>string} [nameOf] display-name lookup
 */
export function activityCard(item, nameOf = (c) => String(c)) {
  const isTest = item.kind === "test";
  const locked = Boolean(item.locked);
  const done = Boolean(item.done);
  const slug = encodeURIComponent(item.category);
  const href = isTest && !locked ? `/test/${slug}` : `/training/${slug}`;

  // The phone test is one live call, not 5 questions (spec section 4).
  const isCall = isTest && item.category === "phone";
  const meta = isTest
    ? [
        metaItem("list", isCall ? t("cards.one_call") : t("cards.questions")),
        metaItem("target", isCall ? t("cards.call_pass") : t("dashv2.pass_mark", { mark: 4, total: 5 })),
        item.bestText ? metaItem("star", item.bestText) : null,
      ]
    : [metaItem("book", t("cards.parts")), metaItem("help", t("cards.quiz_question"))];

  let statusText;
  if (locked) statusText = t("dash.unlock_hint");
  else if (done) statusText = t("dash.completed");
  else statusText = isTest ? t("cards.ready") : t("cards.not_completed");

  return el(
    "a",
    {
      class: [
        "activity-card",
        isTest ? "activity-card--test" : "activity-card--training",
        done && "activity-card--done",
        locked && "activity-card--locked",
      ],
      href,
    },
    el(
      "span",
      { class: "activity-card__top" },
      el("span", { class: ["activity-card__icon", `activity-card__icon--${appKind(item.category)}`] }, categoryIcon(item.category)),
      el("span", { class: "activity-card__tag" }, nameOf(item.category)),
    ),
    el("span", { class: "activity-card__title" }, item.title),
    el("span", { class: "activity-card__meta" }, meta),
    el(
      "span",
      { class: "activity-card__status" },
      locked ? el("span", { class: "activity-card__lock" }, icon(...PATHS.lock)) : null,
      statusText,
    ),
    done && !locked
      ? el("span", { class: "activity-card__check" }, icon(...PATHS.check), el("span", { class: "visually-hidden" }, t("dash.completed")))
      : null,
  );
}
