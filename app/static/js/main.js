// Layout behaviour loaded on every page except /verify.
// Page scripts import categoryNames()/displayName() from here.

import { api } from "./lib/api.js";
import { categoryName } from "./lib/categories.js";

let namesCache = null;

// Category display names from the #category-names JSON block in base.html.
// Parsed once; returns {} when the block is missing or not a JSON object.
export function categoryNames() {
  if (namesCache !== null) return namesCache;
  let parsed = {};
  const block = document.getElementById("category-names");
  if (block) {
    try {
      const value = JSON.parse(block.textContent || "{}");
      if (value && typeof value === "object" && !Array.isArray(value)) parsed = value;
    } catch {
      parsed = {};
    }
  }
  namesCache = parsed;
  return namesCache;
}

export function displayName(key) {
  return categoryName(key, categoryNames());
}

function bindLogout() {
  const button = document.getElementById("logout");
  if (!button || button.dataset.bound === "true") return;
  button.dataset.bound = "true";
  button.addEventListener("click", async () => {
    button.disabled = true;
    // Navigate home whatever the outcome (e.g. the session already expired).
    await api("POST", "/api/logout", undefined, { timeoutMs: 10000 });
    location.assign("/");
  });
}

bindLogout();
