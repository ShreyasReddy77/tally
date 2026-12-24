import { pixelRatio, readColors } from "./gl";
import { css } from "./orb";

/**
 * The light of the upload box, drawn on one canvas: glowing waves along its foot, and the light that runs once from
 * the photo into the status pill. Hides how the waves get from one mood to the next.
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

/** Two waves, the far one first: how many thin lines from its depth to its crest, where it is in its swing, which way it runs,
 * how far along the colours it starts, how high it stands and how bright it is. */
const WAVES = [
  { strands: 18, phase: 2.4, way: -0.8, hue: 0.42, rise: 1.08, light: 0.6 },
  { strands: 26, phase: 0, way: 1, hue: 0, rise: 1, light: 1 },
] as const;
const HALVINGS = 5; // the glow is the picture halved this many times, and made large again
const STEP = 6; // px between two points of a line
/** Along the waves, from colour to colour and round again. */
const HUES = ["orb-blue", "orb-sky", "orb-mist", "orb-violet", "orb-orchid", "orb-violet"] as const;

/** How the sea stands: the height of its hill in px, the hill's half width as a share of the box, how high the water is away
 * from the hill as a share of it, how much light it has. */
const SEAS: Record<Mood, { height: number; spread: number; level: number; light: number }> = {
  idle: { height: 58, spread: 0.24, level: 0.5, light: 0.85 },
  lifted: { height: 70, spread: 0.2, level: 0.45, light: 1 },
  reading: { height: 74, spread: 0.13, level: 0.2, light: 1 },
  asleep: { height: 26, spread: 0.3, level: 0.6, light: 0.4 },
};
const UNDER_THE_WORDS = 84; // px: the foot of the box that has no words on it
const SWEEP_SECONDS = 3.4; // from side to side and back
const STREAKS = 150;
const POUR_SECONDS = 1.4; // the last streak leaves the photo
const STREAK_SECONDS = 0.85;
const ARRIVAL = 1.05; // seconds until enough light is in the pill for the waves to gather

const mix = (from: number, to: number, at: number) => from + (to - from) * at;
const clamp = (value: number) => Math.min(Math.max(value, 0), 1);
const smooth = (from: number, to: number, value: number) => {
  const at = clamp((value - from) / (to - from));
  return at * at * (3 - 2 * at);
};
/** Always the same number, 0 to 1, for the same streak. */
const scatter = (streak: number, part: number) => {
  const value = Math.sin(streak * 127.1 + part * 311.7) * 43758.5453;
  return value - Math.floor(value);
};

export function createWaves(canvas: HTMLCanvasElement) {
  const ctx = canvas.getContext("2d");
  const halves = Array.from({ length: HALVINGS }, () => document.createElement("canvas"));
  const colors = readColors([...HUES, "color-white"]);
  const hues = HUES.map((name) => colors[name]);
  const white = colors["color-white"];
  const sea = { ...SEAS.idle, center: 0.5, peak: 0, tip: { x: 0, y: 0 } };
  let time = 0;
  let readingFor: number | null = null; // seconds since the photo was sent

  const hueAt = (at: number) => {
    const place = (((at % 1) + 1) % 1) * hues.length;
    const from = hues[Math.floor(place)] ?? white;
    const to = hues[Math.ceil(place) % hues.length] ?? white;
    return from.map((channel, index) => mix(channel, to[index] ?? 0, place % 1));
  };

  /** Bring the sea nearer to its mood. `share` of the way in this frame, 1 for a picture that stands still. */
  function settle(scene: Scene, width: number, elapsed: number) {
    const near = (ms: number) => 1 - Math.exp(-elapsed / ms);
    const isGathered = scene.mood === "reading" && (readingFor ?? 0) > ARRIVAL;
    const target = scene.mood === "reading" && !isGathered ? SEAS.asleep : SEAS[scene.mood];
    for (const part of ["height", "spread", "level", "light"] as const)
      sea[part] = mix(sea[part], target[part], near(260));
    const { pointer } = scene;
    const sweep = 0.5 + 0.47 * Math.sin((((readingFor ?? 0) - ARRIVAL) / SWEEP_SECONDS) * Math.PI * 2);
    const center = isGathered ? sweep : scene.mood === "lifted" && pointer ? pointer.x / width : 0.5;
    sea.center = mix(sea.center, center, near(isGathered ? 90 : 160));
    // A mouse nearby draws up a small wave, a held photo a tall one.
    const pull =
      !pointer || scene.mood === "reading" || scene.mood === "asleep" ? 0 : scene.mood === "lifted" ? 1 : 0.7;
    sea.peak = mix(sea.peak, pull, near(200));
    if (pointer) {
      const follow = sea.peak < 0.05 ? 1 : near(70);
      sea.tip = { x: mix(sea.tip.x, pointer.x, follow), y: mix(sea.tip.y, pointer.y, follow) };
    }
  }

  function drawWave(
    ctx: CanvasRenderingContext2D,
    width: number,
    height: number,
    mood: Mood,
    wave: (typeof WAVES)[number],
  ) {
    const isLifted = mood === "lifted";
    const reach = Math.max(height - sea.tip.y - 16, 0);
    const peak = Math.min(reach, isLifted ? height * 0.6 : UNDER_THE_WORDS) * sea.peak;
    const peakWidth = isLifted ? 74 : 48;

    /** How high a line stands above the foot of the box. `depth` is 0 for the deepest line, 1 for the crest. */
    const heightAt = (x: number, depth: number) => {
      const away = (x / width - sea.center) / sea.spread;
      const body = sea.height * mix(sea.level, 1, Math.exp(-0.5 * away * away));
      // Each line is a little later than the one above it, so they fan out and cross like folds in silk.
      const run = time * wave.way;
      const swell =
        Math.sin(x * 0.0145 + run * 0.95 + depth * 1.7 + wave.phase) +
        0.6 * Math.sin(x * 0.0247 - run * 0.75 + depth * 2.9 + wave.phase) +
        0.3 * Math.sin(x * 0.046 + run * 1.6 + depth * 4.2);
      const deep = 1 - depth;
      const lean = deep * 46 * Math.sin(time * 0.9 + wave.phase + deep * 2);
      const fromTip = (x - sea.tip.x - lean) / (peakWidth * mix(1, 1.8, deep));
      const pulled = Math.max(peak - body * 0.6, 0) * Math.exp(-0.5 * fromTip * fromTip);
      const own = body * wave.rise * (mix(0.2, 0.86, depth) + 0.22 * swell);
      return Math.max(own, 0) + pulled * mix(0.15, wave.light, depth ** 1.2);
    };
    const line = (depth: number) => {
      const path = new Path2D();
      for (let x = -STEP; x <= width + STEP; x += STEP) path.lineTo(x, height - heightAt(x, depth));
      return path;
    };
    /** The colours from side to side, slowly on their way, and whiter where the hill or the held photo is. */
    const paint = (heat: number) => {
      const across = ctx.createLinearGradient(0, 0, width, 0);
      for (let stop = 0; stop <= 16; stop++) {
        const at = stop / 16;
        const near = Math.max(
          Math.exp(-0.5 * ((at - sea.center) / sea.spread) ** 2),
          sea.peak * Math.exp(-0.5 * ((at - sea.tip.x / width) / 0.09) ** 2),
        );
        const color = hueAt(at * 0.85 + wave.hue - time * 0.05).map((channel, index) =>
          mix(channel, white[index] ?? 1, heat * near),
        );
        across.addColorStop(at, css(color, mix(0.6, 1, near)));
      }
      return across;
    };

    const light = sea.light * wave.light;
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.lineJoin = "round";
    // The water: three sheets of light, one behind the other, so it is brightest at the foot.
    ctx.fillStyle = paint(0.15);
    for (const [depth, strength] of [
      [1, 0.11],
      [0.6, 0.12],
      [0.2, 0.14],
    ] as const) {
      const sheet = line(depth);
      sheet.lineTo(width + STEP, height);
      sheet.lineTo(-STEP, height);
      ctx.globalAlpha = strength * light;
      ctx.fill(sheet);
    }
    ctx.strokeStyle = paint(0.35);
    ctx.lineWidth = 1;
    for (let index = 0; index < wave.strands - 1; index++) {
      const depth = index / (wave.strands - 1);
      ctx.globalAlpha = mix(0.14, 0.6, depth ** 2) * light;
      ctx.stroke(line(depth));
    }
    // The crest: a white-hot line.
    const crest = line(1);
    ctx.strokeStyle = paint(0.85);
    ctx.lineWidth = 2;
    ctx.globalAlpha = light;
    ctx.stroke(crest);
    ctx.restore();
  }

  /** The glow around all that is drawn so far. Halved step by step, for one big step would skip most of a thin line. */
  function drawBloom(ctx: CanvasRenderingContext2D, width: number, height: number) {
    let from = canvas;
    halves.forEach((half, index) => {
      const share = 2 ** (index + 1);
      Object.assign(half, { width: Math.ceil(width / share), height: Math.ceil(height / share) }); // this clears it too
      half.getContext("2d")?.drawImage(from, 0, 0, half.width, half.height);
      from = half;
    });
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.imageSmoothingQuality = "high";
    for (const [half, strength] of [
      [halves[2], 0.35],
      [halves[4], 0.45],
    ] as const) {
      ctx.globalAlpha = strength;
      if (half) ctx.drawImage(half, 0, 0, width, height);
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
      for (const wave of WAVES) drawWave(ctx, width, height, scene.mood, wave);
      drawBloom(ctx, width, height);
      if (readingFor !== null && scene.pill) {
        drawPillGlow(ctx, scene.pill, readingFor);
        if (scene.photo) drawPour(ctx, scene.photo, scene.pill, readingFor);
      }
    },
  };
}
