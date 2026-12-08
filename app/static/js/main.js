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

// ---------- Browser window (base.html) ----------

const browser = document.querySelector(".browser");

function startLoading() {
  if (browser) browser.classList.add("is-loading");
}

// Back / Forward / Reload buttons in the toolbar.
function bindBrowserControls() {
  const back = document.getElementById("browser-back");
  const forward = document.getElementById("browser-forward");
  const reload = document.getElementById("browser-reload");
  const nav = window.navigation;
  if (back) {
    if (nav && nav.canGoBack === false) back.disabled = true;
    back.addEventListener("click", () => history.back());
  }
  if (forward) {
    if (nav && nav.canGoForward === false) forward.disabled = true;
    forward.addEventListener("click", () => history.forward());
  }
  if (reload) {
    reload.addEventListener("click", () => {
      startLoading();
      location.reload();
    });
  }
}

// Show the loading bar while the next page loads. Uses the Navigation API where
// available (it also catches location.assign from page scripts); otherwise
// same-tab clicks on same-origin links.
function bindLoadingBar() {
  if (!browser) return;
  const nav = window.navigation;
  if (nav && typeof nav.addEventListener === "function") {
    nav.addEventListener("navigate", (event) => {
      if (event.hashChange || event.downloadRequest !== null || !event.canIntercept) return;
      if (new URL(event.destination.url).origin !== location.origin) return;
      startLoading();
    });
  } else {
    document.addEventListener("click", (event) => {
      const link = event.target instanceof Element ? event.target.closest("a[href]") : null;
      if (!link || event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (link.target && link.target !== "_self") return;
      if (link.hasAttribute("download")) return;
      const url = new URL(link.href, location.href);
      if (url.origin !== location.origin) return;
      if (url.pathname === location.pathname && url.search === location.search && url.hash) return;
      startLoading();
    });
  }
  // A page restored from the back/forward cache must not keep the bar running.
  window.addEventListener("pageshow", () => browser.classList.remove("is-loading"));
}

bindLogout();
bindBrowserControls();
bindLoadingBar();
