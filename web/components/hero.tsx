"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import type { SampleReceipt } from "@/lib/api";
import { onTheme, prefersStill, type Quad, runQuad, whileVisible } from "@/lib/gl";
import { CANVAS_SCALE, followPointer, HORIZON_SHADER, horizonColors, restingCurve } from "@/lib/horizon";
import { Icon } from "./icon";
import { ReceiptLink } from "./receipt-link";

/** The first screen. `samples` is null until they are loaded, and stays null when they do not load. */
export function Hero({ samples }: { samples: SampleReceipt[] | null }) {
  // The receipt with the most to show: the one with the most fields in doubt.
  const first = samples?.toSorted((a, b) => doubts(b) - doubts(a))[0];
  const approved = samples?.filter((sample) => sample.outcome === "auto-approve").length ?? 0;
  const figures = samples && [
    { value: samples.length, label: "sample receipts" },
    { value: approved, label: "auto-approved" },
    { value: samples.length - approved, label: "sent to a person" },
  ];

  return (
    <section className="relative flex h-svh min-h-[560px] flex-col items-center">
      <Horizon />
      <div className="relative z-10 flex flex-1 flex-col items-center px-2 pt-[33.5svh] text-center">
        <h1 className="max-w-[20ch] text-balance text-[clamp(1.65rem,2.25vw,2.5rem)] leading-[1.15] tracking-[-0.012em] sm:max-w-none">
          Receipts approved only when sure.
        </h1>
        <div className="mt-6 flex flex-wrap justify-center gap-2.5">
          {first ? (
            <ReceiptLink receiptId={first.receipt_id} className="pill pill-solid">
              Read a receipt
            </ReceiptLink>
          ) : (
            <a href="#samples" className="pill pill-solid">
              Read a receipt
            </a>
          )}
          <Link href="#samples" className="pill pill-rim">
            <Icon name="spark" />
            See the samples
          </Link>
        </div>
        <dl className="mt-auto mb-[17.5svh] flex min-h-14 divide-x divide-[var(--hairline)]">
          {figures?.map(({ value, label }) => (
            <div key={label} className="flex appear flex-col-reverse px-3 sm:px-11">
              <dt className="whitespace-nowrap text-figure-soft text-sm max-sm:text-[13px]">{label}</dt>
              <dd className="text-[1.4rem] tabular-nums tracking-tight">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

const doubts = (sample: SampleReceipt) => Object.keys(sample.doubtful).length;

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
      u_center: curve.center * scale,
      u_crest: curve.crest * scale,
      u_rise: curve.rise * scale,
      u_spread: curve.spread * scale,
      u_unit: curve.unit * scale,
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
