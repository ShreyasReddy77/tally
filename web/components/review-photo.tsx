"use client";

import { type CSSProperties, useEffect, useRef, useState } from "react";
import { type FieldBox, imageUrl } from "@/lib/api";
import { focusPart } from "@/lib/focus";
import { type Size, zoomOn } from "@/lib/review";
import { Icon } from "./icon";

type Props = {
  receiptId: string;
  /** Drawn on the photo: one box per lit field that has one. */
  boxes: FieldBox[];
  /** The box of the field the visitor is in: the photo zooms to it. Null shows the whole photo. */
  active: FieldBox | null;
};

const WHOLE = { scale: 1, x: 0, y: 0 };

/** The receipt photo beside the form, with the doubtful fields outlined where they are printed. */
export function ReviewPhoto({ receiptId, boxes, active }: Props) {
  const pane = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState<Size | null>(null);
  const [photo, setPhoto] = useState<Size | "coming" | "failed">("coming");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!pane.current) return;
    const resized = new ResizeObserver(([entry]) => entry && setRoom(entry.contentRect));
    resized.observe(pane.current);
    return () => resized.disconnect();
  }, []);

  const size = typeof photo === "object" && room ? photo : null;
  const fit = size && room ? Math.min(room.width / size.width, room.height / size.height) : 0;
  const { scale, x, y } = active && size && room ? zoomOn(active, size, room) : WHOLE;
  const drawn = active && !boxes.includes(active) ? [...boxes, active] : boxes;

  return (
    <div ref={pane} className="photo-pane">
      {photo === "failed" ? (
        <div role="status" className="grid justify-items-center gap-3 px-5 text-center">
          <p>The photo did not load. You can still check the sums.</p>
          <button
            type="button"
            className="pill pill-line"
            onClick={({ currentTarget }) => {
              const page = currentTarget.closest("main");
              if (page) focusPart(page); // the button goes away
              setPhoto("coming");
              setAttempt(attempt + 1);
            }}
          >
            Try again
          </button>
        </div>
      ) : (
        <div
          className="photo-zoom"
          data-shown={size !== null}
          data-zoomed={active !== null}
          style={
            {
              width: size ? size.width * fit : undefined,
              height: size ? size.height * fit : undefined,
              transform: `translate(${x}px, ${y}px) scale(${scale})`,
              "--zoom": scale,
            } as CSSProperties
          }
        >
          <img
            key={attempt}
            src={imageUrl(receiptId)}
            alt={`Receipt ${receiptId}`}
            className="size-full"
            onLoad={({ currentTarget: { naturalWidth: width, naturalHeight: height } }) => setPhoto({ width, height })}
            onError={() => setPhoto("failed")}
          />
          {drawn.map((box) => (
            <span
              key={`${box.field} ${box.item}`}
              aria-hidden="true"
              className="photo-box"
              data-active={box === active}
              style={{
                left: `${box.left * 100}%`,
                top: `${box.top * 100}%`,
                width: `${box.width * 100}%`,
                height: `${box.height * 100}%`,
              }}
            />
          ))}
        </div>
      )}
      {photo !== "failed" && (
        // In a new tab, so that the edits stay.
        <a
          href={imageUrl(receiptId)}
          target="_blank"
          rel="noreferrer"
          data-zoomed={active !== null}
          // On a phone it would cover the amounts around the box. Not hidden, so Shift+Tab still comes to it.
          className="pill pill-line absolute right-3 bottom-3 bg-page/85 max-md:w-11 max-md:px-0 max-md:data-[zoomed=true]:pointer-events-none max-md:data-[zoomed=true]:opacity-0"
        >
          <Icon name="expand" />
          <span className="max-md:sr-only">Open photo</span>
        </a>
      )}
    </div>
  );
}
