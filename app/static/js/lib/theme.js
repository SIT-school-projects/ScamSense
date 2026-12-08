// Display theme cycle for the browser toolbar. Pure module: no DOM access, so it can run in Node tests.

import { t } from "./i18n.js";

/** Theme keys in cycle order. Must match THEMES in app/routes/pages.py. */
export const THEMES = ["system", "light", "dark", "contrast"];

/** Display labels in the page language (getters, read each time). */
export const THEME_LABELS = {
  get system() { return t("theme.system"); },
  get light() { return t("theme.light"); },
  get dark() { return t("theme.dark"); },
  get contrast() { return t("theme.contrast"); },
};

/**
 * The theme after `current` in the cycle system -> light -> dark -> contrast -> system.
 * Unknown values are treated as "system", so they return "light".
 * @param {unknown} current
 * @returns {string}
 */
export function nextTheme(current) {
  const i = THEMES.indexOf(current);
  return THEMES[(Math.max(i, 0) + 1) % THEMES.length];
}
