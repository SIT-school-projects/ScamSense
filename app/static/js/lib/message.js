// Message text helpers. Pure logic: no DOM access, so Node can import it.

// "Subject: X" on the first line -> {subject: "X", body: rest}; otherwise {subject: null, body: text}.
// Accepts null, undefined and non-strings (coerced with String()).
export function subjectOf(text) {
  const s = String(text ?? "");
  const nl = s.indexOf("\n");
  const first = nl < 0 ? s : s.slice(0, nl);
  const m = /^\s*subject:\s*(.*\S)\s*$/i.exec(first);
  if (!m) return { subject: null, body: s };
  return { subject: m[1], body: nl < 0 ? "" : s.slice(nl + 1).replace(/^[^\S\n]*\n/, "") };
}
