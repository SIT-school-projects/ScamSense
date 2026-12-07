// Generate-live page logic. Pure logic: no DOM access, so Node can import it.

export const NOT_RUN_TEXT = "Not run";

// Maps panel keys to the pipeline stage names in the trace.
const PANEL_STAGES = Object.freeze({
  question: "generate",
  validation: "validate",
  checker: "check",
});

// Builds the POST /api/admin/generate body. "random" maps to null.
export function buildGenerateRequest({ category, difficulty, save } = {}) {
  return {
    category: category === "random" ? null : category,
    difficulty: difficulty === "random" ? null : difficulty,
    save: Boolean(save),
  };
}

function findStage(stages, name) {
  if (!Array.isArray(stages)) return undefined;
  return stages.find((s) => s && typeof s === "object" && s.name === name);
}

function stagePanel(stage) {
  if (stage && stage.status === "ok") return { state: "ok" };
  if (stage && stage.status === "failed") {
    const error = stage.error;
    return { state: "failed", text: error === undefined || error === null ? "" : String(error) };
  }
  // "skipped", a missing stage or an unknown status all count as not run.
  return { state: "skipped", text: NOT_RUN_TEXT };
}

// Returns the display state of the four pipeline panels.
export function panelStates(trace) {
  const stages = trace && typeof trace === "object" ? trace.stages : undefined;
  const result = { recipe: { state: "ok" } };
  for (const [panel, stageName] of Object.entries(PANEL_STAGES)) {
    result[panel] = stagePanel(findStage(stages, stageName));
  }
  return result;
}
