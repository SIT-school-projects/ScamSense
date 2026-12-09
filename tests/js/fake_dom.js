// A minimal fake browser for running page scripts under Node (no dependencies).
//
// It is NOT a faithful DOM. It supports what the ScamSense scripts use: a tree of elements,
// attributes, classList, dataset, events with bubbling, a small CSS selector matcher, forms,
// and fake window / location / history / localStorage / speechSynthesis. If a page script needs
// something that is missing here, add it here (the app code is not the thing to change).
import { readFileSync } from "node:fs";

const VOID = new Set(["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"]);
const BOOLEAN_ATTRS = ["hidden", "disabled", "required", "open", "selected", "multiple", "readonly"];

// ---------------------------------------------------------------- events

export class FakeEvent {
  constructor(type, init = {}) {
    this.type = type;
    this.bubbles = init.bubbles !== false;
    this.cancelable = true;
    this.defaultPrevented = false;
    this.target = null;
    this.currentTarget = null;
    Object.assign(this, init);
  }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() { this._stopped = true; }
  stopImmediatePropagation() { this._stopped = true; }
}

class Listeners {
  constructor() { this._listeners = new Map(); }
  addEventListener(type, fn) {
    if (typeof fn !== "function") return;
    if (!this._listeners.has(type)) this._listeners.set(type, []);
    this._listeners.get(type).push(fn);
  }
  removeEventListener(type, fn) {
    const list = this._listeners.get(type);
    if (list) this._listeners.set(type, list.filter((f) => f !== fn));
  }
  _fire(event, report) {
    event.currentTarget = this;
    for (const fn of [...(this._listeners.get(event.type) || [])]) {
      try {
        const out = fn.call(this, event);
        if (out && typeof out.then === "function") out.then(undefined, report);
      } catch (error) {
        report(error);
      }
    }
  }
}

// ---------------------------------------------------------------- nodes

export class FakeNode extends Listeners {
  constructor() {
    super();
    this.childNodes = [];
    this.parentNode = null;
  }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get nextSibling() {
    if (!this.parentNode) return null;
    const list = this.parentNode.childNodes;
    return list[list.indexOf(this) + 1] || null;
  }
  get parentElement() { return this.parentNode instanceof FakeElement ? this.parentNode : null; }
  get isConnected() {
    let node = this;
    while (node.parentNode) node = node.parentNode;
    return node === node.ownerDocument?._root || node instanceof FakeDocument;
  }
  _adopt(child) {
    if (child instanceof FakeFragment) {
      const kids = [...child.childNodes];
      child.childNodes = [];
      kids.forEach((k) => { k.parentNode = null; });
      return kids;
    }
    if (child.parentNode) child.parentNode.removeChild(child);
    return [child];
  }
  appendChild(child) {
    if (!(child instanceof FakeNode)) throw new TypeError("appendChild: not a node");
    for (const k of this._adopt(child)) { k.parentNode = this; this.childNodes.push(k); }
    return child;
  }
  insertBefore(child, ref) {
    if (!ref) return this.appendChild(child);
    const kids = this._adopt(child);
    const index = this.childNodes.indexOf(ref);
    if (index < 0) throw new Error("insertBefore: reference is not a child");
    for (const k of kids) k.parentNode = this;
    this.childNodes.splice(index, 0, ...kids);
    return child;
  }
  removeChild(child) {
    const index = this.childNodes.indexOf(child);
    if (index < 0) throw new Error("removeChild: not a child");
    this.childNodes.splice(index, 1);
    child.parentNode = null;
    return child;
  }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  contains(other) {
    for (let n = other; n; n = n.parentNode) if (n === this) return true;
    return false;
  }
  _nodesFrom(items) {
    return items.map((n) => (n instanceof FakeNode ? n : new FakeText(String(n), this.ownerDocument)));
  }
  append(...items) { for (const n of this._nodesFrom(items)) this.appendChild(n); }
  prepend(...items) {
    const first = this.firstChild;
    for (const n of this._nodesFrom(items)) this.insertBefore(n, first);
  }
  after(...items) {
    const parent = this.parentNode;
    if (!parent) return;
    const next = this.nextSibling;
    for (const n of this._nodesFrom(items)) parent.insertBefore(n, next);
  }
  before(...items) {
    const parent = this.parentNode;
    if (!parent) return;
    for (const n of this._nodesFrom(items)) parent.insertBefore(n, this);
  }
  replaceWith(...items) { this.before(...items); this.remove(); }
  replaceChildren(...items) {
    for (const k of [...this.childNodes]) this.removeChild(k);
    this.append(...items);
  }
}

export class FakeText extends FakeNode {
  constructor(text, doc) { super(); this.data = text; this.ownerDocument = doc; this.nodeType = 3; }
  get textContent() { return this.data; }
  set textContent(v) { this.data = String(v); }
  get nodeValue() { return this.data; }
}

export class FakeFragment extends FakeNode {
  constructor(doc) { super(); this.ownerDocument = doc; this.nodeType = 11; }
  get textContent() { return this.childNodes.map((c) => c.textContent).join(""); }
  querySelector(sel) { return querySelectorAll(this, sel)[0] || null; }
  querySelectorAll(sel) { return querySelectorAll(this, sel); }
}

// ---------------------------------------------------------------- selectors

function parseCompound(text) {
  const parts = { tag: null, id: null, classes: [], attrs: [], nots: [] };
  let rest = text;
  const tag = /^[a-zA-Z][\w-]*|^\*/.exec(rest);
  if (tag) { parts.tag = tag[0] === "*" ? null : tag[0].toLowerCase(); rest = rest.slice(tag[0].length); }
  while (rest) {
    let m;
    if ((m = /^#([\w-]+)/.exec(rest))) parts.id = m[1];
    else if ((m = /^\.([\w-]+)/.exec(rest))) parts.classes.push(m[1]);
    else if ((m = /^\[([\w-]+)(?:([~|^$*]?=)(?:"([^"]*)"|'([^']*)'|([^\]]*)))?\]/.exec(rest))) {
      parts.attrs.push({ name: m[1], op: m[2] || null, value: m[3] ?? m[4] ?? m[5] ?? "" });
    } else if ((m = /^:not\((.*?)\)(?=$|[.#[:])/.exec(rest))) parts.nots.push(parseCompound(m[1]));
    else if ((m = /^:(first-child|last-child|hover|focus)/.exec(rest))) { /* ignored */ }
    else throw new Error(`fake DOM: unsupported selector part "${rest}" in "${text}"`);
    rest = rest.slice(m[0].length);
  }
  return parts;
}

function parseSelector(selector) {
  return selector.split(/,(?![^[(]*[\])])/).map((group) => {
    const tokens = [];
    const re = /\s*([>+~])\s*|\s+|((?:[^\s>+~[(]|\[[^\]]*\]|\([^)]*\))+)/g;
    let pending = " ";
    let m;
    while ((m = re.exec(group.trim()))) {
      if (m[1]) pending = m[1];
      else if (m[2]) { tokens.push({ combinator: pending, compound: parseCompound(m[2]) }); pending = " "; }
      else pending = " ";
    }
    return tokens;
  });
}

function matchesCompound(node, c) {
  if (!(node instanceof FakeElement)) return false;
  if (c.tag && node.tagName.toLowerCase() !== c.tag) return false;
  if (c.id !== null && node.id !== c.id) return false;
  for (const cls of c.classes) if (!node.classList.contains(cls)) return false;
  for (const a of c.attrs) {
    const has = node.hasAttribute(a.name);
    if (!has) return false;
    const v = node.getAttribute(a.name);
    if (a.op === "=" && v !== a.value) return false;
    if (a.op === "^=" && !v.startsWith(a.value)) return false;
    if (a.op === "$=" && !v.endsWith(a.value)) return false;
    if (a.op === "*=" && !v.includes(a.value)) return false;
  }
  for (const n of c.nots) if (matchesCompound(node, n)) return false;
  return true;
}

function matchesTokens(node, tokens, index) {
  const { compound, combinator } = tokens[index];
  if (!matchesCompound(node, compound)) return false;
  if (index === 0) return true;
  if (combinator === ">") return node.parentNode instanceof FakeElement && matchesTokens(node.parentNode, tokens, index - 1);
  if (combinator === "+" || combinator === "~") {
    const sibs = node.parentNode ? node.parentNode.childNodes.filter((n) => n instanceof FakeElement) : [];
    const at = sibs.indexOf(node);
    const cands = combinator === "+" ? sibs.slice(Math.max(0, at - 1), at) : sibs.slice(0, at);
    return cands.some((s) => matchesTokens(s, tokens, index - 1));
  }
  for (let p = node.parentNode; p instanceof FakeElement; p = p.parentNode) {
    if (matchesTokens(p, tokens, index - 1)) return true;
  }
  return false;
}

function matchesSelector(node, selector) {
  return parseSelector(selector).some((tokens) => tokens.length && matchesTokens(node, tokens, tokens.length - 1));
}

function descendants(root, out = []) {
  for (const child of root.childNodes) {
    if (child instanceof FakeElement) { out.push(child); descendants(child, out); }
  }
  return out;
}

function querySelectorAll(root, selector) {
  const groups = parseSelector(selector);
  return descendants(root).filter((n) => groups.some((tokens) => tokens.length && matchesTokens(n, tokens, tokens.length - 1)));
}

// ---------------------------------------------------------------- elements

class ClassList {
  constructor(el) { this.el = el; }
  _list() { return (this.el.getAttribute("class") || "").split(/\s+/).filter(Boolean); }
  _set(list) { this.el.setAttribute("class", list.join(" ")); }
  contains(c) { return this._list().includes(c); }
  add(...cs) { const l = this._list(); for (const c of cs) if (!l.includes(c)) l.push(c); this._set(l); }
  remove(...cs) { this._set(this._list().filter((c) => !cs.includes(c))); }
  toggle(c, force) {
    const want = force === undefined ? !this.contains(c) : Boolean(force);
    if (want) this.add(c); else this.remove(c);
    return want;
  }
  get length() { return this._list().length; }
  toString() { return this._list().join(" "); }
}

function makeStyle() {
  return {
    setProperty(k, v) { this[k] = String(v); },
    removeProperty(k) { delete this[k]; },
    getPropertyValue(k) { return this[k] ?? ""; },
  };
}

export class FakeElement extends FakeNode {
  constructor(tag, doc, ns = "html") {
    super();
    this.tagName = ns === "html" ? tag.toUpperCase() : tag;
    this.localName = tag.toLowerCase();
    this.namespaceURI = ns;
    this.ownerDocument = doc;
    this.nodeType = 1;
    this._attrs = new Map();
    this.style = makeStyle();
    this.dataset = {};
    this.classList = new ClassList(this);
    this._value = undefined;
    this._checked = undefined;
    this.files = [];
    this.scrollTop = 0;
    this.scrollHeight = 0;
    this.clientHeight = 0;
    this.offsetHeight = 0;
    this.offsetWidth = 0;
    this.selectionStart = 0;
  }

  // attributes
  setAttribute(name, value) {
    const v = String(value);
    this._attrs.set(name, v);
    if (name.startsWith("data-")) {
      this.dataset[name.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase())] = v;
    }
  }
  getAttribute(name) { return this._attrs.has(name) ? this._attrs.get(name) : null; }
  hasAttribute(name) { return this._attrs.has(name); }
  removeAttribute(name) { this._attrs.delete(name); }
  toggleAttribute(name, force) {
    const want = force === undefined ? !this.hasAttribute(name) : Boolean(force);
    if (want) this.setAttribute(name, ""); else this.removeAttribute(name);
    return want;
  }
  get attributes() { return [...this._attrs].map(([name, value]) => ({ name, value })); }

  // reflected properties
  get id() { return this.getAttribute("id") || ""; }
  set id(v) { this.setAttribute("id", v); }
  get className() { return this.getAttribute("class") || ""; }
  set className(v) { this.setAttribute("class", v); }
  get htmlFor() { return this.getAttribute("for") || ""; }
  set htmlFor(v) { this.setAttribute("for", v); }
  get type() { return this.getAttribute("type") || (this.localName === "button" ? "submit" : this.localName === "input" ? "text" : ""); }
  set type(v) { this.setAttribute("type", v); }
  get name() { return this.getAttribute("name") || ""; }
  set name(v) { this.setAttribute("name", v); }
  get value() {
    if (this._value !== undefined) return this._value;
    return this.getAttribute("value") ?? "";
  }
  set value(v) { this._value = String(v); }
  get checked() { return this._checked !== undefined ? this._checked : this.hasAttribute("checked"); }
  set checked(v) { this._checked = Boolean(v); }
  get textContent() { return this.childNodes.map((c) => c.textContent).join(""); }
  set textContent(v) {
    for (const k of [...this.childNodes]) this.removeChild(k);
    const text = v === null || v === undefined ? "" : String(v);
    if (text) this.appendChild(new FakeText(text, this.ownerDocument));
  }
  get innerText() { return this.textContent; }
  set innerText(v) { this.textContent = v; }
  get options() { return querySelectorAll(this, "option"); }
  get selectedIndex() { const i = this.options.findIndex((o) => o.selected || o.value === this._value); return i < 0 ? 0 : i; }
  get children() { return this.childNodes.filter((n) => n instanceof FakeElement); }
  get elements() {
    const all = querySelectorAll(this, "input, select, textarea, button");
    return Object.assign(all, {
      namedItem: (name) => all.find((n) => n.name === name || n.id === name) || null,
    });
  }

  // queries
  querySelector(sel) { return querySelectorAll(this, sel)[0] || null; }
  querySelectorAll(sel) { return querySelectorAll(this, sel); }
  matches(sel) { return matchesSelector(this, sel); }
  closest(sel) {
    for (let n = this; n instanceof FakeElement; n = n.parentNode) if (n.matches(sel)) return n;
    return null;
  }

  // behaviour
  focus() { this.ownerDocument.activeElement = this; }
  blur() {}
  select() {}
  scrollIntoView() {}
  scrollTo() {}
  getBoundingClientRect() { return { top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }; }
  getContext() { return null; }
  cloneNode(deep) {
    const copy = new FakeElement(this.localName, this.ownerDocument, this.namespaceURI);
    for (const [k, v] of this._attrs) copy.setAttribute(k, v);
    if (deep) for (const c of this.childNodes) copy.appendChild(c instanceof FakeElement ? c.cloneNode(true) : new FakeText(c.data, this.ownerDocument));
    return copy;
  }
  dispatchEvent(event) {
    event.target = event.target || this;
    const report = (e) => this.ownerDocument._env.errors.push(e);
    for (let n = this; n && !event._stopped; n = n.parentNode) {
      n._fire(event, report);
      if (!event.bubbles) return !event.defaultPrevented;
    }
    if (!event._stopped) {
      this.ownerDocument._fire(event, report);
      if (!event._stopped) this.ownerDocument._env.window._fire(event, report);
    }
    return !event.defaultPrevented;
  }
  click() { this.dispatchEvent(new FakeEvent("click")); }
}

for (const attr of BOOLEAN_ATTRS) {
  Object.defineProperty(FakeElement.prototype, attr, {
    get() { return this.hasAttribute(attr); },
    set(v) { this.toggleAttribute(attr, Boolean(v)); },
  });
}
for (const [prop, attr] of [["href", "href"], ["src", "src"], ["placeholder", "placeholder"], ["lang", "lang"],
  ["title", "title"], ["alt", "alt"], ["target", "target"], ["rel", "rel"], ["role", "role"]]) {
  Object.defineProperty(FakeElement.prototype, prop, {
    get() { return this.getAttribute(attr) ?? ""; },
    set(v) { this.setAttribute(attr, v); },
  });
}

// ---------------------------------------------------------------- HTML templates

// Turns a Jinja template into plain markup: drops comments/tags/expressions, keeps every block
// and both branches of every {% if %}. Good enough to learn which ids exist on a page.
export function flattenTemplate(source) {
  return source
    .replace(/\{#[\s\S]*?#\}/g, "")
    .replace(/\{%\s*block\s+main_attrs\s*%\}[\s\S]*?\{%\s*endblock\s*%\}/g, "")
    .replace(/\{%[\s\S]*?%\}/g, "")
    .replace(/\{\{[\s\S]*?\}\}/g, "")
    .replace(/<script[\s\S]*?<\/script>/g, "")
    .replace(/<style[\s\S]*?<\/style>/g, "")
    .replace(/<!--[\s\S]*?-->/g, "");
}

export function parseHtml(html, doc, parent) {
  const stack = [parent];
  const tokens = /<\/?([a-zA-Z][\w:-]*)((?:\s+[^\s=>/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*(\/?)>|([^<]+)/g;
  let m;
  while ((m = tokens.exec(html))) {
    const top = stack[stack.length - 1];
    if (m[4] !== undefined) {
      if (m[4].trim()) top.appendChild(new FakeText(m[4].replace(/\s+/g, " "), doc));
      continue;
    }
    const tag = m[1].toLowerCase();
    if (m[0].startsWith("</")) {
      for (let i = stack.length - 1; i > 0; i -= 1) {
        if (stack[i].localName === tag) { stack.length = i; break; }
      }
      continue;
    }
    const node = doc.createElement(tag);
    const attrRe = /([^\s=>/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g;
    let a;
    while ((a = attrRe.exec(m[2]))) node.setAttribute(a[1], a[2] ?? a[3] ?? a[4] ?? "");
    top.appendChild(node);
    if (!VOID.has(tag) && !m[3]) stack.push(node);
  }
}

// ---------------------------------------------------------------- document

export class FakeDocument extends Listeners {
  constructor(env) {
    super();
    this._env = env;
    this.ownerDocument = this;
    this.nodeType = 9;
    this.cookie = "";
    this.title = "";
    this.activeElement = null;
    this.documentElement = this.createElement("html");
    this.head = this.createElement("head");
    this.body = this.createElement("body");
    this.documentElement.append(this.head, this.body);
    this._root = this.documentElement;
    this.childNodes = [this.documentElement];
  }
  createElement(tag) { return new FakeElement(tag, this); }
  createElementNS(ns, tag) { return new FakeElement(tag, this, ns); }
  createTextNode(text) { return new FakeText(String(text), this); }
  createDocumentFragment() { return new FakeFragment(this); }
  createRange() { return { selectNodeContents() {}, selectNode() {} }; }
  getElementById(id) { return this._root.querySelector(`#${id}`); }
  querySelector(sel) { return this._root.matches(sel) ? this._root : this._root.querySelector(sel); }
  querySelectorAll(sel) { return this._root.querySelectorAll(sel); }
  dispatchEvent(event) { event.target = event.target || this; this._fire(event, (e) => this._env.errors.push(e)); }
}

// ---------------------------------------------------------------- environment

const GLOBAL_NAMES = ["document", "window", "location", "history", "navigator", "localStorage", "sessionStorage",
  "matchMedia", "getComputedStyle", "Node", "Element", "HTMLElement", "Text", "Event", "CustomEvent", "CSS",
  "SpeechSynthesisUtterance", "HTMLInputElement", "HTMLButtonElement", "HTMLSelectElement", "HTMLTextAreaElement", "HTMLFormElement", "HTMLAnchorElement", "HTMLImageElement", "fetch", "setTimeout", "clearTimeout", "setInterval", "clearInterval",
  "requestAnimationFrame", "cancelAnimationFrame", "speechSynthesis"];

function memoryStorage() {
  const map = new Map();
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => { map.set(k, String(v)); },
    removeItem: (k) => { map.delete(k); },
    clear: () => map.clear(),
  };
}

// Timers: short ones run on the next macrotask (so polling loops and announce() settle fast);
// long ones (request time-outs, 5 s or more) never fire; intervals never fire.
function makeTimers() {
  const live = new Map();
  let next = 1;
  return {
    setTimeout(fn, ms = 0, ...args) {
      const id = next++;
      if (Number(ms) >= 5000) return id;
      const handle = setImmediate(() => { live.delete(id); fn(...args); });
      live.set(id, handle);
      return id;
    },
    clearTimeout(id) { const h = live.get(id); if (h) clearImmediate(h); live.delete(id); },
    setInterval() { return next++; },
    clearInterval() {},
  };
}

// install({url, lang, catalog, categoryNames, templates, mainData}) -> env. Call env.teardown() after.
export function install(options) {
  const { pathname = "/", search = "", hash = "", lang = "en", catalog = {}, categoryNames = {},
    templateFiles = [], mainData = {}, userAgent = "node-smoke" } = options;
  const saved = new Map(GLOBAL_NAMES.map((n) => [n, Object.getOwnPropertyDescriptor(globalThis, n)]));
  const env = { errors: [], navigations: [], fetchCalls: [], timers: makeTimers() };

  const doc = new FakeDocument(env);
  env.document = doc;
  doc.documentElement.setAttribute("lang", lang);
  doc.documentElement.setAttribute("data-theme", "system");

  const window = new Listeners();
  Object.assign(window, { innerHeight: 800, innerWidth: 1200, scrollY: 0, getSelection: () => ({ removeAllRanges() {}, addRange() {}, toString: () => "" }) });
  window.matchMedia = (query) => ({ matches: false, media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
  window.getComputedStyle = () => ({ overflowY: "visible", getPropertyValue: () => "" });
  window.scrollTo = () => {};
  env.window = window;

  const location = {
    pathname, search, hash, origin: "http://localhost", host: "localhost", protocol: "http:",
    get href() { return `http://localhost${this.pathname}${this.search}${this.hash}`; },
    assign(url) { env.navigations.push(String(url)); },
    replace(url) { env.navigations.push(String(url)); },
    reload() { env.navigations.push("reload"); },
  };
  const history = { length: 1, back() { env.navigations.push("back"); }, replaceState() {}, pushState() {} };
  const navigator = { userAgent, language: lang, clipboard: { writeText: async () => {} }, onLine: true };
  window.location = location;
  window.history = history;
  window.navigator = navigator;
  window.document = doc;
  window.localStorage = memoryStorage();
  window.sessionStorage = memoryStorage();
  window.speechSynthesis = { speaking: false, speak() {}, cancel() {}, getVoices: () => [], addEventListener() {} };
  window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  window.requestAnimationFrame = (fn) => env.timers.setTimeout(fn, 0);

  // Build the page: base shell (all blocks), page template inside <main id="main">.
  const read = (file) => flattenTemplate(readFileSync(new URL(`../../app/templates/${file}`, import.meta.url), "utf8"));
  parseHtml(read("base.html"), doc, doc.body);
  const main = doc.getElementById("main");
  for (const file of templateFiles) parseHtml(read(file), doc, main);
  for (const [k, v] of Object.entries(mainData)) main.setAttribute(`data-${k.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`, v);

  const i18n = doc.createElement("script");
  i18n.setAttribute("type", "application/json");
  i18n.setAttribute("id", "i18n");
  i18n.textContent = JSON.stringify(catalog);
  const names = doc.createElement("script");
  names.setAttribute("type", "application/json");
  names.setAttribute("id", "category-names");
  names.textContent = JSON.stringify(categoryNames);
  doc.body.append(i18n, names);

  const define = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true, enumerable: false });
  define("document", doc);
  define("window", window);
  define("location", location);
  define("history", history);
  define("navigator", navigator);
  define("localStorage", window.localStorage);
  define("sessionStorage", window.sessionStorage);
  define("matchMedia", window.matchMedia);
  define("getComputedStyle", window.getComputedStyle);
  define("Node", FakeNode);
  define("Element", FakeElement);
  define("HTMLElement", FakeElement);
  define("Text", FakeText);
  for (const [name, tag] of [["HTMLInputElement", "input"], ["HTMLButtonElement", "button"], ["HTMLSelectElement", "select"],
    ["HTMLTextAreaElement", "textarea"], ["HTMLFormElement", "form"], ["HTMLAnchorElement", "a"], ["HTMLImageElement", "img"]]) {
    define(name, { [Symbol.hasInstance]: (n) => n instanceof FakeElement && n.localName === tag });
  }
  define("Event", FakeEvent);
  define("CustomEvent", FakeEvent);
  define("CSS", { escape: (s) => String(s) });
  define("SpeechSynthesisUtterance", window.SpeechSynthesisUtterance);
  define("speechSynthesis", window.speechSynthesis);
  define("setTimeout", env.timers.setTimeout);
  define("clearTimeout", env.timers.clearTimeout);
  define("setInterval", env.timers.setInterval);
  define("clearInterval", env.timers.clearInterval);
  define("requestAnimationFrame", window.requestAnimationFrame);
  define("cancelAnimationFrame", env.timers.clearTimeout);
  window.setTimeout = env.timers.setTimeout;
  window.clearTimeout = env.timers.clearTimeout;

  env.teardown = () => {
    for (const [name, descriptor] of saved) {
      if (descriptor) Object.defineProperty(globalThis, name, descriptor);
      else delete globalThis[name];
    }
  };
  return env;
}
