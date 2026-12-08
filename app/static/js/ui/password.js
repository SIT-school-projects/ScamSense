// Password show/hide toggle. No top-level DOM use, so Node can import it.
import { t } from "../lib/i18n.js";

export function nextPasswordType(type) {
  return type === "password" ? "text" : "password";
}

export function togglePassword(input, button) {
  const type = nextPasswordType(input.type);
  input.type = type;
  const shown = type === "text";
  button.setAttribute("aria-pressed", shown ? "true" : "false");
  button.setAttribute("aria-label", shown ? t("pw.hide") : t("form.show_password"));
}

export function bindPasswordToggles(root = document) {
  for (const button of root.querySelectorAll("[data-toggle-password]")) {
    const wrap = button.closest(".input-wrap") || button.parentElement;
    const input = wrap && wrap.querySelector("input");
    if (!input) continue;
    button.addEventListener("click", () => togglePassword(input, button));
  }
}
