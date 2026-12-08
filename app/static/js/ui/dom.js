// Safe DOM helpers. Every piece of text is inserted as a text node or via
// textContent. There is deliberately no way to pass an HTML string.

import { t } from "../lib/i18n.js";

// Properties set directly on the element rather than via setAttribute.
const PROPS = new Set(["value", "checked", "disabled"]);

function appendChildren(node, children) {
  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    if (Array.isArray(child)) {
      appendChildren(node, child);
    } else if (child instanceof Node) {
      node.appendChild(child);
    } else {
      node.appendChild(document.createTextNode(String(child)));
    }
  }
}

// el("p", {class: "muted"}, "text", otherNode, [more, nodes])
export function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) {
      // Boolean props still need an explicit false so a reused default is cleared.
      if (PROPS.has(key) && value === false) node[key] = false;
      continue;
    }
    if (key === "on") {
      for (const [event, handler] of Object.entries(value)) {
        node.addEventListener(event, handler);
      }
    } else if (key === "class") {
      node.className = Array.isArray(value) ? value.filter(Boolean).join(" ") : String(value);
    } else if (key === "for") {
      node.htmlFor = String(value);
    } else if (PROPS.has(key)) {
      node[key] = key === "value" ? String(value) : Boolean(value);
      // Keep the attribute too so the initial state is visible in markup and CSS.
      if (key !== "value") node.setAttribute(key, "");
    } else if (key === "text") {
      // Not supported on purpose: pass text as a child instead.
      throw new Error("el(): pass text as a child, not as an attribute");
    } else if (/^on/i.test(key)) {
      // Inline handler strings are code; use {on: {event: fn}} instead.
      throw new Error(`el(): use the "on" object for event handlers, not "${key}"`);
    } else {
      node.setAttribute(key, value === true ? "" : String(value));
    }
  }
  appendChildren(node, children);
  return node;
}

export function clear(node) {
  while (node && node.firstChild) node.removeChild(node.firstChild);
  return node;
}

// Write a message to the #live region. Clearing first and setting on the next
// tick makes screen readers announce a repeated identical message again.
export function announce(text) {
  const live = document.getElementById("live");
  if (!live) return;
  live.textContent = "";
  setTimeout(() => {
    live.textContent = text === null || text === undefined ? "" : String(text);
  }, 50);
}

// Replace the container's content with an error box and an optional retry button.
export function showError(container, text, retry) {
  const box = el(
    "div",
    { class: "error-box", role: "alert" },
    el("p", {}, text),
    typeof retry === "function"
      ? el("button", { type: "button", on: { click: () => retry() } }, t("common.try_again"))
      : null,
  );
  clear(container);
  container.appendChild(box);
  announce(text);
  return box;
}
