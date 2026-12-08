// App_Shell builder: draws training, test and result content as a generic app
// for the category's App_Kind (messages, social, mail) with a Conversation_List
// and one Thread per Conversation. "plain" keeps today's qcard rendering.
// Class names match the "App shell layout" section of style.css. Every piece
// of text goes in through el(), never as an HTML string.
import { el, clear, announce } from "./dom.js";
import { messageView } from "./message.js";
import { APP_KINDS, handleOf, initialOf, optionText } from "../lib/apps.js";
import { subjectOf } from "../lib/message.js";
import { t } from "../lib/i18n.js";

let shellCounter = 0;
let radioCounter = 0;

function isNode(value) {
  return typeof Node !== "undefined" && value instanceof Node;
}

// A question-like object ({brand_name, official_domain, message_text}).
function isQuestion(value) {
  return value !== null && typeof value === "object" && !isNode(value) && !Array.isArray(value);
}

function textOf(content) {
  if (content === null || content === undefined) return "";
  if (isNode(content)) return content.textContent || "";
  if (Array.isArray(content)) return content.map(textOf).join(" ");
  if (isQuestion(content)) return String(content.message_text ?? "");
  return String(content);
}

function senderOf(name) {
  const s = String(name ?? "").trim();
  return s || t("msg.unknown_sender");
}

function domainLine(domain) {
  return domain ? el("p", { class: "domain" }, t("question.official_domain", { domain })) : null;
}

// Bubble body for messages/social: the text plus an optional domain line.
function messageBody(content, domain) {
  if (isQuestion(content)) {
    return [String(content.message_text ?? ""), domainLine(domain ?? content.official_domain)];
  }
  return [content, domainLine(domain)];
}

/**
 * Reply_Cards: a fieldset of large labelled radio cards.
 * With `chosen` / `correct` the cards get the same option--chosen /
 * option--correct tags as questionCard ("Your answer", "✓ Correct answer").
 */
export function replyCards({ name, legend, options, disabled = false, chosen = null, correct = null } = {}) {
  const group = name || `reply-${++radioCounter}`;
  const fieldset = el("fieldset", { class: "reply-cards" }, el("legend", {}, legend || t("option.choose_reply")));
  (Array.isArray(options) ? options : []).forEach((text, index) => {
    const classes = ["reply-card"];
    const tags = [];
    if (correct !== null && index === correct) {
      classes.push("option--correct");
      tags.push(el("span", { class: "option__tag" }, t("option.correct_tag")));
    }
    if (chosen !== null && index === chosen) {
      classes.push("option--chosen");
      tags.push(el("span", { class: "option__tag" }, t("option.your_answer_tag")));
    }
    const input = el("input", {
      type: "radio",
      name: group,
      value: String(index),
      disabled: Boolean(disabled),
      checked: chosen !== null && index === chosen,
    });
    fieldset.appendChild(el("label", { class: classes }, input, el("span", {}, optionText(text)), tags));
  });
  return fieldset;
}

/**
 * Build an App_Shell.
 * @param {{kind: string, title?: string}} opts
 */
export function createShell({ kind, title } = {}) {
  const appKindName = APP_KINDS.includes(kind) ? kind : "plain";
  const plain = appKindName === "plain";
  const mail = appKindName === "mail";
  const social = appKindName === "social";
  const prefix = `app${++shellCounter}`;

  const list = plain ? null : el("ul", {});
  const pane = el("div", { class: "app__pane" });
  const root = el(
    "div",
    { class: ["app", `app--${appKindName}`], "data-view": plain ? null : "list" },
    plain ? null : el("nav", { class: "app__list", "aria-label": title || t("msg.conversations") }, list),
    pane,
  );

  /** @type {Map<string, object>} */
  const convs = new Map();
  let openId = null;

  function get(id) {
    const conv = convs.get(String(id));
    if (!conv) throw new Error(`createShell: unknown conversation "${id}"`);
    return conv;
  }

  // Redraw the button's badge, dot, hidden text and unread styling.
  function paintButton(conv) {
    if (!conv.button) return;
    const { unread, answered } = conv.state;
    clear(conv.badge);
    conv.badge.className = "app__badge";
    let hidden = "";
    if (answered === "correct" || answered === "incorrect") {
      const ok = answered === "correct";
      conv.badge.classList.add(ok ? "app__badge--ok" : "app__badge--bad");
      conv.badge.appendChild(document.createTextNode(ok ? "✓" : "✗"));
      hidden = ok ? t("msg.state_correct") : t("msg.state_incorrect");
    } else if (unread > 0) {
      if (!mail) conv.badge.appendChild(document.createTextNode(String(unread)));
      hidden = t("msg.state_unread", { n: unread });
    }
    conv.dot.hidden = !(mail && unread > 0 && !answered);
    conv.button.classList.toggle("app__conv--unread", unread > 0);
    conv.hiddenText.textContent = hidden;
  }

  function setText(node, text) {
    if (node) node.textContent = text === null || text === undefined ? "" : String(text);
  }

  function makeThread(conv) {
    const titleId = `${prefix}-${conv.domId}-title`;
    const heading = el("h2", { class: plain ? "visually-hidden" : "app__title", id: titleId, tabindex: "-1" }, conv.name);
    const avatar = plain ? null : el("span", { class: "app__avatar", "aria-hidden": "true" }, conv.avatar);
    const info = social ? el("p", { class: "app__info" }, `@${handleOf(conv.name)}`) : null;
    const header = plain
      ? heading
      : el(
          "header",
          { class: "app__header" },
          el(
            "button",
            {
              type: "button",
              class: "app__back",
              "aria-label": t("msg.back_to_list"),
              on: { click: back },
            },
            el("span", { "aria-hidden": "true" }, "‹"),
          ),
          avatar,
          heading,
          info,
        );

    let profile = null;
    if (social) {
      profile = {
        avatar: el("span", { class: ["app__avatar", "app__avatar--large"], "aria-hidden": "true" }, conv.avatar),
        name: el("p", { class: "app__profile-name" }, el("strong", {}, conv.name)),
        handle: el("p", { class: "app__profile-handle muted" }, `@${handleOf(conv.name)}`),
        desc: el("p", { class: "app__profile-desc" }, conv.description || ""),
      };
      profile.el = el("div", { class: "app__profile" }, profile.avatar, profile.name, profile.handle, profile.desc);
      profile.desc.hidden = !conv.description;
    }

    const messages = el("div", { class: "app__messages" });
    const status = el("div", { class: "app__status" });
    const composeArea = el("div", { class: "app__compose" });
    const section = el(
      "section",
      { class: "app__thread", role: "region", "aria-labelledby": titleId, hidden: plain ? null : true },
      header,
      profile ? profile.el : null,
      messages,
      status,
      composeArea,
    );

    const parts = { heading, avatar, info, profile };

    function announceIf(opts, who, content) {
      if (opts && opts.announce) announce(`${who}: ${textOf(content)}`);
    }

    const thread = {
      el: section,
      messages,
      status,
      parts,

      // Message from the contact.
      incoming(content, opts = {}) {
        const q = isQuestion(content) ? content : null;
        const from = opts.from || (q ? senderOf(q.brand_name) : conv.name);
        const domain = opts.domain ?? (q ? q.official_domain : null);
        let node;
        if (plain) {
          node = q
            ? el("article", { class: "qcard" }, messageView(q))
            : el("div", { class: "qcard" }, domainLine(domain), el("p", { class: opts.strong ? "message strong" : "message" }, content));
        } else if (mail) {
          let subject = opts.subject ?? null;
          let body = content;
          if (q) {
            const split = subjectOf(q.message_text);
            if (subject === null) subject = split.subject;
            body = split.body;
          }
          const fromText = opts.address ? `${from} <${opts.address}>` : from;
          node = el(
            "article",
            { class: "mail" },
            el(
              "dl",
              {},
              el("dt", {}, t("msg.from")),
              el("dd", {}, fromText),
              el("dt", {}, t("msg.to")),
              el("dd", {}, t("msg.to_you")),
              el("dt", {}, t("msg.subject")),
              el("dd", {}, subject || conv.subject || t("msg.no_subject")),
            ),
            domainLine(domain),
            el("div", { class: "mail__body" }, opts.strong ? el("strong", {}, body) : body),
          );
        } else {
          node = el(
            "div",
            { class: ["bubble", "bubble--in", opts.strong && "bubble--strong"] },
            messageBody(content, domain),
          );
        }
        messages.appendChild(node);
        announceIf(opts, from, content);
        return node;
      },

      // Message from the learner: right bubble, or a quoted reply from "You".
      outgoing(content) {
        let node;
        if (mail) {
          node = el("blockquote", { class: "mail__reply" }, el("p", {}, el("strong", {}, t("msg.you"))), el("div", {}, content));
        } else if (plain) {
          node = el("p", { class: "qcard__answer" }, t("option.your_answer_line", { text: textOf(content) }));
        } else {
          node = el("div", { class: ["bubble", "bubble--out"] }, content);
        }
        messages.appendChild(node);
        return node;
      },

      // Reply from the contact (bubble, or a Mail reply block).
      note(content, opts = {}) {
        let node;
        if (mail) {
          node = el("blockquote", { class: "mail__reply" }, el("p", {}, el("strong", {}, conv.name)), el("div", {}, content));
        } else if (plain) {
          node = el("div", { class: "qcard__note" }, content);
        } else {
          node = el("div", { class: ["bubble", "bubble--in"] }, content);
        }
        messages.appendChild(node);
        announceIf(opts, conv.name, content);
        return node;
      },

      // Replace the Compose_Area content (null empties it).
      compose(node) {
        clear(composeArea);
        if (node) composeArea.appendChild(node);
        return composeArea;
      },

      clear() {
        clear(messages);
        clear(status);
        clear(composeArea);
      },
    };
    return thread;
  }

  function makeButton(conv) {
    const avatar = el("span", { class: "app__avatar", "aria-hidden": "true" }, conv.avatar);
    const nameEl = el("span", { class: "app__name" }, conv.name);
    const subjectEl = mail ? el("span", { class: "app__subject" }, conv.subject || "") : null;
    const previewEl = el("span", { class: "app__preview" }, conv.preview || "");
    const badge = el("span", { class: "app__badge", "aria-hidden": "true" });
    const dot = mail ? el("span", { class: "app__dot", "aria-hidden": "true", hidden: true }) : null;
    const hiddenText = el("span", { class: "visually-hidden" });
    const button = el(
      "button",
      { type: "button", class: "app__conv", id: `${prefix}-${conv.domId}-conv`, on: { click: () => shell.open(conv.id, { focus: true }) } },
      avatar,
      nameEl,
      subjectEl,
      previewEl,
      badge,
      dot,
      hiddenText,
    );
    Object.assign(conv, { button, nameEl, subjectEl, previewEl, badge, dot: dot || { hidden: true }, hiddenText, avatarEl: avatar });
    conv.li = el("li", {}, button);
    return conv.li;
  }

  // Narrow_Layout back button: show the list, focus the open conversation's button.
  function back() {
    root.setAttribute("data-view", "list");
    const conv = openId !== null ? convs.get(openId) : null;
    if (conv && conv.button) conv.button.focus();
  }

  const shell = {
    root,
    kind: appKindName,

    addConversation({ id, name, avatar, description, preview, subject, unread = 0 } = {}) {
      const key = String(id);
      if (convs.has(key)) throw new Error(`createShell: duplicate conversation "${key}"`);
      const displayName = String(name ?? "").trim() || t("msg.unknown_sender");
      const conv = {
        id: key,
        domId: key.replace(/[^A-Za-z0-9_-]/g, "_"),
        name: displayName,
        avatar: avatar || initialOf(displayName),
        description: description || "",
        preview: preview || "",
        subject: subject || "",
        state: { unread: Math.max(0, Number(unread) || 0), answered: null },
      };
      if (!plain) list.appendChild(makeButton(conv));
      conv.thread = makeThread(conv);
      pane.appendChild(conv.thread.el);
      convs.set(key, conv);
      paintButton(conv);
      return conv.thread;
    },

    open(id, { focus = false } = {}) {
      const conv = get(id);
      openId = conv.id;
      for (const other of convs.values()) {
        if (!plain) other.thread.el.hidden = other !== conv;
        if (other.button) {
          if (other === conv) other.button.setAttribute("aria-current", "true");
          else other.button.removeAttribute("aria-current");
        }
      }
      conv.state.unread = 0;
      paintButton(conv);
      if (!plain) root.setAttribute("data-view", "thread");
      if (focus) conv.thread.parts.heading.focus();
      return conv.thread;
    },

    // Update unread count, answered state ("correct" | "incorrect" | null),
    // preview, and (for placeholders) name, subject or description.
    setState(id, { unread, answered, preview, name, subject, description } = {}) {
      const conv = get(id);
      if (unread !== undefined) conv.state.unread = Math.max(0, Number(unread) || 0);
      if (answered !== undefined) conv.state.answered = answered === "correct" || answered === "incorrect" ? answered : null;
      if (preview !== undefined) {
        conv.preview = preview || "";
        setText(conv.previewEl, conv.preview);
      }
      if (subject !== undefined) {
        conv.subject = subject || "";
        setText(conv.subjectEl, conv.subject);
      }
      if (name !== undefined) {
        conv.name = String(name ?? "").trim() || t("msg.unknown_sender");
        conv.avatar = initialOf(conv.name);
        const { heading, avatar, info, profile } = conv.thread.parts;
        setText(conv.nameEl, conv.name);
        setText(conv.avatarEl, conv.avatar);
        setText(heading, conv.name);
        setText(avatar, conv.avatar);
        setText(info, `@${handleOf(conv.name)}`);
        if (profile) {
          setText(profile.avatar, conv.avatar);
          clear(profile.name).appendChild(el("strong", {}, conv.name));
          setText(profile.handle, `@${handleOf(conv.name)}`);
        }
      }
      if (description !== undefined) {
        conv.description = description || "";
        const { profile } = conv.thread.parts;
        if (profile) {
          setText(profile.desc, conv.description);
          profile.desc.hidden = !conv.description;
        }
      }
      paintButton(conv);
    },

    remove(id) {
      const conv = get(id);
      if (conv.li) conv.li.remove();
      conv.thread.el.remove();
      convs.delete(conv.id);
      if (openId === conv.id) {
        openId = null;
        if (!plain) root.setAttribute("data-view", "list");
      }
    },

    thread(id) {
      return get(id).thread;
    },
  };
  return shell;
}
