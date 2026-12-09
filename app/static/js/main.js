// Layout behaviour loaded on every page except /verify.
// Page scripts import categoryNames()/displayName() from here.

import { api } from "./lib/api.js";
import { t } from "./lib/i18n.js";
import { categoryName } from "./lib/categories.js";
import { THEMES, THEME_LABELS, nextTheme } from "./lib/theme.js";
import { announce } from "./ui/dom.js";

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

// Exit and Back buttons in the toolbar. Exit uses location.assign so the
// test page's beforeunload guard still fires.
function bindBrowserControls() {
  const exit = document.getElementById("browser-exit");
  const back = document.getElementById("browser-back");
  const nav = window.navigation;
  // The red window dot in the tab strip closes the window the same way.
  const closeDot = document.getElementById("browser-close");
  if (closeDot) closeDot.addEventListener("click", () => location.assign("/dashboard"));
  if (exit) {
    exit.addEventListener("click", () => location.assign("/dashboard"));
  }
  if (back) {
    if (nav && nav.canGoBack === false) back.disabled = true;
    back.addEventListener("click", () => {
      const canGoBack = nav && typeof nav.canGoBack === "boolean" ? nav.canGoBack : history.length > 1;
      if (canGoBack) history.back();
      else location.assign("/dashboard");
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

// ---------- Theme picker and theme button ----------
// Saves the choice in a cookie (read by the server for the next page) and
// applies it now, cross-fading where the browser supports view transitions.

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
}

// Shared by #theme-select (plain pages) and #theme-cycle (framed pages).
function setTheme(theme, message) {
  const value = THEMES.includes(theme) ? theme : "system";
  document.cookie = `theme=${value}; path=/; max-age=31536000; samesite=lax`;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce || typeof document.startViewTransition !== "function") {
    applyTheme(value);
  } else {
    try {
      document.startViewTransition({ update: () => applyTheme(value), types: ["theme"] });
    } catch {
      applyTheme(value); // older engines without transition types
    }
  }
  announce(message);
  return value;
}

function bindThemePicker() {
  const select = document.getElementById("theme-select");
  if (!select) return;
  select.addEventListener("change", () => {
    setTheme(select.value, t("themejs.changed", { name: select.options[select.selectedIndex].text }));
  });
}

// Toolbar button: system -> light -> dark -> system. CSS shows the
// icon matching html[data-theme], so only the label and title change here.
function bindThemeCycle() {
  const button = document.getElementById("theme-cycle");
  if (!button) return;
  button.addEventListener("click", () => {
    const next = nextTheme(document.documentElement.dataset.theme);
    const label = t("base.theme", { name: THEME_LABELS[next] });
    setTheme(next, label);
    button.setAttribute("aria-label", label);
    button.title = label;
  });
}

// ---------- Language selector ----------
// Saves the choice in the "lang" cookie and reloads, because the server draws the page text.
function bindLangPicker() {
  const select = document.getElementById("lang-select");
  if (!select) return;
  select.addEventListener("change", () => {
    document.cookie = `lang=${encodeURIComponent(select.value)}; path=/; max-age=31536000; samesite=lax`;
    location.reload();
  });
}

// ---------- Dashboard menu (small screens) ----------
// Up to 900px wide the dashboard sidebar becomes a slide-in menu opened by the
// hamburger button in the top bar. Without JavaScript the sidebar stays a
// scrolling row of links (dash.css); the "dash-menu-ready" class turns the menu on.
function bindDashMenu() {
  const button = document.getElementById("dash-menu");
  const sidebar = document.getElementById("dash-sidebar");
  if (!button || !sidebar) return;
  const closeButton = document.getElementById("dash-menu-close");
  const backdrop = document.getElementById("dash-backdrop");
  const content = document.querySelector(".dash-main");
  const wide = typeof window.matchMedia === "function" ? window.matchMedia("(min-width: 901px)") : null;
  document.body.classList.add("dash-menu-ready");
  let open = false;

  function setOpen(next, { focus = true } = {}) {
    open = next;
    document.body.classList.toggle("dash-menu-open", open);
    button.setAttribute("aria-expanded", String(open));
    if (backdrop) backdrop.hidden = !open;
    if (content) content.inert = open; // the page behind the menu can't be reached while it is open
    if (!focus) return;
    if (open) {
      const first = sidebar.querySelector("a, button");
      if (first) first.focus();
    } else {
      button.focus();
    }
  }

  button.addEventListener("click", () => setOpen(!open));
  if (closeButton) closeButton.addEventListener("click", () => setOpen(false));
  if (backdrop) backdrop.addEventListener("click", () => setOpen(false));
  // Choosing a link closes the menu (the Training/Testing links stay on the same page).
  sidebar.addEventListener("click", (event) => {
    const target = event.target;
    if (open && target && typeof target.closest === "function" && target.closest("a")) setOpen(false, { focus: false });
  });
  document.addEventListener("keydown", (event) => {
    if (open && event.key === "Escape") setOpen(false);
  });
  // Growing past 900px shows the normal sidebar, so drop the open state.
  if (wide && typeof wide.addEventListener === "function") {
    wide.addEventListener("change", (event) => {
      if (event.matches && open) setOpen(false, { focus: false });
    });
  }
}

bindLogout();
bindDashMenu();
bindLangPicker();
bindBrowserControls();
bindThemePicker();
bindThemeCycle();
bindLoadingBar();
