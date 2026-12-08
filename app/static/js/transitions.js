// Loaded in <head> (not deferred) so it runs before the first paint, when the
// cross-page view transition starts. On back/forward navigations it adds the
// "back" transition type, so style.css slides the page the other way.
// Browsers without View Transitions or the Navigation API ignore it.
window.addEventListener("pagereveal", (event) => {
  const transition = event.viewTransition;
  const activation = window.navigation && window.navigation.activation;
  if (!transition || !activation || !activation.from || !activation.entry) return;
  if (activation.navigationType !== "traverse") return;
  if (activation.from.index >= 0 && activation.entry.index < activation.from.index) {
    transition.types.add("back");
  }
});
