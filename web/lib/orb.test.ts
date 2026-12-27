import assert from "node:assert/strict";
import { test } from "node:test";
import { drawOrb, ORB_RADIUS } from "./orb.ts";

test("the orb stays inside its canvas while it blooms", () => {
  let reach = 0;
  const ctx = {
    createRadialGradient: () => ({ addColorStop() {} }),
    arc: (x: number, _y: number, radius: number) => {
      reach = Math.max(reach, Math.abs(x - 0.5) + radius);
    },
    beginPath() {},
    fill() {},
    stroke() {},
  } as unknown as CanvasRenderingContext2D;
  const colors = { glow: Array(5).fill([1, 1, 1]), dot: [1, 1, 1], ground: [0, 0, 0], pill: [0, 0, 0] };
  for (let bloom = 0; bloom <= 1; bloom += 0.01)
    drawOrb(ctx, { x: 0.5, y: 0.5, radius: ORB_RADIUS, confidence: 1, colors, bloom, time: Math.PI / 2.2 });
  assert.ok(reach > 0.45 && reach <= 0.5, `reach ${reach}`);
});
