// Form binding: client-side validation, field errors and submit locking.
import { t } from "../lib/i18n.js";
import { validate } from "../lib/validate.js";
import { el, announce } from "./dom.js";

function readValues(form, rules) {
  const values = {};
  for (const field of Object.keys(rules)) {
    const input = form.elements.namedItem(field);
    values[field] = input && "value" in input ? input.value : "";
  }
  return values;
}

function errorNode(form, input, field) {
  const id = `${field}-error`;
  let node = form.querySelector(`#${CSS.escape(id)}`);
  if (!node) {
    node = el("p", { class: "field-error", id });
    input.after(node);
  }
  return node;
}

function addDescribedBy(input, id) {
  const ids = (input.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
  if (!ids.includes(id)) ids.push(id);
  input.setAttribute("aria-describedby", ids.join(" "));
}

function showFieldErrors(form, rules, errors) {
  let first = null;
  for (const field of Object.keys(rules)) {
    const input = form.elements.namedItem(field);
    if (!input || !(input instanceof Element)) continue;
    const message = errors[field];
    const node = errorNode(form, input, field);
    node.textContent = message || "";
    if (message) {
      input.setAttribute("aria-invalid", "true");
      addDescribedBy(input, node.id);
      if (!first) first = input;
    } else {
      input.removeAttribute("aria-invalid");
    }
  }
  return first;
}

// Show (or clear, with an empty text) the form-level message and announce it.
export function setFormMessage(form, text) {
  let node = form.querySelector(".form-message");
  if (!node) {
    node = el("p", { class: "form-message" });
    form.appendChild(node);
  }
  node.textContent = text || "";
  if (text) announce(text);
  return node;
}

// bindForm(form, {rules, submit}): submit(values) runs only when validation passes.
export function bindForm(form, { rules, submit }) {
  form.setAttribute("novalidate", "");
  let busy = false;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy) return;
    const values = readValues(form, rules);
    const errors = validate(values, rules);
    const firstInvalid = showFieldErrors(form, rules, errors);
    if (firstInvalid) {
      setFormMessage(form, "");
      announce(t("common.fix_fields"));
      firstInvalid.focus();
      return;
    }
    const button = form.querySelector('button[type="submit"], button:not([type]), input[type="submit"]');
    busy = true;
    if (button) button.disabled = true;
    try {
      await submit(values);
    } finally {
      busy = false;
      if (button) button.disabled = false;
    }
  });
}
