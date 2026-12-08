// Display theme cycle for the browser toolbar. Pure module: no DOM access, so it can run in Node tests.

/** Theme keys in cycle order. Must match THEMES in app/routes/pages.py. */
export const THEMES = ["system", "light", "dark", "contrast"];

/** Display labels. Must match the labels in THEMES in app/routes/pages.py. */
export const THEME_LABELS = {
  system: "System",
  light: "Light",
  dark: "Dark",
  contrast: "High contrast",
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
