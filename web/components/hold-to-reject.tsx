"use client";

import { type CSSProperties, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { buttonsMoved } from "@/lib/second-tap";

const HOLD_MS = 1200;

type Props = { onReject: () => void; onAsk: (isAsking: boolean) => void; isAsking: boolean };

/**
 * Reject by holding the button down until it is full. Let go early, or press it by keyboard, and it asks first. The parent
 * keeps `isAsking`, since the question takes the place of the other buttons too.
 */
export function HoldToReject({ onReject, onAsk, isAsking }: Props) {
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const [isHeld, setIsHeld] = useState(false);
  const hold = useRef<HTMLButtonElement>(null);
  const confirm = useRef<HTMLButtonElement>(null);

  useEffect(() => () => clearTimeout(timer.current), []);

  /** The finger is still down on a full button. The click that comes when it lets go must not press what stands there by then. */
  function dropLastClick() {
    const released = new AbortController();
    const onRelease = () => {
      released.abort();
      buttonsMoved();
    };
    for (const end of ["pointerup", "pointercancel"])
      window.addEventListener(end, onRelease, { capture: true, signal: released.signal });
  }

  function letGo() {
    clearTimeout(timer.current);
    setIsHeld(false);
  }

  function ask(next: boolean) {
    flushSync(() => onAsk(next));
    (next ? confirm : hold).current?.focus();
  }

  if (isAsking)
    return (
      <fieldset
        aria-labelledby="reject-question"
        className="flex w-full flex-wrap items-center justify-between gap-x-2 gap-y-3 pl-1"
        onKeyDown={(event) => event.key === "Escape" && ask(false)}
      >
        <p id="reject-question" className="text-balance">
          <strong className="font-medium">Reject this receipt?</strong> It leaves your queue.
        </p>
        <div className="flex gap-2">
          <button type="button" className="pill pill-line" onClick={() => ask(false)}>
            Cancel
          </button>
          <button ref={confirm} type="button" className="pill pill-solid" onClick={onReject}>
            Reject
          </button>
        </div>
      </fieldset>
    );

  return (
    <button
      ref={hold}
      type="button"
      data-hold
      className="pill pill-line pill-hold"
      data-held={isHeld}
      style={{ "--hold": `${HOLD_MS}ms` } as CSSProperties}
      onPointerDown={(event) => {
        if (event.button !== 0) return;
        clearTimeout(timer.current); // a second finger: one timer runs, and letting go of either stops it
        setIsHeld(true);
        timer.current = setTimeout(() => {
          setIsHeld(false);
          dropLastClick();
          onReject();
        }, HOLD_MS);
      }}
      onPointerUp={letGo}
      onPointerLeave={letGo}
      onPointerCancel={letGo}
      onContextMenu={(event) => event.preventDefault()} // a long press on a phone
      onClick={() => ask(true)}
    >
      Hold to reject
      <span aria-hidden="true">Hold to reject</span>
    </button>
  );
}
