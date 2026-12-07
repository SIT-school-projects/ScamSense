// Pure test-page state helpers. No DOM access, so Node can import this module.
// `answers` is a Map<questionId, optionIndex>.

/** Number of questions whose id has an answer in the map. */
export function answeredCount(questions, answers) {
  let count = 0;
  for (const q of questions) {
    if (answers.has(q.id)) count += 1;
  }
  return count;
}

/** True when there is at least one question and every question is answered. */
export function canSubmit(questions, answers) {
  return questions.length > 0 && answeredCount(questions, answers) === questions.length;
}

/** Option indexes in the order the questions were served. */
export function buildAnswers(questions, answers) {
  return questions.map((q) => answers.get(q.id));
}
