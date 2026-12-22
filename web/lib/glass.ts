/** The row of cards seen through thick glass: flat in the middle, bent, smeared and split into colours at the sides. */

/** How far from the middle the glass starts to bend, and what it does to a place on the screen. Shared with the shader. */
const PULL = 0.47;
/** How much taller a card is seen, and over how many px of the row it is smeared, where the glass is thick. Shared too. */
const TALLER = { bend: 0.1, hard: 0.95 };
const SMEAR = { bend: 12, hard: 46 };
const THICK = 360; // px of bending glass a side: with less, on a phone, the smear is weaker
const RAGGED = 0.15; // the top and bottom of a card wander this much more; no other card is there to press
const OUTLINE_STEPS = 8; // enough for a curve that looks smooth

export type Lens = { half: number; flat: number }; // px from the middle: the screen's edge, and where the glass begins

/** Where on the row the visitor looks when they look `x` px from the middle of the screen. */
export function throughGlass(x: number, { half, flat }: Lens) {
  const span = half - flat;
  const t = Math.max(Math.abs(x) - flat, 0) / span;
  return x - Math.sign(x) * span * PULL * t * t;
}

/** The other way: where on the screen a place on the row is seen. */
export function onScreen(place: number, lens: Lens) {
  const span = lens.half - lens.flat;
  const past = Math.max(Math.abs(place) - lens.flat, 0) / span;
  const t = past < 1 / (4 * PULL) ? (1 - Math.sqrt(1 - 4 * PULL * past)) / (2 * PULL) : 2;
  return Math.sign(place) * (Math.min(Math.abs(place), lens.flat) + t * span);
}

export type Card = { width: number; height: number }; // px

/**
 * The outline of a card as the glass shows it, for its link, in px from the middle of the screen. `place` is where the
 * card's middle is on the row. A card out of sight gets an outline with nothing in it.
 */
export function seenOutline(place: number, card: Card, lens: Lens): [x: number, y: number][] {
  const span = lens.half - lens.flat;
  const bendAt = (x: number) => (Math.max(Math.abs(x) - lens.flat, 0) / span) ** 2;
  const edge = (side: 1 | -1) => {
    const at = place + (side * card.width) / 2;
    const seen = onScreen(at, lens);
    if (Math.abs(seen) >= lens.half) return Math.sign(seen) * lens.half; // no smear for a card that is just out of sight
    const bend = bendAt(seen);
    // Half of the smear past the edge: further out it is too faint to be a card.
    const smear = ((SMEAR.bend * bend + SMEAR.hard * bend * bend) * Math.min(span / THICK, 1)) / 4;
    return Math.min(Math.max(onScreen(at + side * smear, lens), -lens.half), lens.half);
  };
  const [left, right] = [edge(-1), edge(1)];
  const top = Array.from({ length: OUTLINE_STEPS + 1 }, (_, step): [number, number] => {
    const x = left + ((right - left) * step) / OUTLINE_STEPS;
    const bend = bendAt(x);
    return [x, (-card.height / 2) * (1 + (TALLER.bend + RAGGED) * bend + TALLER.hard * bend * bend)];
  });
  return [...top, ...top.map(([x, y]): [number, number] => [x, -y]).reverse()];
}

export const GLASS_SHADER = `
uniform vec2 u_size;
uniform float u_scale;
uniform float u_offset;       // how far the row has moved, px
uniform float u_half, u_flat;
uniform vec2 u_card;          // card size, px
uniform float u_pitch;
uniform float u_count;
uniform vec2 u_grid;          // cards across and down in the atlas
uniform float u_time, u_speed;
uniform sampler2D u_atlas;
out vec4 color;

float hash(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
float wave(float x) {
  float i = floor(x), f = fract(x);
  return mix(hash(i), hash(i + 1.0), f * f * (3.0 - 2.0 * f)) - 0.5;
}

vec4 row(vec2 p) {
  float u = p.x + u_offset;
  float slot = floor(u / u_pitch + 0.5);
  vec2 q = vec2(u - slot * u_pitch, p.y) / u_card + 0.5;
  if (q.x < 0.0 || q.x > 1.0 || q.y < 0.0 || q.y > 1.0) return vec4(0.0);
  float index = mod(slot, u_count);
  vec2 cell = vec2(mod(index, u_grid.x), floor(index / u_grid.x));
  return textureLod(u_atlas, (cell + clamp(q, 0.002, 0.998)) / u_grid, 0.0);
}

void main() {
  vec2 p = vec2(gl_FragCoord.x - u_size.x * 0.5, u_size.y * 0.5 - gl_FragCoord.y) / u_scale;
  float side = sign(p.x);
  float span = u_half - u_flat;
  float t = max(abs(p.x) - u_flat, 0.0) / span;
  float bend = t * t;
  float hard = bend * bend;

  // The pane is not even: slow swells run through it, felt only where it is thick.
  float swell = wave(p.y * 0.011 + u_time * 0.10) + 0.5 * wave(p.y * 0.031 - u_time * 0.07);
  vec2 q;
  q.x = p.x - side * span * ${PULL} * bend + swell * 46.0 * hard * min(span / ${THICK}.0, 1.0);
  q.y = p.y / (1.0 + ${TALLER.hard} * hard + ${TALLER.bend} * bend);
  q.y += wave(q.x * 0.016 + side * 3.0 + u_time * 0.12) * 34.0 * bend;
  // Everywhere a trace of it, or the middle card would look cut out of another picture.
  q += vec2(wave(p.y * 0.008 + u_time * 0.2), wave(p.x * 0.009 + u_time * 0.16)) * 1.6;

  vec4 sum = vec4(0.0);
  vec3 weight = vec3(0.0);
  float thick = min(span / ${THICK}.0, 1.0);
  float spread = (${SMEAR.bend}.0 * bend + ${SMEAR.hard}.0 * hard) * (1.0 + u_speed * 0.5) * thick;
  int taps = bend > 0.0005 ? 16 : 1;
  for (int i = 0; i < taps; i++) {
    float k = taps == 1 ? 0.5 : (float(i) + 0.5 * hash(gl_FragCoord.x * 0.71 + gl_FragCoord.y * 1.37)) / 15.0;
    vec3 tint = taps == 1 ? vec3(1.0) : clamp(vec3(1.5 - abs(k * 4.0 - 0.6), 1.5 - abs(k * 4.0 - 2.0), 1.5 - abs(k * 4.0 - 3.4)), 0.0, 1.0);
    vec4 taken = row(q + vec2(side * (k - 0.5) * spread, (k - 0.5) * p.y * 0.16 * bend));
    sum.rgb += taken.rgb * tint;
    sum.a += taken.a;
    weight += tint;
  }
  color = vec4(sum.rgb / weight, sum.a / float(taps));
  color.a = max(color.a, max(color.r, max(color.g, color.b)));
  float rim = min(gl_FragCoord.y, u_size.y - gl_FragCoord.y) / u_size.y;
  color *= smoothstep(0.0, 0.11, rim); // the flare melts away before the canvas ends
}`;
