"use client";

import { useEffect, useRef, useState } from "react";
import { imageUrl, type SampleReceipt } from "@/lib/api";
import { getQuad, onTheme, prefersStill, type Quad, whileVisible } from "@/lib/gl";
import { type Card, GLASS_SHADER, type Lens, onScreen, seenOutline } from "@/lib/glass";
import { money, OUTCOME_LABELS } from "@/lib/reading";
import { cardFonts, paintCard } from "@/lib/sample-card";
import { Icon } from "./icon";
import { ReceiptLink } from "./receipt-link";

const DRIFT = 58; // px a second
const DRAG_STARTS = 6; // px: less is a click
const TOUCH_REST_MS = 2600; // the row waits this long after a finger leaves it
const ATLAS_COLUMNS = 4;
const PHOTOS_AHEAD = "125%"; // of the screen's height: far enough to be painted when the row comes into view

/**
 * The samples as cards behind thick glass. The links are real and lie where the glass shows their cards. With reduced
 * motion or without WebGL the same cards stand in a row that scrolls.
 */
export function SampleRow({ samples }: { samples: SampleReceipt[] }) {
  const root = useRef<HTMLDivElement>(null);
  const pane = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const row = useRef<ReturnType<typeof createRow> | null>(null);
  const [look, setLook] = useState<"painting" | "still" | "glass">("painting");
  const [stopped, setStopped] = useState(false);

  useEffect(() => {
    if (!root.current || !pane.current || !list.current) return;
    const [place, links, glass] = [root.current, list.current, pane.current];
    const leaving = new AbortController();
    const { signal } = leaving;
    (async () => {
      const [quad] = await Promise.all([
        prefersStill() ? null : getQuad("glass", GLASS_SHADER),
        comesNear(place, signal),
      ]);
      if (signal.aborted) return;
      if (quad) glass.append(quad.canvas);
      quad?.canvas.addEventListener("webglcontextlost", () => setLook("still"), { signal });
      const created = createRow(place, links, quad, samples);
      row.current = created;
      if (await created.painted) setLook(quad ? "glass" : "still");
    })();
    return () => {
      leaving.abort();
      row.current?.destroy();
      row.current = null;
    };
  }, [samples]);

  function step(by: 1 | -1) {
    if (look === "glass") {
      setStopped(true);
      row.current?.step(by);
    } else {
      const card = list.current?.firstElementChild;
      list.current?.scrollBy({ left: by * (card?.clientWidth ?? 0), behavior: prefersStill() ? "instant" : "smooth" });
    }
  }

  return (
    <div className="appear">
      <div ref={root} data-look={look} className="glass-row">
        <div ref={pane} aria-hidden="true" className="glass-pane" />
        <ul ref={list}>
          {samples.map((sample, index) => (
            <li key={sample.receipt_id}>
              <ReceiptLink
                receiptId={sample.receipt_id}
                className="sample-card"
                draggable={false}
                onFocus={(event) => event.target.matches(":focus-visible") && row.current?.center(index)}
                onBlur={() => row.current?.release()}
              >
                <canvas />
                <span className="glass-link" />
                <span className="sr-only">
                  {`Receipt ${sample.receipt_id}, ${OUTCOME_LABELS[sample.outcome]}, total ${money(sample.fields.total)}, lowest confidence ${sample.score.toFixed(2)}`}
                </span>
              </ReceiptLink>
            </li>
          ))}
        </ul>
      </div>
      <div className="relative z-10 mx-auto mt-7 flex w-fit gap-2.5">
        <button type="button" className="round" aria-label="Previous sample" onClick={() => step(-1)}>
          <Icon name="back" />
        </button>
        {look === "glass" && (
          <button
            type="button"
            className="round"
            aria-label={stopped ? "Let the samples drift" : "Stop the samples drifting"}
            onClick={() => {
              setStopped(!stopped);
              row.current?.stop(!stopped);
            }}
          >
            <Icon name={stopped ? "play" : "pause"} />
          </button>
        )}
        <button type="button" className="round" aria-label="Next sample" onClick={() => step(1)}>
          <Icon name="forward" />
        </button>
      </div>
    </div>
  );
}

/** Wait until `element` is less than `PHOTOS_AHEAD` below the screen: a visitor who stays at the top loads no photos. */
function comesNear(element: Element, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    // The last entry is where the element is now: a page that moves by itself can send an older one before it.
    const observer = new IntersectionObserver((entries) => entries.at(-1)?.isIntersecting && done(), {
      rootMargin: `0px 0px ${PHOTOS_AHEAD}`,
    });
    const done = () => {
      observer.disconnect();
      resolve();
    };
    signal.addEventListener("abort", done);
    observer.observe(element);
  });
}

/** Everything that moves in the row: its drift, the hand that drags it, the links that follow their cards. */
function createRow(root: HTMLElement, list: HTMLUListElement, quad: Quad | null, samples: SampleReceipt[]) {
  const cards = [...list.children] as HTMLElement[];
  const pictures = cards.map((card) => card.querySelector("canvas") as HTMLCanvasElement);
  const links = cards.map((card) => card.querySelector(".glass-link") as HTMLElement);
  const listeners = new AbortController();
  const { signal } = listeners;
  let photos: HTMLImageElement[] = [];
  let size: Card & { pitch: number; lens: Lens } = { width: 0, height: 0, pitch: 1, lens: { half: 1, flat: 0 } };

  let offset = 0; // px the row has moved; card 0 is in the middle at 0
  let speed = 0;
  let target: number | null = null;
  let stopped = false;
  let hovered = false;
  let restUntil = 0;
  let hand: { id: number; x: number; at: number; far: number } | null = null;

  function paint() {
    const [first] = pictures;
    if (!first?.clientWidth || photos.length === 0) return;
    const { clientWidth: width, clientHeight: height } = first;
    const half = root.clientWidth / 2;
    const gap = Math.min(Math.max((half * 2 - width) * 0.07, 24), 90);
    const pitch = width + gap;
    // The card in the middle stays there when the cards change size.
    offset *= pitch / size.pitch;
    if (target !== null) target *= pitch / size.pitch;
    size = { width, height, pitch, lens: { half, flat: Math.max(width * 0.54, half * 0.42) } };
    for (const [index, canvas] of pictures.entries()) {
      const sample = samples[index];
      const photo = photos[index];
      if (sample && photo) paintCard(canvas, { sample, photo, index, count: samples.length });
    }
    if (!quad) return;
    const atlas = document.createElement("canvas");
    atlas.width = first.width * ATLAS_COLUMNS;
    atlas.height = first.height * Math.ceil(pictures.length / ATLAS_COLUMNS);
    const ctx = atlas.getContext("2d");
    for (const [index, canvas] of pictures.entries())
      ctx?.drawImage(canvas, (index % ATLAS_COLUMNS) * first.width, Math.floor(index / ATLAS_COLUMNS) * first.height);
    quad.setTexture(atlas);
  }

  const painted = (async () => {
    const loaded = samples.map(async ({ receipt_id }) => {
      const photo = new Image();
      photo.src = imageUrl(receipt_id);
      await photo.decode().catch(() => {}); // a photo that fails leaves its card without one
      return photo;
    });
    await Promise.all(Object.values(cardFonts(root)).map((font) => document.fonts.load(font)));
    photos = await Promise.all(loaded);
    if (signal.aborted) return false;
    signal.addEventListener("abort", onTheme(paint));
    return true;
  })();

  const resized = new ResizeObserver(() => {
    // A lower window makes the cards smaller in a row that stays as wide.
    if (root.clientWidth / 2 !== size.lens.half || pictures[0]?.clientWidth !== size.width) paint();
  });
  resized.observe(root);

  function frame(now: number, elapsed: number) {
    if (!quad || size.width === 0) return;
    const seconds = elapsed / 1000;
    if (target !== null) {
      const before = offset;
      offset += (target - offset) * (1 - Math.exp(-seconds * 6.5));
      speed = seconds ? (offset - before) / seconds : 0;
    } else if (!hand) {
      const resting = stopped || hovered || now < restUntil;
      speed += ((resting ? 0 : DRIFT) - speed) * (1 - Math.exp(-seconds * 2.4));
      offset += speed * seconds;
    }
    const around = size.pitch * cards.length;
    for (const [index, card] of cards.entries()) {
      const place = index * size.pitch - offset;
      const near = place - Math.round(place / around) * around;
      const middle = onScreen(near, size.lens);
      card.style.transform = `translateX(${middle - size.width / 2}px)`;
      const corners = seenOutline(near, size, size.lens).map(
        ([x, y]) => `calc(50% + ${x - middle}px) calc(50% + ${y}px)`,
      );
      links[index]?.style.setProperty("clip-path", `polygon(${corners})`);
    }
    const scale = quad.fit();
    quad.draw({
      u_size: [quad.canvas.width, quad.canvas.height],
      u_scale: scale,
      u_offset: offset,
      u_half: size.lens.half,
      u_flat: size.lens.flat,
      u_card: [size.width, size.height],
      u_pitch: size.pitch,
      u_count: cards.length,
      u_grid: [ATLAS_COLUMNS, Math.ceil(cards.length / ATLAS_COLUMNS)],
      u_time: now / 1000,
      u_speed: Math.min(Math.abs(speed) / 700, 2),
    });
  }
  const stopMoving = quad ? whileVisible(root, frame) : () => {};

  if (quad) {
    const on = <Name extends keyof HTMLElementEventMap>(
      name: Name,
      handle: (event: HTMLElementEventMap[Name]) => void,
      options: AddEventListenerOptions = {},
    ) => root.addEventListener(name, handle, { signal, ...options });
    on("pointerenter", (event) => {
      hovered = event.pointerType === "mouse";
    });
    on("pointerleave", () => {
      hovered = false;
      hand = null; // a drag holds the pointer, so this is a press that was carried off: its release is not heard here
    });
    on("pointerdown", (event) => {
      if (event.button !== 0) return;
      hand = { id: event.pointerId, x: event.clientX, at: event.timeStamp, far: 0 };
      target = null;
      speed = 0;
    });
    on("pointermove", (event) => {
      if (hand?.id !== event.pointerId) return;
      const moved = event.clientX - hand.x;
      hand.far += Math.abs(moved);
      if (hand.far < DRAG_STARTS) return;
      if (!root.hasPointerCapture(event.pointerId)) root.setPointerCapture(event.pointerId);
      if (size.width > 0) offset -= moved; // before the first paint there is no row to move
      const seconds = Math.max(event.timeStamp - hand.at, 1) / 1000;
      speed += (-moved / seconds - speed) * 0.35;
      hand.x = event.clientX;
      hand.at = event.timeStamp;
    });
    let dragged = false;
    const letGo = (event: PointerEvent) => {
      dragged = (hand?.far ?? 0) >= DRAG_STARTS;
      hand = null;
      if (event.pointerType !== "mouse") restUntil = performance.now() + TOUCH_REST_MS;
    };
    on("pointerup", letGo);
    on("pointercancel", letGo);
    on(
      "click",
      (event) => {
        if (!dragged || event.detail === 0) return; // detail 0: pressed with the keyboard
        event.preventDefault();
        event.stopPropagation();
      },
      { capture: true },
    );
    on("dragstart", (event) => event.preventDefault());
    on(
      "wheel",
      (event) => {
        if (Math.abs(event.deltaX) <= Math.abs(event.deltaY)) return;
        event.preventDefault();
        target = null;
        if (size.width > 0) offset += event.deltaX;
      },
      { passive: false },
    );
  }

  return {
    painted,
    /** Bring one card to the middle, by the shorter way round, and hold it there. */
    center(index: number) {
      const around = size.pitch * cards.length;
      const away = index * size.pitch - offset;
      target = offset + away - Math.round(away / around) * around;
    },
    release() {
      target = null;
    },
    step(by: 1 | -1) {
      stopped = true;
      target = (Math.round((target ?? offset) / size.pitch) + by) * size.pitch;
    },
    stop(now: boolean) {
      stopped = now;
      target = null;
    },
    destroy() {
      listeners.abort();
      stopMoving();
      resized.disconnect();
      quad?.canvas.remove();
    },
  };
}
