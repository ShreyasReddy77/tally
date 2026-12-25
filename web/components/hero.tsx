"use client";

import Link from "next/link";
import { type CSSProperties, useEffect, useRef, useState } from "react";
import { imageUrl, type SampleReceipt, type SavedReport } from "@/lib/api";
import { focusPart } from "@/lib/focus";
import { onTheme, prefersStill, type Quad, runQuad, whileVisible } from "@/lib/gl";
import {
  CANVAS_SCALE,
  curveUniforms,
  followPointer,
  HORIZON_SHADER,
  horizonColors,
  MIN_HERO_HEIGHT,
  restingCurve,
} from "@/lib/horizon";
import { doubtCount } from "@/lib/reading";
import { share, targetWord } from "@/lib/report";
import { ReceiptLink } from "./receipt-link";

let entered = false; // the entrance is for the first visit, not for each way back from a receipt

type Props = { samples: SampleReceipt[] | null; report: SavedReport | undefined };

/** The first screen. `samples` and `report` are missing until they are loaded, and stay so when they do not load. */
export function Hero({ samples, report }: Props) {
  // The receipt with the most to show: the one with the most fields in doubt.
  const first = samples?.toSorted((a, b) => doubtCount(b) - doubtCount(a))[0];
  // A run that approved nothing has no shares to show: the result below says so in words.
  const figures = report &&
    report.auto_approved > 0 && [
      { value: share(report.auto_approved, report.receipts), label: "approved with no human" },
      { value: share(report.auto_approved_fully_correct, report.auto_approved), label: "of those fully correct" },
      { value: share(report.auto_approved_strictly_correct, report.auto_approved), label: "by the strict rule" },
    ];

  const [enter] = useState(entered ? "" : "enter");
  useEffect(() => {
    entered = true;
  }, []);

  return (
    <section
      className="relative flex h-(--hero) flex-col items-center"
      style={{ "--hero": `max(100svh, ${MIN_HERO_HEIGHT}px)` } as CSSProperties}
    >
      <Horizon />
      <div className="relative z-10 flex flex-1 flex-col items-center px-4 pt-[calc(var(--hero)*0.21)] text-center">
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
            <>
              {/* The wave carries this photo up as soon as the button is pressed. */}
              <link rel="prefetch" href={imageUrl(first.receipt_id)} />
              <ReceiptLink receiptId={first.receipt_id} className="pill pill-solid">
                Read a receipt
              </ReceiptLink>
            </>
          ) : (
            <a href="#samples" className="pill pill-solid">
              Read a receipt
            </a>
          )}
          <Link href="#samples" onNavigate={focusSamples} className="pill pill-rim">
            See the samples
          </Link>
        </div>
        <dl className="mt-auto grid min-h-16 grid-cols-3 divide-x divide-[var(--hairline)]">
          {(figures || []).map(({ value, label }, index) => (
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
        <p className="mt-3 mb-[calc(var(--hero)*0.17)] min-h-5 text-figure-soft text-label">
          {figures &&
            (report.split === "dev"
              ? "Dev split: receipts used for tuning"
              : `Test split, read once. Target ${share(report.target, 1)}: ${targetWord(report)}`)}
        </p>
      </div>
    </section>
  );
}

/** The router scrolls to the samples, but leaves the focus up here. */
function focusSamples() {
  const samples = document.getElementById("samples");
  if (samples) focusPart(samples);
}

/** The living horizon along the bottom of the first screen. */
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
