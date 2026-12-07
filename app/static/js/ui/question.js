// Question_Card builder. Produces the same markup and classes as the
// question_card Jinja macro in app/templates/_macros.html.
import { el } from "./dom.js";

let cardCounter = 0;

export function questionCard(
  { brand_name, official_domain, message_text, options } = {},
  { name, selectable = true, highlightIndex = null, chosenIndex = null, legend } = {},
) {
  const groupName = name || `q-${++cardCounter}`;
  const card = el(
    "article",
    { class: "qcard" },
    // Training examples may omit brand and domain; skip those lines then.
    brand_name ? el("p", { class: "qcard__brand" }, brand_name) : null,
    official_domain ? el("p", { class: "domain" }, `Official domain: ${official_domain}`) : null,
    el("p", { class: "message" }, message_text ?? ""),
  );

  if (Array.isArray(options) && options.length > 0) {
    const fieldset = el("fieldset", {}, el("legend", {}, legend || "Choose the best answer"));
    options.forEach((text, index) => {
      const classes = ["option"];
      const tags = [];
      if (index === highlightIndex) {
        classes.push("option--correct");
        tags.push(el("span", { class: "option__tag" }, "✓ Correct answer"));
      }
      if (index === chosenIndex) {
        classes.push("option--chosen");
        tags.push(el("span", { class: "option__tag" }, "Your answer"));
      }
      const input = el("input", {
        type: "radio",
        name: groupName,
        value: String(index),
        disabled: !selectable,
        checked: !selectable && index === chosenIndex,
      });
      fieldset.appendChild(el("label", { class: classes }, input, " ", el("span", {}, text), tags));
    });
    card.appendChild(fieldset);
  }
  return card;
}
