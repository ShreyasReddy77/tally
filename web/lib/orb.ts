import { readColors } from "./gl";

/** The confidence orb: a soft glow with a ring of small dots, as many of them lit as the confidence says. */

const DOTS = 100;
export const ORB_PALETTES = {
  orchid: ["orb-core", "orb-violet", "orb-orchid", "orb-pink", "orb-blush"],
  blue: ["orb-core", "orb-blue", "orb-sky", "orb-mist", "orb-frost"],
  violet: ["orb-core", "orb-blue", "orb-violet", "orb-orchid", "orb-frost"],
  rose: ["orb-core", "orb-violet", "orb-pink", "orb-blush", "orb-peach"],
} as const;
export type OrbPalette = keyof typeof ORB_PALETTES;
export type OrbColors = { glow: number[][]; dot: number[]; ground: number[]; pill: number[] };

export const orbColors = (palette: OrbPalette): OrbColors => {
  const colors = readColors([...ORB_PALETTES[palette], "orb-dot", "color-card", "color-chip"]);
  return {
    glow: ORB_PALETTES[palette].map((name) => colors[name]),
    dot: colors["orb-dot"],
    ground: colors["color-card"],
    pill: colors["color-chip"],
  };
};

export const css = (rgb: number[], alpha = 1) =>
  `rgb(${rgb.map((channel) => Math.round(channel * 255)).join(" ")} / ${alpha})`;

/** Always the same scatter for the same dot, so a card and its page show the same ring. */
const scatter = (seed: number) => {
  const value = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
  return value - Math.floor(value);
};
const settle = (at: number) => 1 - (1 - at) ** 4 * Math.cos(at * 7); // lands with one small overshoot

type Orb = {
  x: number;
  y: number;
  radius: number;
  confidence: number;
  colors: OrbColors;
  /** 0 nothing yet, 1 all there. */
  bloom?: number;
  /** Seconds, for the slow breathing. */
  time?: number;
};

export function drawOrb(ctx: CanvasRenderingContext2D, orb: Orb) {
  const { x, y, radius, confidence, colors, bloom = 1, time = 0 } = orb;
  const open = settle(Math.min(bloom * 1.5, 1));
  const size = radius * 1.3 * Math.max(open, 0) * (1 + Math.sin(time * 1.1) * 0.012);
  const stops = [0, 0.3, 0.5, 0.67, 0.83];
  if (size > 0) {
    const glow = ctx.createRadialGradient(x, y, 0, x, y, size);
    for (const [index, color] of colors.glow.entries())
      glow.addColorStop(stops[index] ?? 1, css(color, index === 4 ? 0.55 : 1));
    glow.addColorStop(1, css(colors.glow[4] ?? colors.ground, 0));
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(x, y, size, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.strokeStyle = css(colors.dot, 0.45 * Math.min(bloom * 2, 1));
  ctx.lineWidth = Math.max(radius / 130, 0.75);
  ctx.beginPath();
  ctx.arc(x, y, radius * 0.7 * Math.max(open, 0), 0, Math.PI * 2);
  ctx.stroke();

  for (let index = 0; index < DOTS; index++) {
    const lit = index + 0.5 < confidence * DOTS;
    // The dots leave the middle one after the other, clockwise from the top.
    const at = settle(Math.min(Math.max(bloom * 2.1 - 0.35 - (index / DOTS) * 0.75, 0), 1));
    if (at <= 0) continue;
    const angle = ((index + scatter(index) * 1.4) / DOTS) * Math.PI * 2 - Math.PI / 2;
    const float = Math.sin(time * 1.3 + scatter(index + 7) * 6.3) * 0.012;
    const distance = radius * (0.83 + scatter(index + 41) * 0.19 + float) * at;
    ctx.fillStyle = css(colors.dot, (lit ? 1 : 0.6) * Math.min(at * 1.5, 1));
    ctx.beginPath();
    ctx.arc(
      x + Math.cos(angle) * distance,
      y + Math.sin(angle) * distance,
      radius * (lit ? 0.03 : 0.0115),
      0,
      Math.PI * 2,
    );
    ctx.fill();
  }
}
