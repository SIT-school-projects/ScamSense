// Generate-live page logic. Pure logic: no DOM access, so Node can import it.
// Trace shape follows app/ai/pipeline.py (spec.md section 7, "Generate live").

export const NOT_RUN_TEXT = "Not run";

// Builds the POST /api/admin/generate body. "random" maps to null.
export function buildGenerateRequest({ category, difficulty, save } = {}) {
  return {
    category: category === "random" ? null : category,
    difficulty: difficulty === "random" ? null : difficulty,
    save: Boolean(save),
  };
}

const skipped = () => ({ state: "skipped", text: NOT_RUN_TEXT });

// Returns the display state of the four pipeline panels. The trace has no
// per-stage list, so each panel's state comes from its own section:
// a missing section was not run; validation fails when `passed` is false.
export function panelStates(trace) {
  const t = trace && typeof trace === "object" ? trace : {};
  const result = { recipe: t.recipe ? { state: "ok" } : skipped() };

  result.question = t.question ? { state: "ok" } : skipped();

  const v = t.validation;
  if (!v || typeof v !== "object") result.validation = skipped();
  else if (v.passed === false) {
    const errors = Array.isArray(v.errors) ? v.errors.map(String) : [];
    result.validation = { state: "failed", text: errors.join("; ") };
  } else result.validation = { state: "ok" };

  const c = t.checker;
  if (!c || typeof c !== "object") result.checker = skipped();
  else if (c.agrees === false || c.ambiguous === true || c.none_correct === true) {
    result.checker = { state: "failed", text: c.reason ? String(c.reason) : "" };
  } else result.checker = { state: "ok" };

  return result;
}

// Final pipeline status shown above the panels.
export function finalStatus(trace) {
  return trace && trace.approved === true ? "approved" : "rejected";
}
