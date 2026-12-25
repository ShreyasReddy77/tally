import { readColors } from "./gl";

/** The glowing horizon and what rises behind it: a receipt photo, first as its own outlines, then as itself. */

const COLOR_NAMES = [
  "color-page",
  "color-deep",
  "wire",
  "halo-0",
  "halo-1",
  "halo-2",
  "halo-3",
  "halo-4",
  "rim",
  "lilac",
  "periwinkle",
  "azure",
  "indigo",
  "peach",
  "orchid",
  "plum",
  "navy",
] as const;

/** The theme's colours as the shader's uniforms. */
export function horizonColors() {
  const colors = Object.entries(readColors(COLOR_NAMES)).map(([name, rgb]) => [`u_${name.replace("-", "_")}`, rgb]);
  const veil = getComputedStyle(document.body).getPropertyValue("--veil");
  return { ...Object.fromEntries(colors), u_veil: Number(veil) } as Record<string, number | number[]>;
}

/** The canvas is this much taller than the hero, so the body of the curve ends inside it. */
export const CANVAS_SCALE = 1.3;

/** The first screen's least height in px. Its words need it: in a lower one their last line runs into the horizon. */
export const MIN_HERO_HEIGHT = 640;

export type Curve = { center: number; crest: number; rise: number; spread: number; unit: number };

/** The curve as the shader's uniforms. `scale` is screen pixels per CSS pixel. */
export const curveUniforms = (curve: Curve, scale: number) => ({
  u_center: curve.center * scale,
  u_crest: curve.crest * scale,
  u_rise: curve.rise * scale,
  u_spread: curve.spread * scale,
  u_unit: curve.unit * scale,
});

const pointer = { x: 0, near: 0 };
const eased = { x: 0, near: 0 };

/** Follow the pointer from anywhere on the page. Returns the way to stop. */
export function followPointer() {
  const move = (event: PointerEvent) => {
    if (event.pointerType !== "mouse") return;
    pointer.x = event.clientX / innerWidth - 0.5;
    pointer.near = event.clientY / innerHeight;
  };
  addEventListener("pointermove", move, { passive: true });
  return () => removeEventListener("pointermove", move);
}

/** The curve at rest along the bottom of the hero, breathing and leaning a little toward the pointer. */
export function restingCurve(width: number, height: number, now: number, still = false): Curve {
  eased.x += (pointer.x - eased.x) * 0.035;
  eased.near += (pointer.near - eased.near) * 0.035;
  const breath = still ? 0 : Math.sin(now / 2100) * 0.6 + Math.sin(now / 3700) * 0.4;
  const lean = still ? 0 : eased.near;
  return {
    center: width * (0.5 + eased.x * 0.07 * lean),
    crest: height * (0.878 - 0.007 * breath - 0.016 * lean),
    rise: Math.min(height * 0.15, width * 0.19),
    spread: Math.max(width * 0.293, Math.min(height * 0.3, width * 0.4)),
    unit: Math.min(height / 720, Math.max(width / 900, 0.68)),
  };
}

export const HORIZON_SHADER = `
uniform vec2 u_size;
uniform float u_time;
uniform float u_center, u_crest, u_rise, u_spread, u_unit;
uniform float u_lift;   // 0 at rest, 1 fully raised: the crest warms and widens
uniform float u_cover;  // how solid the ground under the curve is
uniform float u_lines, u_fill, u_warp;
uniform vec4 u_frame;   // the photo's place: centre, half size
uniform float u_veil;
uniform vec3 u_color_page, u_color_deep, u_wire;
uniform vec3 u_halo_0, u_halo_1, u_halo_2, u_halo_3, u_halo_4;
uniform vec3 u_rim, u_lilac, u_periwinkle, u_azure, u_indigo;
uniform vec3 u_peach, u_orchid, u_plum, u_navy;
uniform sampler2D u_photo;
out vec4 color;

float hash(vec2 p) {
  vec3 q = fract(vec3(p.xyx) * 0.1031);
  q += dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}
float wave(float x) {
  float i = floor(x), f = fract(x);
  return mix(hash(vec2(i, 7.0)), hash(vec2(i + 1.0, 7.0)), f * f * (3.0 - 2.0 * f));
}
vec3 ramp(vec3 a, vec3 b, float from, float to, float d) { return mix(a, b, smoothstep(from, to, d)); }

// Light above the curve: bright at the rim, long and faint above it.
vec3 halo(float d) {
  float t = 1.0 - exp(-d / 40.0);
  vec3 c = mix(u_halo_0, u_halo_1, clamp(t / 0.163, 0.0, 1.0));
  c = mix(c, u_halo_2, clamp((t - 0.163) / 0.197, 0.0, 1.0));
  c = mix(c, u_halo_3, clamp((t - 0.36) / 0.272, 0.0, 1.0));
  c = mix(c, u_halo_4, clamp((t - 0.632) / 0.233, 0.0, 1.0));
  return mix(c, u_color_page, clamp((t - 0.865) / 0.125, 0.0, 1.0));
}
// The body under the curve, for the cool flanks and for the warm raised crest.
vec3 cool(float d) {
  vec3 c = ramp(u_lilac, u_periwinkle, 2.0, 26.0, d);
  c = ramp(c, u_azure, 18.0, 46.0, d);
  c = ramp(c, u_indigo, 38.0, 72.0, d);
  return ramp(c, u_color_deep, 58.0, 118.0, d);
}
vec3 warm(float d) {
  vec3 c = ramp(u_peach, u_orchid, 8.0, 44.0, d);
  c = ramp(c, u_plum, 40.0, 74.0, d);
  c = ramp(c, u_navy, 66.0, 104.0, d);
  return ramp(c, u_color_deep, 90.0, 146.0, d);
}

float luma(vec2 uv, float lod) { return dot(textureLod(u_photo, uv, lod).rgb, vec3(0.299, 0.587, 0.114)); }
vec2 slope(vec2 uv, vec2 h, float lod) {
  float a = luma(uv - h, lod), b = luma(uv + vec2(0.0, -h.y), lod), c = luma(uv + vec2(h.x, -h.y), lod);
  float d = luma(uv - vec2(h.x, 0.0), lod), e = luma(uv + vec2(h.x, 0.0), lod);
  float f = luma(uv + vec2(-h.x, h.y), lod), g = luma(uv + vec2(0.0, h.y), lod), i = luma(uv + h, lod);
  return vec2(c + 2.0 * e + i - a - 2.0 * d - f, f + 2.0 * g + i - a - 2.0 * b - c);
}
// Sobel, thinned to the ridge of the slope, so an edge is one fine line.
float outline(vec2 uv, vec2 h, float lod) {
  vec2 g = slope(uv, h, lod);
  float m = length(g);
  if (m < 0.12) return 0.0;
  vec2 step_ = g / m * h;
  float before = length(slope(uv - step_, h, lod)), after = length(slope(uv + step_, h, lod));
  return smoothstep(0.16, 0.5, m) * smoothstep(-0.02, 0.05, min(m - before, m - after) + 0.02);
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, u_size.y - gl_FragCoord.y);
  float x = (p.x - u_center) / u_spread;
  float bell = exp(-x * x);
  float lean = 2.0 * x * bell * u_rise / u_spread;
  float below = p.y - u_crest - u_rise * (1.0 - bell);
  float d = below / sqrt(1.0 + lean * lean) / u_unit; // distance from the rim
  float drift = wave(p.x / u_size.x * 3.0 + u_time * 0.11) - 0.5;

  // Above the curve: light over the page.
  float reach = 1.0 + bell * bell * mix(0.18, 0.75, u_lift);
  float up = max(-d, 0.0) / reach;
  float strength = exp(-up / 60.0) * smoothstep(260.0, 150.0, up);
  float veil = u_veil * strength;
  vec4 sky = vec4(max(halo(up) - (1.0 - veil) * u_color_page, 0.0), veil);

  // Under the curve: the ground, the photo rising on it, then the glowing body over both.
  float near = exp(-max(d, 0.0) / 150.0) * u_warp;
  vec2 q = vec2(u_frame.x + (p.x - u_frame.x) * (1.0 - 0.42 * near), p.y - 0.30 * near * u_frame.w * 2.0);
  vec2 uv = (q - u_frame.xy) / u_frame.zw * 0.5 + 0.5;
  vec3 scene = u_color_deep;
  float solid = u_cover;

  vec2 cell = fract(q / (46.0 * u_unit)) - 0.5;
  vec2 arm = abs(cell) * 46.0 * u_unit;
  float cross_ = step(min(arm.x, arm.y), 0.6) * step(max(arm.x, arm.y), 2.6 * u_unit);
  scene = mix(scene, u_wire, cross_ * 0.16 * u_lines * u_cover * (1.0 - u_fill));

  if (u_lines > 0.0 && all(greaterThan(uv, vec2(0.0))) && all(lessThan(uv, vec2(1.0)))) {
    vec2 texels = vec2(textureSize(u_photo, 0));
    float lod = max(log2(texels.y / (u_frame.w * 2.0) * 1.5), 0.0);
    vec2 h = exp2(lod) / texels;
    vec3 photo = texture(u_photo, uv).rgb;
    float front = uv.y - 0.12 * exp(-pow((uv.x - 0.5) * 2.4, 2.0)) - mix(-0.3, 1.25, u_fill);
    float filled = smoothstep(0.16, -0.10, front);
    float line = outline(uv, h, lod) * u_lines;
    vec2 border = min(uv, 1.0 - uv) * u_frame.zw * 2.0;
    line = max(line, step(min(border.x, border.y), 1.2) * 0.75 * u_lines);
    float light = exp(-pow(front * 9.0, 2.0)) * smoothstep(0.0, 0.08, u_fill) * smoothstep(1.0, 0.9, u_fill);
    vec3 drawn = mix(u_color_deep, u_wire, line * (0.92 - 0.35 * hash(floor(q / 90.0))));
    drawn = mix(drawn, u_periwinkle, light * 0.55);
    scene = mix(drawn, photo, filled);
    solid = 1.0;
  }

  float heat = clamp(u_lift * bell * bell * 1.25 + drift * (0.25 + 0.6 * u_lift), 0.0, 1.0);
  float thick = d / mix(0.72, 1.06, bell);
  vec3 body = mix(cool(thick), warm(thick), heat * mix(0.35, 1.0, u_lift));
  body = mix(body, u_peach, 0.30 * bell * (1.0 - u_lift) * exp(-thick / 7.0) * (0.7 + drift));
  body = mix(u_rim, body, smoothstep(0.4, 3.2, d));
  float glow = 1.0 - smoothstep(56.0, 122.0, thick);
  scene = mix(scene, body, glow);
  solid = max(solid, glow);

  float under = smoothstep(-0.8, 0.8, below);
  color = mix(sky, vec4(scene * solid, solid), under);
  float grain = hash(gl_FragCoord.xy + fract(u_time) * 61.0) - 0.5;
  color.rgb += grain * mix(0.012, 0.02, max(strength, glow * under)) * color.a;
}`;
