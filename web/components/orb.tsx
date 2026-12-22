"use client";

import { useEffect, useRef, useState } from "react";
import { onTheme, pixelRatio, prefersStill, whileVisible } from "@/lib/gl";
import { drawOrb, type OrbColors, orbColors } from "@/lib/orb";

const BLOOM_MS = 1500;

/** One confidence, 0 to 1, as the dotted orb. It blooms when it first appears, then breathes. */
export function Orb({ confidence }: { confidence: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const element = canvas.current;
    const ctx = element?.getContext("2d");
    if (!element || !ctx) return;
    let colors: OrbColors;
    let bloomed = prefersStill() ? BLOOM_MS : 0;
    const draw = (now: number, elapsed = 0) => {
      const size = element.clientWidth;
      // On a phone the orb is below the paper: it waits until the visitor scrolls to it.
      if (bloomed > 0 || element.getBoundingClientRect().top < innerHeight - size * 0.6) {
        bloomed = Math.min(bloomed + elapsed, BLOOM_MS);
        setSeen(true);
      }
      element.width = element.height = Math.round(size * pixelRatio());
      ctx.scale(element.width / size, element.width / size);
      drawOrb(ctx, {
        x: size / 2,
        y: size / 2,
        radius: size * 0.385,
        confidence,
        colors,
        bloom: bloomed / BLOOM_MS,
        time: prefersStill() ? 0 : now / 1000,
      });
    };
    const stopTheme = onTheme(() => {
      colors = orbColors("orchid");
      draw(performance.now());
    });
    const stopMoving = prefersStill() ? () => {} : whileVisible(element, draw);
    return () => {
      stopMoving();
      stopTheme();
    };
  }, [confidence]);

  return (
    <div className="relative grid aspect-square w-[340px] max-w-full place-items-center">
      <canvas ref={canvas} className="absolute inset-0 size-full" />
      <p className={`relative text-center text-white [animation-delay:350ms] ${seen ? "appear" : "invisible"}`}>
        <span className="block font-[250] text-[3.4rem] tabular-nums leading-none tracking-[-0.03em]">
          {confidence.toFixed(2)}
        </span>
        <span className="mt-1.5 block text-[13px]">
          lowest
          <br />
          confidence
        </span>
      </p>
    </div>
  );
}
