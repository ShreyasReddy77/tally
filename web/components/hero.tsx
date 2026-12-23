"use client";

import Link from "next/link";
import { type CSSProperties, useEffect, useRef, useState } from "react";
import type { SampleReceipt } from "@/lib/api";
import { focusPart } from "@/lib/focus";
import { onTheme, prefersStill, type Quad, runQuad, whileVisible } from "@/lib/gl";
import { CANVAS_SCALE, curveUniforms, followPointer, HORIZON_SHADER, horizonColors, restingCurve } from "@/lib/horizon";
import { doubtCount } from "@/lib/reading";
import { ReceiptLink } from "./receipt-link";

let entered = false; // the entrance is for the first visit, not for each way back from a receipt

/** The first screen. `samples` is null until they are loaded, and stays null when they do not load. */
export function Hero({ samples }: { samples: SampleReceipt[] | null }) {
  // The receipt with the most to show: the one with the most fields in doubt.
  const first = samples?.toSorted((a, b) => doubtCount(b) - doubtCount(a))[0];
  const approved = samples?.filter((sample) => sample.outcome === "auto-approve").length ?? 0;
  const figures = samples && [
    { value: samples.length, label: "picked by hand" },
    { value: approved, label: "auto-approved" },
    { value: samples.length - approved, label: "sent to a person" },
  ];

  const [enter] = useState(entered ? "" : "enter");
  useEffect(() => {
    entered = true;
  }, []);

  return (
    <section className="relative flex h-svh min-h-[560px] flex-col items-center">
      <Horizon />
      <div className="relative z-10 flex flex-1 flex-col items-center px-4 pt-[21svh] text-center">
        <h1 className={`${enter} horizon-lit text-balance font-display text-display`}>
          Receipts approved
          <br />
          only when sure.
        </h1>
        <p className={`${enter} mt-4 text-balance text-ink-soft [--order:2]`}>
          Tally reads expense receipts. The ones it doubts go to a person.
        </p>
        <div className={`${enter} mt-8 flex flex-wrap justify-center gap-3 max-sm:[&>.pill]:px-5 [--order:3]`}>
          {first ? (
            <ReceiptLink receiptId={first.receipt_id} className="pill pill-solid">
              Read a receipt
            </ReceiptLink>
          ) : (
            <a href="#samples" className="pill pill-solid">
              Read a receipt
            </a>
          )}
          <Link href="#samples" onNavigate={focusSamples} className="pill pill-rim">
            See the samples
          </Link>
        </div>
        <dl className="mt-auto mb-[17svh] grid min-h-16 grid-cols-3 divide-x divide-[var(--hairline)]">
          {figures?.map(({ value, label }, index) => (
            <div
              key={label}
              className={`${enter} flex flex-col-reverse justify-end px-3 sm:px-12`}
              style={{ "--order": 5 + index } as CSSProperties}
            >
              <dt className="text-balance text-figure-soft sm:whitespace-nowrap text-label">{label}</dt>
              <dd className="font-display text-title">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

/** The router scrolls to the samples, but leaves the focus up here. */
function focusSamples() {
  const samples = document.getElementById("samples");
  if (samples) focusPart(samples);
}

function Horizon() {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => (host.current ? runQuad(host.current, "hero", HORIZON_SHADER, breathe) : undefined), []);
  return <div ref={host} aria-hidden="true" className="horizon-canvas horizon absolute" />;
}

/** Draw the horizon at rest in `quad`, forever, or once for a visitor who asked for less motion. */
function breathe(quad: Quad) {
  const still = prefersStill();
  let colors: ReturnType<typeof horizonColors>;
  const draw = (now: number) => {
    const { clientWidth: width, clientHeight: height } = quad.canvas;
    const curve = restingCurve(width, height / CANVAS_SCALE, now, still);
    const scale = quad.fit();
    quad.draw({
      ...colors,
      u_size: [quad.canvas.width, quad.canvas.height],
      u_time: now / 1000,
      ...curveUniforms(curve, scale),
      u_lift: 0,
      u_cover: 1,
      u_lines: 0,
    });
  };
  const stopTheme = onTheme(() => {
    colors = horizonColors();
    draw(performance.now());
  });
  const resized = new ResizeObserver(() => draw(performance.now()));
  resized.observe(quad.canvas);
  const stopMoving = still ? () => {} : whileVisible(quad.canvas, draw);
  const stopFollowing = followPointer();
  return () => {
    stopFollowing();
    stopMoving();
    resized.disconnect();
    stopTheme();
  };
}
