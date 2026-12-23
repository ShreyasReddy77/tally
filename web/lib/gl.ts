/** Hides WebGL: one fragment shader drawn over a whole canvas, its uniforms set by name. */

type UniformValue = number | readonly number[];
export type Quad = {
  canvas: HTMLCanvasElement;
  draw: (uniforms: Record<string, UniformValue>) => void;
  /** Give the canvas one pixel per screen pixel. Returns screen pixels per CSS pixel. */
  fit: () => number;
  /** Put a picture where the shader's one sampler reads it. */
  setTexture: (source: TexImageSource) => void;
};

const COVERING_TRIANGLE = `#version 300 es
void main() { gl_Position = vec4(vec2(gl_VertexID & 1, gl_VertexID >> 1) * 4.0 - 1.0, 0.0, 1.0); }`;

const MAX_PIXEL_RATIO = 2;
export const pixelRatio = () => Math.min(devicePixelRatio, MAX_PIXEL_RATIO);

const quads = new Map<string, Promise<Quad | null>>();

/**
 * The canvas called `name`, running `fragment`, to put on the page. Null when the browser has no WebGL 2 or refuses the
 * shader. It is made once and kept when its page is left: making and freeing one each stop the page for a moment. A canvas
 * that loses its context leaves the page, so a place without a canvas always means: show the version without WebGL.
 */
export function getQuad(name: string, fragment: string): Promise<Quad | null> {
  const quad = quads.get(name) ?? createQuad(name, fragment);
  quads.set(name, quad);
  return quad;
}

async function createQuad(name: string, fragment: string): Promise<Quad | null> {
  const canvas = document.createElement("canvas");
  const gl = canvas.getContext("webgl2", { antialias: false, depth: false });
  const program = gl?.createProgram();
  if (!gl || !program) return null;

  for (const [type, source] of [
    [gl.VERTEX_SHADER, COVERING_TRIANGLE],
    [gl.FRAGMENT_SHADER, `#version 300 es\nprecision highp float;\n${fragment}`],
  ] as const) {
    const shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  // The driver can take a second over a new shader, and any question about it would stop the page until then.
  const background = gl.getExtension("KHR_parallel_shader_compile");
  while (background && !gl.getProgramParameter(program, background.COMPLETION_STATUS_KHR) && !gl.isContextLost())
    await new Promise((next) => setTimeout(next, 16));
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
  gl.useProgram(program);

  const setters = new Map<string, (value: UniformValue) => void>();
  for (let index = 0; index < gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS); index++) {
    const info = gl.getActiveUniform(program, index);
    if (!info) continue;
    const at = gl.getUniformLocation(program, info.name);
    setters.set(info.name, (value) => {
      if (typeof value === "number") gl.uniform1f(at, value);
      else if (info.type === gl.FLOAT_VEC2) gl.uniform2fv(at, value);
      else if (info.type === gl.FLOAT_VEC3) gl.uniform3fv(at, value);
      else gl.uniform4fv(at, value);
    });
  }

  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  gl.drawArrays(gl.TRIANGLES, 0, 3); // the first drawing is the slow one: now, not on the visitor's first click

  canvas.addEventListener("webglcontextlost", () => {
    canvas.remove();
    quads.delete(name);
  });
  return {
    canvas,
    fit() {
      const width = Math.round(canvas.clientWidth * pixelRatio());
      const height = Math.round(canvas.clientHeight * pixelRatio());
      if (canvas.width !== width) canvas.width = width;
      if (canvas.height !== height) canvas.height = height;
      return width / Math.max(canvas.clientWidth, 1);
    },
    draw(uniforms) {
      for (const [uniform, value] of Object.entries(uniforms)) setters.get(uniform)?.(value);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    setTexture(source) {
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    },
  };
}

/** Load the canvas `name` into `host` and run `start` with it, unless the page is left first. Returns the way to stop. */
export function runQuad(
  host: HTMLElement,
  name: string,
  fragment: string,
  start: (quad: Quad) => () => void,
): () => void {
  let stop: (() => void) | null = () => {};
  getQuad(name, fragment).then((quad) => {
    if (!quad || !stop) return;
    host.append(quad.canvas);
    const stopStarted = start(quad);
    stop = () => {
      stopStarted();
      quad.canvas.remove();
    };
  });
  return () => {
    stop?.();
    stop = null;
  };
}

/** The theme's colours, read from `globals.css`, as 0 to 1 channels ready for a shader. */
export function readColors<Name extends string>(names: readonly Name[]): Record<Name, number[]> {
  const probe = document.body.appendChild(document.createElement("i"));
  const colors = names.map((name) => {
    probe.style.color = `var(--${name})`;
    const channels = getComputedStyle(probe).color.match(/[\d.]+/g) ?? [];
    return [name, channels.slice(0, 3).map((channel) => Number(channel) / 255)];
  });
  probe.remove();
  return Object.fromEntries(colors);
}

/** Call `apply` now and whenever the system changes between light and dark. Returns the way to stop. */
export function onTheme(apply: () => void) {
  const dark = matchMedia("(prefers-color-scheme: dark)");
  apply();
  dark.addEventListener("change", apply);
  return () => dark.removeEventListener("change", apply);
}

/** Run `frame` on every screen refresh while the canvas can be seen. Hidden tabs get no refreshes by themselves. */
export function whileVisible(element: Element, frame: (now: number, elapsed: number) => void) {
  let request = 0;
  let before = 0;
  const tick = (now: number) => {
    request = requestAnimationFrame(tick);
    frame(now, before ? Math.min(now - before, 50) : 0);
    before = now;
  };
  const observer = new IntersectionObserver((entries) => {
    cancelAnimationFrame(request);
    before = 0;
    if (entries.at(-1)?.isIntersecting) request = requestAnimationFrame(tick);
  });
  observer.observe(element);
  return () => {
    observer.disconnect();
    cancelAnimationFrame(request);
  };
}

export const prefersStill = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
