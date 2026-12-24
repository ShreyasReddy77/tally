import { type MouseEvent, useRef } from "react";

const DOUBLE_TAP_MS = 500; // the longest a second tap comes after the first

/**
 * Keeps the second tap of a double tap off a button that has just taken the place of the one that was pressed. Call
 * `buttonsMoved` whenever a press puts other buttons there, and give `dropSecondTap` to the part around them as `onClickCapture`.
 */
export function useSecondTapGuard() {
  const movedAt = useRef(Number.NEGATIVE_INFINITY);
  return {
    buttonsMoved: () => {
      movedAt.current = performance.now();
    },
    dropSecondTap: (event: MouseEvent) => {
      if (event.timeStamp - movedAt.current > DOUBLE_TAP_MS) return;
      event.preventDefault();
      event.stopPropagation();
    },
  };
}
