// Device frame helpers for the result page. Importing this module has no side
// effects, so deviceForKind can run in Node tests; applyDevice needs a DOM.
import { appKind } from "../lib/apps.js";

/**
 * Device frame for an app kind: "tablet" for messages and social, else "browser".
 * @param {unknown} kind
 * @returns {"tablet"|"browser"}
 */
export function deviceForKind(kind) {
  return kind === "messages" || kind === "social" ? "tablet" : "browser";
}

/**
 * Set data-device on the frame element for a category.
 * @param {unknown} category
 */
export function applyDevice(category) {
  document
    .querySelector(".browser")
    ?.setAttribute("data-device", deviceForKind(appKind(category)));
}
