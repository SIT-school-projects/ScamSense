// Org_Register_Page: register an organisation and its admin, then show the org code.
import { api, errorText, WAIT_TEXT } from "../lib/api.js";
import { RULES } from "../lib/validate.js";
import { el, clear, announce } from "../ui/dom.js";
import { bindForm, setFormMessage } from "../ui/forms.js";
import { bindPasswordToggles } from "../ui/password.js";

bindPasswordToggles();

const form = document.getElementById("org-register-form");
const section = document.getElementById("org-register");

// Select the text inside a node so the user can copy it by hand.
function selectText(node) {
  const selection = window.getSelection();
  if (!selection) return;
  const range = document.createRange();
  range.selectNodeContents(node);
  selection.removeAllRanges();
  selection.addRange(range);
}

async function copyCode(code, codeNode, statusNode) {
  let copied = false;
  if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    try {
      await navigator.clipboard.writeText(code);
      copied = true;
    } catch {
      copied = false;
    }
  }
  const text = copied ? "Code copied" : "Press Ctrl+C to copy";
  if (!copied) selectText(codeNode);
  statusNode.textContent = text;
  announce(text);
}

function showSuccess(code) {
  const codeNode = el("p", { class: "code-box", id: "org-code" }, code);
  const copyStatus = el("p", { class: "muted", role: "status" });
  const copyButton = el(
    "button",
    { type: "button", on: { click: () => copyCode(code, codeNode, copyStatus) } },
    "Copy code",
  );
  const heading = el("h1", { tabindex: "-1" }, "Your organisation is registered");
  const box = el(
    "div",
    { class: "success-box stack" },
    heading,
    el("p", {}, "Your organisation code:"),
    codeNode,
    el("div", { class: "actions" }, copyButton),
    copyStatus,
    el("p", {}, "Share this code with your learners. They enter it when they register so you can track their progress."),
    el("p", {}, el("a", { href: "/admin", class: "button" }, "Go to the admin dashboard")),
  );
  clear(section);
  section.appendChild(box);
  heading.focus();
  announce(`Organisation registered. Your organisation code is ${code}.`);
}

async function submit(values) {
  setFormMessage(form, "");
  const body = {
    org_name: values.org_name.trim(),
    admin_name: values.admin_name.trim(),
    email: values.email.trim(),
    password: values.password,
  };
  const { ok, status, data } = await api("POST", "/api/org/register", body);

  if (ok) {
    const code = data && (data.org_code ?? data.code);
    if (typeof code === "string" && code !== "") {
      showSuccess(code);
      return;
    }
    // Registered but no code in the response: the admin page shows the code.
    location.assign("/admin");
    return;
  }

  // Keep org name, admin name and email; always clear the password.
  form.elements.namedItem("password").value = "";
  setFormMessage(form, status === 429 ? WAIT_TEXT : errorText(status, data));
}

if (form && section) {
  bindForm(form, { rules: RULES.org_register, submit });
}
