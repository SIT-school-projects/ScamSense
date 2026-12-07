// Category display names. Pure module: no DOM access, so it can run in Node tests.

/**
 * Human-readable label for a category key.
 * Uses names[key] when names has it as an own property; otherwise the key's
 * "_"-separated words, each with the first letter upper-cased and the rest
 * lower-cased, joined by single spaces (e.g. "social_media" -> "Social Media").
 * @param {string} key
 * @param {Record<string, string>} [names]
 * @returns {string}
 */
export function categoryName(key, names) {
  if (names && Object.prototype.hasOwnProperty.call(names, key)) {
    return names[key];
  }
  return String(key)
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(" ");
}
