// Pure view logic for page scripts. No DOM access, so Node can import it.

const NO_ATTEMPTS = "No attempts yet";

function entries(progress) {
  return (progress && Array.isArray(progress.categories)) ? progress.categories : [];
}

// Requirements 8.6–8.9
export function dashboardRows(progress) {
  return entries(progress).map((p) => ({
    category: p.category,
    trainingDone: Boolean(p.training_completed),
    locked: !p.training_completed,
    bestScoreText: p.best_score === null || p.best_score === undefined
      ? "Not attempted"
      : `${p.best_score} / 5`,
    passed: Boolean(p.passed),
  }));
}

// Requirements 8.10, 8.11, 12.3
export function certificateState(me) {
  if (me && me.certificate !== null && me.certificate !== undefined) return "held";
  const list = entries(me && me.progress);
  if (list.length > 0 && list.every((p) => p.passed === true)) return "eligible";
  return "incomplete";
}

// Requirement 12.2
export function notPassed(progress) {
  return entries(progress)
    .filter((p) => p.passed === false)
    .map((p) => ({
      category: p.category,
      href: p.training_completed ? `/test/${p.category}` : `/training/${p.category}`,
    }));
}

// Requirements 11.2, 11.4–11.7
export function resultView(result) {
  const passed = Boolean(result.passed);
  const review = Array.isArray(result.review) ? result.review : [];
  return {
    scoreText: `${result.score} / ${result.total}`,
    label: passed ? "PASSED" : "FAILED",
    retake: !passed,
    dashboardLink: passed,
    certificateLink: Boolean(result.all_enabled_passed),
    items: review.map((i) => ({
      correct: Boolean(i.is_correct),
      label: i.is_correct ? "Correct" : "Incorrect",
    })),
  };
}

// Requirements 14.4, 14.5
export function percent(rate) {
  if (rate === null || rate === undefined) return NO_ATTEMPTS;
  return `${Math.round(rate * 100)}%`;
}

// Requirement 14.5
export function orBlank(value, text = NO_ATTEMPTS) {
  return value === null || value === undefined ? text : value;
}
