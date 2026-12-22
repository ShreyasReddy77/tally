import type { SampleReceipt } from "./api";
import { pixelRatio } from "./gl";
import { css, drawOrb, ORB_PALETTES, type OrbPalette, orbColors } from "./orb";
import { doubtCount, money, OUTCOME_LABELS } from "./reading";

/** The picture of one sample card. It is one drawing for both rows: the glass one reads it as a texture. */

const PALETTES = Object.keys(ORB_PALETTES) as OrbPalette[];
const RADIUS = 18;

type Card = { sample: SampleReceipt; photo: HTMLImageElement; index: number; count: number };

/** The site's type, as a canvas wants it. */
export function cardFonts(element: Element, figure = 48) {
  const face = (name: string) => getComputedStyle(element).getPropertyValue(`--font-${name}`);
  return {
    figure: `250 ${figure}px ${face("display")}`,
    body: `500 17px ${face("sans")}`,
    label: `450 14px ${face("sans")}`,
    mono: `400 14px ${face("mono")}`,
  };
}

export function paintCard(canvas: HTMLCanvasElement, { sample, photo, index, count }: Card) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  canvas.width = Math.round(width * pixelRatio());
  canvas.height = Math.round(height * pixelRatio());
  ctx.scale(canvas.width / width, canvas.height / height);

  const style = getComputedStyle(canvas);
  const ink = style.color;
  const fonts = cardFonts(canvas, width * 0.135);
  const pad = width * 0.065;
  const colors = orbColors(PALETTES[index % PALETTES.length] ?? "orchid");

  ctx.beginPath();
  ctx.roundRect(0, 0, width, height, RADIUS);
  ctx.clip();
  ctx.fillStyle = css(colors.ground);
  ctx.fillRect(0, 0, width, height);

  // The ring is as wide as the card allows, with the photo standing in it.
  const orb = { x: width / 2, y: height * 0.425, radius: width * 0.41 };
  drawOrb(ctx, { ...orb, confidence: sample.score, colors });
  const ratio = photo.naturalWidth / photo.naturalHeight;
  const tall = Math.min(orb.radius * 1.52, (orb.radius * 1.04) / ratio);
  const wide = tall * ratio;
  ctx.save();
  ctx.shadowColor = style.getPropertyValue("--photo-shadow");
  ctx.shadowBlur = 26 * pixelRatio();
  ctx.shadowOffsetY = 12 * pixelRatio();
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(photo, orb.x - wide / 2, orb.y - tall / 2, wide, tall);
  ctx.restore();

  const text = (words: string, x: number, y: number, font: string, align: CanvasTextAlign = "left") => {
    ctx.font = font;
    ctx.textAlign = align;
    ctx.fillText(words, x, y);
  };
  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = ink;
  text(sample.receipt_id, pad, pad + 14, fonts.mono);

  // The outcome, on a small pill.
  const outcome = OUTCOME_LABELS[sample.outcome];
  ctx.font = fonts.label;
  const pill = ctx.measureText(outcome).width + 24;
  ctx.fillStyle = css(colors.pill);
  ctx.beginPath();
  ctx.roundRect(width - pad - pill, pad - 5, pill, 28, 14);
  ctx.fill();
  ctx.fillStyle = ink;
  text(outcome, width - pad - 12, pad + 14, fonts.label, "right");

  const base = height - pad - 26;
  ctx.letterSpacing = "-0.045em";
  text(sample.score.toFixed(2), pad - 2, base, fonts.figure);
  ctx.letterSpacing = "0px";
  text(money(sample.fields.total), width - pad, base, fonts.body, "right");
  const doubts = doubtCount(sample);
  ctx.fillStyle = style.getPropertyValue("--color-ink-soft");
  text(doubts === 0 ? "no field in doubt" : `${doubts} in doubt`, width - pad, base - 24, fonts.label, "right");
  text("lowest confidence", pad, base - width * 0.135 - 6, fonts.label);

  // One dash per sample: which of them this is.
  const gap = 6;
  const dash = Math.min((width - pad * 2 - gap * (count - 1)) / count, 26);
  const from = (width - dash * count - gap * (count - 1)) / 2;
  for (let position = 0; position < count; position++) {
    ctx.globalAlpha = position === index ? 1 : 0.22;
    ctx.fillStyle = ink;
    ctx.fillRect(from + position * (dash + gap), height - pad - 1.5, dash, 2);
  }
}
