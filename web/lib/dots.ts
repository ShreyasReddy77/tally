import { pixelRatio, readColors } from "./gl";
import { css } from "./orb";

/**
 * The light of the upload box, drawn on one canvas: a grid of glowing dots along its foot, and the light that runs once from
 * the photo into the status pill. Hides how the dots get from one mood to the next.
 */

export type Mood = "idle" | "lifted" | "reading" | "asleep";
type Point = { x: number; y: number };
type Scene = {
  mood: Mood;
  /** Where a mouse or a held file is, null when it is not over the box. */
  pointer: Point | null;
  /** While a photo is read: the photo and the pill, in the canvas's own pixels. */
  photo: DOMRect | null;
  pill: DOMRect | null;
};

const PITCH = 8; // px from dot to dot
const DOT = 5;
/** Along the grid, from colour to colour and round again. */
const HUES = ["orb-blue", "orb-sky", "orb-mist", "orb-violet", "orb-orchid", "orb-violet"] as const;

/** How the hill stands: its height in dots, its half width as a share of the box, how much light it has, how many dots stray. */
const HILLS: Record<Mood, { height: number; spread: number; light: number; stray: number }> = {
  idle: { height: 6, spread: 0.23, light: 0.85, stray: 0.1 },
  lifted: { height: 11, spread: 0.19, light: 1, stray: 0.16 },
  reading: { height: 7.5, spread: 0.115, light: 1, stray: 0.34 },
  asleep: { height: 2.4, spread: 0.3, light: 0.4, stray: 0.05 },
};
const UNDER_THE_WORDS = 10; // dots: the foot of the box that has no words on it
const SWEEP_SECONDS = 3.4; // from side to side and back
const STREAKS = 150;
const POUR_SECONDS = 1.4; // the last streak leaves the photo
const STREAK_SECONDS = 0.85;
const ARRIVAL = 1.05; // seconds until enough light is in the pill for the dots to gather

const mix = (from: number, to: number, at: number) => from + (to - from) * at;
const clamp = (value: number) => Math.min(Math.max(value, 0), 1);
const smooth = (from: number, to: number, value: number) => {
  const at = clamp((value - from) / (to - from));
  return at * at * (3 - 2 * at);
};
/** Always the same number, 0 to 1, for the same dot. */
const scatter = (column: number, row: number) => {
  const value = Math.sin(column * 127.1 + row * 311.7) * 43758.5453;
  return value - Math.floor(value);
};

export function createDots(canvas: HTMLCanvasElement) {
  const ctx = canvas.getContext("2d");
  const haze = document.createElement("canvas"); // one pixel a dot: drawn large, it is the glow around them
  const hazeCtx = haze.getContext("2d");
  const far = document.createElement("canvas"); // the same, smaller again: the light that hangs over them
  const farCtx = far.getContext("2d");
  const colors = readColors([...HUES, "color-white"]);
  const hues = HUES.map((name) => colors[name]);
  const white = colors["color-white"];
  const hill = { ...HILLS.idle, center: 0.5, peak: 0, tip: { x: 0, y: 0 } };
  let time = 0;
  let readingFor: number | null = null; // seconds since the photo was sent

  const hueAt = (at: number) => {
    const place = (((at % 1) + 1) % 1) * hues.length;
    const from = hues[Math.floor(place)] ?? white;
    const to = hues[Math.ceil(place) % hues.length] ?? white;
    return from.map((channel, index) => mix(channel, to[index] ?? 0, place % 1));
  };

  /** Bring the hill nearer to its mood. `share` of the way in this frame, 1 for a picture that stands still. */
  function settle(scene: Scene, width: number, elapsed: number) {
    const near = (ms: number) => 1 - Math.exp(-elapsed / ms);
    const isGathered = scene.mood === "reading" && (readingFor ?? 0) > ARRIVAL;
    const target = scene.mood === "reading" && !isGathered ? HILLS.asleep : HILLS[scene.mood];
    for (const part of ["height", "spread", "light", "stray"] as const)
      hill[part] = mix(hill[part], target[part], near(260));
    const { pointer } = scene;
    const sweep = 0.5 + 0.47 * Math.sin((((readingFor ?? 0) - ARRIVAL) / SWEEP_SECONDS) * Math.PI * 2);
    const center = isGathered ? sweep : scene.mood === "lifted" && pointer ? pointer.x / width : 0.5;
    hill.center = mix(hill.center, center, near(isGathered ? 90 : 160));
    // A mouse nearby draws a few dots up to it, a held photo draws up the whole hill.
    const pull =
      !pointer || scene.mood === "reading" || scene.mood === "asleep" ? 0 : scene.mood === "lifted" ? 1 : 0.7;
    hill.peak = mix(hill.peak, pull, near(200));
    if (pointer) {
      const follow = hill.peak < 0.05 ? 1 : near(70);
      hill.tip = { x: mix(hill.tip.x, pointer.x, follow), y: mix(hill.tip.y, pointer.y, follow) };
    }
  }

  function drawGrid(ctx: CanvasRenderingContext2D, width: number, height: number, mood: Mood) {
    const columns = Math.ceil(width / PITCH);
    const rows = Math.ceil(height / PITCH);
    const inset = (width - columns * PITCH + PITCH - DOT) / 2;
    const isLifted = mood === "lifted";
    const reach = Math.min((height - hill.tip.y) / PITCH - 2, isLifted ? rows * 0.6 : UNDER_THE_WORDS) * hill.peak;
    if (haze.width !== columns || haze.height !== rows) Object.assign(haze, { width: columns, height: rows });
    hazeCtx?.clearRect(0, 0, columns, rows);

    for (let column = 0; column < columns; column++) {
      const x = (column + 0.5) / columns;
      const away = (x - hill.center) / hill.spread;
      const bars =
        Math.sin(column * 0.9 + time * 2.3) +
        Math.sin(column * 0.37 - time * 1.6) +
        Math.sin(column * 2.3 + time * 3.1);
      const top = hill.height * Math.exp(-0.5 * away * away) * (0.86 + bars * 0.09);
      const fromTip = Math.abs(column + 0.5 - hill.tip.x / PITCH) / (isLifted ? 8 : 4.5);
      const peak = Math.max(reach, 0) * Math.exp(-fromTip);
      const last = Math.min(Math.ceil(Math.max(top, peak) + 4), rows);
      for (let row = 0; row < last; row++) {
        const chance = scatter(column, row);
        const blink = 0.5 + 0.5 * Math.sin(time * (1.4 + chance * 2.6) + chance * 40);
        const inside = top - row;
        let light = 0;
        if (inside > 0) light = mix(0.5, 1, clamp(inside / 3)) * mix(0.72, 1, blink);
        else if (chance < 0.42 * (1 + inside / 4)) light = 0.5 * blink; // the hill frays into single dots
        // The peak is a thin tent of dots: its outline is closer than what is in it.
        const under = peak - row;
        if (inside <= 0 && under > 0) {
          const isEdge = under < Math.max(peak * 0.2, 2);
          if (chance < (isEdge ? 0.62 : isLifted ? 0.34 : 0.2))
            light = Math.max(light, mix(0.45, 1, blink) * hill.peak);
        }
        if (row < 4 && chance < hill.stray * (1 - row / 5)) light = Math.max(light, blink ** 2 * 0.75);
        light *= hill.light;
        if (light < 0.04) continue;
        // White-hot low in the middle of the hill, in full colour at its edges and its top.
        const heat = 0.72 * smooth(0.25, 1, inside / hill.height) * hill.light;
        const color = hueAt(x * 0.85 - time * 0.05 + row * 0.012).map((channel, index) =>
          mix(channel, white[index] ?? 1, heat),
        );
        ctx.fillStyle = css(color, light);
        ctx.fillRect(inset + column * PITCH, height - (row + 1) * PITCH + (PITCH - DOT) / 2, DOT, DOT);
        if (!hazeCtx) continue;
        hazeCtx.fillStyle = css(color, light * 0.62);
        hazeCtx.fillRect(column, rows - 1 - row, 1, 1);
      }
    }
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.imageSmoothingQuality = "high";
    ctx.globalAlpha = 0.6;
    ctx.drawImage(haze, inset, height - rows * PITCH, columns * PITCH, rows * PITCH);
    if (farCtx) {
      Object.assign(far, { width: Math.ceil(columns / 5), height: Math.ceil(rows / 5) }); // this clears it too
      farCtx.drawImage(haze, 0, 0, far.width, far.height);
      ctx.globalAlpha = 0.55;
      ctx.drawImage(far, inset, height - far.height * PITCH * 5, far.width * PITCH * 5, far.height * PITCH * 5);
    }
    ctx.restore();
  }

  /** The light that leaves the photo from its foot upwards, in thin streaks that meet in the pill. */
  function drawPour(ctx: CanvasRenderingContext2D, photo: DOMRect, pill: DOMRect, seconds: number) {
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.lineCap = "round";
    for (let index = 0; index < STREAKS; index++) {
      const [across, turn, late] = [scatter(index, 1), scatter(index, 2), scatter(index, 3)];
      const start = (index / STREAKS) * POUR_SECONDS + late * 0.15;
      const at = (seconds - start) / (STREAK_SECONDS * mix(0.8, 1.2, turn));
      if (at <= 0 || at >= 1) continue;
      const from = {
        x: photo.x + photo.width * mix(0.04, 0.96, across),
        y: photo.bottom - photo.height * 0.5 * (index / STREAKS) * mix(0.6, 1, late),
      };
      const to = { x: pill.x + pill.width * mix(0.34, 0.66, across), y: pill.y + pill.height * 0.3 };
      const drop = to.y - from.y;
      const place = (t: number): [number, number] => {
        const [a, b, c, d] = [(1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3];
        const wide = from.x + (across - 0.5) * 26;
        return [
          a * from.x + b * wide + c * to.x + d * to.x,
          a * from.y + b * (from.y + drop * 0.55) + c * (from.y + drop * 0.45) + d * to.y,
        ];
      };
      const head = clamp(at * at * 1.35); // it falls, so it gathers speed
      const tail = clamp((at - 0.42) ** 2 * Math.sign(at - 0.42) * 3);
      const steps = 12;
      const points = Array.from({ length: steps + 1 }, (_, step) => place(mix(tail, head, step / steps)));
      const [first, last] = [points[0], points[steps]];
      if (!first || !last) continue;
      const hue = hueAt(across * 0.8 + 0.1);
      // A coloured fringe on both sides of a white core, as through glass.
      for (const [shift, color, strength, thick] of [
        [-1.1, hueAt(0.05), 0.55, 1.6],
        [1.1, hueAt(0.68), 0.55, 1.6],
        [0, hue.map((channel) => mix(channel, 1, 0.75)), 0.95, 1.4],
      ] as const) {
        const line = ctx.createLinearGradient(first[0], first[1], last[0], last[1] + 0.01);
        line.addColorStop(0, css([...color], 0));
        line.addColorStop(1, css([...color], strength * (1 - smooth(0.85, 1, at))));
        ctx.strokeStyle = line;
        ctx.lineWidth = thick;
        ctx.beginPath();
        for (const [x, y] of points) ctx.lineTo(x + shift, y);
        ctx.stroke();
      }
      // Where it leaves the photo, a few grains catch the light.
      const spark = Math.sin(clamp(at / 0.5) * Math.PI);
      ctx.fillStyle = css(
        hue.map((channel) => mix(channel, 1, 0.8)),
        spark * 0.85,
      );
      ctx.fillRect(from.x - 1.5, from.y - 12 * turn, 3, mix(3, 12, turn));
    }
    ctx.restore();
  }

  /** The pill, white-hot when the light arrives, then softly lit for as long as the reading takes. */
  function drawPillGlow(ctx: CanvasRenderingContext2D, pill: DOMRect, seconds: number) {
    const flash = smooth(0.55, 1.35, seconds) * (1 - smooth(1.5, 2.9, seconds));
    const steady = smooth(0.8, 1.6, seconds) * (0.2 + 0.05 * Math.sin(time * 2.2));
    const strength = Math.max(flash, steady);
    if (strength < 0.01) return;
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.translate(pill.x + pill.width / 2, pill.y + pill.height / 2);
    const across = pill.width / 2 + mix(40, 215, flash);
    ctx.scale(1, (pill.height / 2 + mix(30, 140, flash)) / across);
    const glow = ctx.createRadialGradient(0, 0, 0, 0, 0, across);
    // It fades like a bell, so that its edge is never seen.
    for (let stop = 0; stop <= 10; stop++) {
      const at = stop / 10;
      const color = hueAt(0.34 + at * 0.35).map((channel, index) =>
        mix(channel, white[index] ?? 1, 1 - smooth(0, 0.5, at)),
      );
      glow.addColorStop(at, css(color, strength * (Math.exp(-4.2 * at * at) - 0.015)));
    }
    ctx.fillStyle = glow;
    ctx.fillRect(-across, -across, across * 2, across * 2);
    ctx.restore();
  }

  return {
    /** Draw the scene `elapsed` ms after the last one. */
    draw(scene: Scene, elapsed: number) {
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      if (!ctx || !width) return;
      const scale = pixelRatio();
      const size = { width: Math.round(width * scale), height: Math.round(height * scale) };
      if (canvas.width !== size.width || canvas.height !== size.height) Object.assign(canvas, size);
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      ctx.clearRect(0, 0, width, height);
      time += elapsed / 1000;
      readingFor = scene.mood === "reading" ? (readingFor ?? 0) + elapsed / 1000 : null;
      settle(scene, width, elapsed);
      drawGrid(ctx, width, height, scene.mood);
      if (readingFor !== null && scene.pill) {
        drawPillGlow(ctx, scene.pill, readingFor);
        if (scene.photo) drawPour(ctx, scene.photo, scene.pill, readingFor);
      }
    },
  };
}
