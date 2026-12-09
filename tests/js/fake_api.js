// A fake ScamSense JSON API for page smoke tests. Shapes follow spec.md section 7 (the backend
// in app/routes is the source of truth). Two variants: "done" (everything finished, plenty of
// data) and "fresh" (nothing done, empty lists, optional fields missing).
import { readFileSync } from "node:fs";

export const CATEGORIES = ["sms", "social_media", "email", "phone"];

const QUESTION_TEXT = [
  "QuickBox: We could not deliver your parcel. Pay a $2.00 fee within 6 hours: quickbox-delivery.example/confirm",
  "Harbor Bank: your card was used abroad. Call us on the number on the back of your card.",
  "Hi, I am Aisha from Lumen Telecom. Your plan renews on 1 Jan. No action needed.",
  "URGENT: your account will close today. Click harbor-bank-login.example now.",
  "Your Lumen Telecom bill for December is ready in the app.",
];

function trainingFor(lang, category) {
  const base = lang === "en" ? "training" : `training/${lang}`;
  const file = new URL(`../../app/content/${base}/${category}.json`, import.meta.url);
  const data = JSON.parse(readFileSync(file, "utf8"));
  if (data.mini_question) {
    // The API withholds the answer until the learner answers.
    delete data.mini_question.correct_index;
    delete data.mini_question.explanation;
  }
  return { completed: false, ...data };
}

export function progressOf(variant) {
  const done = variant !== "fresh";
  return {
    categories: CATEGORIES.map((category, i) => ({
      category,
      training_done: done || i === 0,
      unlocked: done || i === 0,
      best_score: done ? (category === "phone" ? 1 : 4) : null,
      total: category === "phone" ? 1 : 5,
      passed: done,
      attempts: done ? 2 : 0,
    })),
    all_passed: done,
  };
}

const CERT = { cert_code: "SS-2026-AB12CD34", issued_at: "2026-12-08T10:00:00+00:00",
  expires_at: "2027-12-08T10:00:00+00:00", categories: ["sms", "social_media", "email", "phone"] };

function question(n) {
  return { n, id: 40 + n, brand_name: "QuickBox", official_domain: "quickbox.example",
    message_text: QUESTION_TEXT[n % QUESTION_TEXT.length],
    options: ["Scam: lookalike link", "Legitimate: matches the domain", "Scam: asks for a PIN", "Legitimate: no link"] };
}

function review(variant) {
  return [0, 1, 2, 3, 4].map((n) => ({
    ...question(n), chosen: 2, correct_index: variant === "done" || n < 1 ? 2 : 0,
    correct: variant === "done" || n < 1,
    red_flags: n % 2 ? [] : ["lookalike domain", "urgent deadline"],
    explanation: "Check the link, not just the name.",
  }));
}

function json(status, body) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

// createApi({lang, variant}) -> {fetch, calls, inflight()}. Unknown routes answer 404 and are recorded in `missing`.
// Links and phone numbers in the /api/check reply: every verdict, plus a reported_official link.
export const CHECK_LINKS = [
  { display: "hxxps://dbs-sg-secure[.]com/login", host: "dbs-sg-secure.com", registered_domain: "dbs-sg-secure.com", verdict: "danger",
    findings: [{ code: "lookalike", param: "dbs.com.sg" }, { code: "no_https", param: null }] },
  { display: "hxxps://scam-site[.]example/pay", host: "scam-site.example", registered_domain: "scam-site.example", verdict: "danger",
    findings: [{ code: "reported_official", param: "https://www.scamalert.sg/fraud-alert/example" }] },
  { display: "hxxp://bit[.]ly/abc123", host: "bit.ly", registered_domain: "bit.ly", verdict: "warning",
    findings: [{ code: "shortener", param: null }, { code: "message_brand_mismatch", param: "SingPost" }] },
  { display: "hxxps://www[.]singpass[.]gov[.]sg", host: "www.singpass.gov.sg", registered_domain: "singpass.gov.sg", verdict: "info",
    findings: [{ code: "gov_sg", param: null }, { code: "known_brand", param: "Singpass" }] },
  { display: "hxxps://example[.]org/page", host: "example.org", registered_domain: "example.org", verdict: "unknown", findings: [] },
];
export const CHECK_PHONES = [
  { display: "+65 \u2022\u2022\u2022\u2022 1234", verdict: "info", findings: [{ code: "sg_mobile", param: null }] },
  { display: "+44 \u2022\u2022\u2022\u2022 5678", verdict: "warning", findings: [{ code: "overseas", param: "44" }] },
  { display: "+65 \u2022\u2022\u2022\u2022 0000", verdict: "unknown", findings: [] },
];
export function createApi({ lang = "en", variant = "done" } = {}) {
  const done = variant !== "fresh";
  const calls = [];
  const missing = [];
  let inflight = 0;
  let sayCount = 0;

  function route(method, path, body) {
    let m;
    if (method === "GET" && path === "/api/me") {
      return json(200, { user: { id: 1, name: "Lee Tan", email: "lee@example.com", role: "learner",
        org: done ? { name: "SIT", code: "SIT-2026" } : null },
      progress: progressOf(variant), certificate: variant === "done" ? CERT : null });
    }
    if (method === "GET" && path === "/api/progress") return json(200, progressOf(variant));
    if (method === "POST" && path === "/api/login") return json(200, { id: 1, name: "Lee", role: "learner" });
    if (method === "POST" && path === "/api/register") return json(200, { id: 1, name: "Lee", role: "learner" });
    if (method === "POST" && path === "/api/logout") return json(200, { ok: true });
    if (method === "POST" && path === "/api/org/register") return json(200, { org_name: "SIT", org_code: "SIT-2026", admin_id: 1 });
    if (method === "GET" && (m = /^\/api\/training\/([\w-]+)$/.exec(path))) {
      return json(200, { ...trainingFor(lang, m[1]), completed: done });
    }
    if (method === "POST" && /^\/api\/training\/[\w-]+\/answer$/.test(path)) {
      return json(200, { correct: true, explanation: "Check the link, not just the name." });
    }
    if (method === "POST" && /^\/api\/tests\/[\w-]+\/start$/.test(path)) return json(200, { attempt_id: 123, category: "sms", total: 5 });
    if (method === "GET" && /^\/api\/tests\/\d+\/status$/.test(path)) return json(200, { total: 5, ready: 5, all_ready: true });
    if (method === "GET" && (m = /^\/api\/tests\/\d+\/questions\/(\d)$/.exec(path))) return json(200, question(Number(m[1])));
    if (method === "POST" && /^\/api\/tests\/\d+\/answer$/.test(path)) {
      const n = body.n;
      return json(200, { n, id: 40 + n, chosen: body.choice, correct_index: 2, correct: body.choice === 2,
        red_flags: ["lookalike domain"], explanation: "Check the link.", finished: n === 4,
        score: n === 4 ? 4 : null, passed: n === 4 ? true : null });
    }
    if (method === "GET" && /^\/api\/tests\/\d+\/result$/.test(path)) {
      return json(200, { attempt_id: 123, category: "sms", score: done ? 5 : 1, total: 5, passed: done, pass_mark: 4, review: review(variant) });
    }
    if (method === "POST" && path === "/api/calls/start") {
      return json(200, { attempt_id: 130, caller_id: "Harbor Bank", line: "Hello, this is Harbor Bank.", ended: false, turns_left: 2 });
    }
    if (method === "POST" && /^\/api\/calls\/\d+\/say$/.test(path)) {
      sayCount += 1;
      const left = Math.max(0, 2 - sayCount);
      return json(200, { heard: body.text, numbers_hidden: done, line: "Please read me the code.", ended: left === 0, turns_left: left });
    }
    if (method === "POST" && /^\/api\/calls\/\d+\/verdict$/.test(path)) {
      return json(200, { attempt_id: 130, passed: done, your_verdict: body.verdict, caller_was: "scam", caller_id: "Harbor Bank",
        summary: "Well done.", gave_details: !done, what_they_gave: done ? [] : ["one-time code"],
        red_flags: ["asked for a code"], good_moves: done ? ["hung up"] : [], tip: "Call the bank on the number on your card." });
    }
    if (method === "POST" && /^\/api\/questions\/\d+\/report$/.test(path)) return json(200, { ok: true });
    if (method === "POST" && path === "/api/certificates/issue") return json(200, CERT);
    if (method === "GET" && path === "/api/advisories") {
      return json(200, { advisories: done ? [{ title: "Parcel fee texts", scam_type: "parcel", summary: "Fake courier texts.",
        red_flags: ["fee"], what_to_do: "Do not click.", category: "sms", source_url: "https://www.police.gov.sg/x",
        published_date: "2026-12-05", lang }] : [], updated_at: done ? "2026-12-08T10:00:00+00:00" : null });
    }
    if (method === "POST" && path === "/api/check") {
      return json(200, done
        ? { verdict: "scam", signs: ["lookalike link"], what_to_do: ["Do not click"], read_text: "Pay a fee now",
          lesson: "sms", advisory: { title: "Parcel fee texts", summary: "Fake courier texts.", source_url: "https://www.police.gov.sg/x", lang },
          links: CHECK_LINKS, phones: CHECK_PHONES }
        : { verdict: "unsure", signs: [], what_to_do: [] });
    }
    if (method === "GET" && path === "/api/admin/summary") {
      return json(200, done
        ? { org: "SIT", org_code: "SIT-2026", learners: 12, certified: 3, average_score: 0.82, weakest_category: "email",
          categories: CATEGORIES.map((category) => ({ category, training_completed: 10, learners_passed: 8, attempts: 15, pass_rate: 0.75 })),
          red_flags: [{ flag: "lookalike domain", seen: 20, missed: 8, miss_rate: 0.4 }] }
        : { org: null, org_code: null, learners: 0, certified: 0, average_score: null, weakest_category: null,
          categories: CATEGORIES.map((category) => ({ category, training_completed: 0, learners_passed: 0, attempts: 0, pass_rate: null })),
          red_flags: [] });
    }
    if (method === "GET" && path === "/api/admin/learners") {
      return json(200, { learners: done ? [1, 2, 3].map((id) => ({ id, name: `Learner ${id}`, email: `l${id}@example.com`,
        org: id === 3 ? null : "SIT", attempts: id, categories: progressOf(id === 1 ? "done" : "fresh").categories,
        all_passed: id === 1, has_certificate: id === 1, certificates_earned: id === 1 ? 1 : 0,
        last_active: id === 3 ? null : "2026-12-08T10:15:00+00:00" })) : [] });
    }
    if (method === "POST" && path === "/api/admin/generate") {
      return json(200, done
        ? { mock: false, recipe: { category: "sms", kind: "scam", scam_subtype: "parcel_fee", difficulty: "medium",
          brand_name: "QuickBox", official_domain: "quickbox.example", red_flags: ["lookalike domain"] },
        question: { category: "sms", kind: "scam", difficulty: "medium", brand_name: "QuickBox", official_domain: "quickbox.example",
          message_text: QUESTION_TEXT[0], options: question(0).options, correct_index: 0, red_flags: ["lookalike domain"],
          explanation: "The link does not match." },
        validation: { passed: true, errors: [] },
        checker: { model: "m", best_index: 0, ambiguous: false, none_correct: false, reason: "ok", agrees: true },
        generator_model: "m", approved: true, saved_question_id: null }
        : { mock: true, recipe: { category: "sms", kind: "scam", scam_subtype: "parcel_fee", difficulty: "easy",
          brand_name: "QuickBox", official_domain: "quickbox.example", red_flags: [] },
        question: null, validation: null, checker: null, generator_model: null, approved: false, saved_question_id: null });
    }
    return null;
  }

  async function fakeFetch(url, init = {}) {
    inflight += 1;
    try {
      await Promise.resolve();
      const method = (init.method || "GET").toUpperCase();
      const path = String(url).split("?")[0];
      let body;
      if (typeof init.body === "string") { try { body = JSON.parse(init.body); } catch { body = init.body; } }
      calls.push({ method, path, body });
      if (variant === "down" && path.startsWith("/api/")) return json(503, { detail: "Service unavailable. Try again." });
      const response = route(method, path, body);
      if (response) return response;
      missing.push(`${method} ${path}`);
      return json(404, { detail: "not found" });
    } finally {
      inflight -= 1;
    }
  }

  return { fetch: fakeFetch, calls, missing, inflight: () => inflight };
}
