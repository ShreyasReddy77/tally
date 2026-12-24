const DOUBLE_TAP_MS = 500; // the longest a second tap comes after the first

/**
 * Keeps the second tap of a double tap off whatever has just taken the place of the button that was pressed. Call it whenever
 * a press puts something else there. It covers the whole window: when the page gets shorter, a link of the footer can move in.
 */
export function buttonsMoved() {
  // A new function each time: the browser would take the same one only once, and the first timer would end it for both.
  const drop = (event: Event) => {
    event.preventDefault();
    event.stopPropagation();
  };
  window.addEventListener("click", drop, { capture: true });
  setTimeout(() => window.removeEventListener("click", drop, { capture: true }), DOUBLE_TAP_MS);
}
