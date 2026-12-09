// Quiz loader text: loops through a few short lines, showing each for
// stepMs and fading between them (loading.css; no fade under reduced motion).
// It is aria-hidden because the page announces the loading state once;
// changing a live region every 1.4 s would flood a screen reader.
// The loop stops by itself once the line is no longer on the page.
// This is not a test timer (spec section 4: "Timer: None"): nothing counts
// down and nothing limits the learner.

import { el } from "./dom.js";

export function loaderSteps(steps, { stepMs = 1400, fadeMs = 250 } = {}) {
  const line = el("p", { class: "quiz-loader__hint", "aria-hidden": "true" }, steps[0]);
  let i = 0;
  const next = () => {
    if (!line.isConnected) return;
    line.classList.add("is-fading");
    setTimeout(() => {
      i = (i + 1) % steps.length;
      line.textContent = steps[i];
      line.classList.remove("is-fading");
      setTimeout(next, stepMs);
    }, fadeMs);
  };
  setTimeout(next, stepMs);
  return line;
}
