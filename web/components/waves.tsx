"use client";

import { type RefObject, useEffect, useRef } from "react";
import { prefersStill, whileVisible } from "@/lib/gl";
import { createWaves, type Mood } from "@/lib/waves";

type Props = {
  mood: Mood;
  /** The light runs from the photo into the pill, once, when the mood turns to "reading". */
  photo: RefObject<HTMLElement | null>;
  pill: RefObject<HTMLElement | null>;
};

/** The glowing waves along the foot of the box they stand in. With reduced motion they are a low swell that stands still. */
export function Waves({ mood, photo, pill }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const now = useRef(mood);
  useEffect(() => {
    now.current = mood;
  }, [mood]);

  useEffect(() => {
    const element = canvas.current;
    const box = element?.closest("section");
    if (!element || !box) return;
    const waves = createWaves(element);
    if (prefersStill()) {
      const redraw = new ResizeObserver(() => waves.draw({ mood: "idle", pointer: null, photo: null, pill: null }, 0));
      redraw.observe(element);
      return () => redraw.disconnect();
    }

    let pointer: { x: number; y: number } | null = null;
    const leaving = new AbortController();
    const { signal } = leaving;
    const follow = (event: MouseEvent) => {
      const frame = box.getBoundingClientRect();
      pointer = { x: event.clientX - frame.x, y: event.clientY - frame.y };
    };
    const forget = () => {
      pointer = null;
    };
    box.addEventListener("pointermove", (event) => event.pointerType === "mouse" && follow(event), { signal });
    box.addEventListener("pointerleave", forget, { signal });
    window.addEventListener("dragover", follow, { signal }); // a file may be dropped beside the box too
    window.addEventListener("drop", forget, { signal });

    const inBox = (part: HTMLElement | null) => {
      const place = part?.getBoundingClientRect();
      const frame = box.getBoundingClientRect();
      return place ? new DOMRect(place.x - frame.x, place.y - frame.y, place.width, place.height) : null;
    };
    const stop = whileVisible(element, (_, elapsed) =>
      waves.draw({ mood: now.current, pointer, photo: inBox(photo.current), pill: inBox(pill.current) }, elapsed),
    );
    return () => {
      stop();
      leaving.abort();
    };
  }, [photo, pill]);

  return (
    <div aria-hidden="true" className="drop-waves">
      <canvas ref={canvas} className="size-full" />
    </div>
  );
}
