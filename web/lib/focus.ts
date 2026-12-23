/**
 * Move the focus to a part of the page, so that the next Tab goes on from there. It can take the focus only while it has it:
 * else a click on its words would send the next Tab back to its top.
 */
export function focusPart(part: HTMLElement) {
  part.tabIndex = -1;
  part.addEventListener("blur", () => part.removeAttribute("tabindex"), { once: true });
  part.focus({ preventScroll: true });
}
