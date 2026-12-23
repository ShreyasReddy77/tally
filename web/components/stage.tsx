"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, type ReactNode, use, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { imageUrl } from "@/lib/api";
import { onTheme, prefersStill, type Quad, runQuad } from "@/lib/gl";
import { CANVAS_SCALE, type Curve, curveUniforms, HORIZON_SHADER, horizonColors, restingCurve } from "@/lib/horizon";

const RISE_MS = 1400;
const LEAVE_MS = 1080; // by now the wave hides the old page, so the next one is asked for
const FALL_MS = 1050;
const PATIENCE_MS = 900; // a photo waits this long for a graphics driver that is still getting ready
const HERO_SHARE = 0.45; // scrolled less than this share of the screen: the hero is what the visitor sees
const LONGEST_FRAME_MS = 34; // a slow frame slows the scene down instead of making it jump

/** `half`: half of the photo is there. `done`: the real photo may show. `failed`: there is no photo to show. */
type RevealSteps = { half: () => void; done: () => void; failed: () => void };

export type Landing = "top" | "samples";

type Stage = {
  /** Open a receipt behind the rising wave. False when there is no wave to show: navigate as usual. */
  open: (receiptId: string) => boolean;
  /** Leave the receipt for home under the falling wave: where the visitor left it, or else at `landing`. False as above. */
  back: (landing: Landing) => boolean;
  /** Turn the photo's outlines into the photo, where `photo` stands. */
  reveal: (photo: HTMLImageElement, steps: RevealSteps) => void;
  /** There is no photo to reveal after all: show the page. */
  clear: () => void;
};

const StageContext = createContext<Stage | null>(null);

/** The wave plays only between home and a receipt. */
export const isReceipt = (pathname: string) => pathname.startsWith("/receipt/");

/** Before leaving home: with #samples in the address, the browser's Back would scroll there, not to where the visitor was. */
export const keepPlace = () => history.replaceState(history.state, "", location.pathname + location.search);

export function useStage(): Stage {
  const stage = use(StageContext);
  if (!stage) throw new Error("useStage needs a StageProvider above it");
  return stage;
}

/** The one canvas over the whole site that carries a visitor from the horizon to a receipt and back. */
export function StageProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const host = useRef<HTMLDivElement>(null);
  const scene = useRef<Scene | null>(null);
  const [ready] = useState(createSignal);

  // Before every other effect: a receipt page asks for its photo in its first one.
  useLayoutEffect(() => {
    const element = host.current;
    if (!element) return;
    return runQuad(element, "stage", HORIZON_SHADER, (quad) => {
      const created = createScene(element, quad);
      scene.current = created;
      ready.give();
      return () => {
        scene.current = null;
        created.destroy();
      };
    });
  }, [ready]);

  const stage = useMemo<Stage>(() => {
    const playing = () => (scene.current?.quad.canvas.isConnected && !prefersStill() ? scene.current : null);
    return {
      open(receiptId) {
        keepPlace();
        const wave = playing();
        wave?.rise(imageUrl(receiptId)).then(() => router.push(`/receipt/${receiptId}`));
        return wave !== null;
      },
      back(landing) {
        const wave = playing();
        wave?.dissolve(landing).then(() => router.push("/", { scroll: false }));
        return wave !== null;
      },
      async reveal(photo, steps) {
        await Promise.race([ready.given, new Promise((next) => setTimeout(next, prefersStill() ? 0 : PATIENCE_MS))]);
        if (!photo.isConnected) return;
        const wave = playing();
        if (!wave) steps.half();
        try {
          await Promise.all([photo.decode(), wave?.reveal(photo, steps)]);
          if (!wave) steps.done();
        } catch (error) {
          if (!(error instanceof DOMException)) throw error;
          if (!photo.isConnected) return;
          scene.current?.clear();
          steps.failed();
        }
      },
      clear: () => scene.current?.clear(),
    };
  }, [router, ready]);

  useEffect(() => {
    const turnBack = () => scene.current?.turnBack();
    addEventListener("popstate", turnBack);
    return () => removeEventListener("popstate", turnBack);
  }, []);

  // From a receipt to home, by our link or by the browser's Back: the wave comes down over it, before the first paint.
  const before = useRef(pathname);
  useLayoutEffect(() => {
    if (pathname === "/" && isReceipt(before.current) && !prefersStill()) scene.current?.fall();
    else if (pathname !== "/" && !isReceipt(pathname)) scene.current?.clear(); // no photo may stay behind over the method
    before.current = pathname;
  }, [pathname]);

  return (
    <StageContext value={stage}>
      {children}
      <div ref={host} aria-hidden="true" hidden className="horizon-canvas pointer-events-none fixed z-50 h-[130svh]" />
    </StageContext>
  );
}

type Frame = [centerX: number, centerY: number, halfWidth: number, halfHeight: number];
type Scene = ReturnType<typeof createScene>;

function createSignal() {
  let give = () => {};
  const given = new Promise<void>((resolve) => {
    give = resolve;
  });
  return { given, give };
}

const smooth = (from: number, to: number, at: number) => {
  const t = Math.min(Math.max((at - from) / (to - from), 0), 1);
  return t * t * (3 - 2 * t);
};
const mix = (from: number, to: number, at: number) => from + (to - from) * at;
/** Gathers speed, then leaves at that speed: the wave does not stop at the top, it goes out of sight. */
const gather = (at: number) => (at < 0.36 ? (at * at) / 0.72 : at - 0.18) / 0.82;

function createScene(host: HTMLElement, quad: Quad) {
  let colors: ReturnType<typeof horizonColors>;
  const stopTheme = onTheme(() => {
    colors = horizonColors();
  });

  const now = { lift: 0, cover: 0, lines: 0, fill: 0, settle: 0, warp: 0 };
  const steps = new Set<{ elapsed: number; ms: number; step: (at: number) => void; end: () => void }>();
  let run = 0; // which journey is on: an older one that wakes up late does nothing
  let request = 0;
  let last = 0;
  let ratio = 0.5; // photo width / height
  let place: Element | null = null;
  let rest: Frame = [0, 0, 1, 1];
  let returnTo: number | null = null;
  let landing: Landing | null = null; // set by our own link: where home opens when there is no place to return to
  let risen: Promise<void> | null = null; // set while a wave is carrying a photo to a receipt page

  const tween = (ms: number, step: (at: number) => void) =>
    new Promise<void>((end) => steps.add({ elapsed: 0, ms, step, end }));

  function curveNow(width: number, height: number, time: number): Curve {
    const home = restingCurve(width, height, time);
    // From the hero the wave is its own horizon; from further down the page it comes up from under the screen.
    const from = scrollY < height * HERO_SHARE ? home.crest - scrollY : height * 1.25;
    const rise = Math.min(height * 0.5, width * 0.72);
    const top = -(rise + 175 * home.unit);
    const grown = smooth(0, 0.55, now.lift);
    return {
      ...home,
      crest: mix(from, top, now.lift),
      rise: mix(home.rise, rise, grown),
      spread: home.spread * mix(1, 1.06, grown),
    };
  }

  function draw(time: number) {
    const width = host.clientWidth;
    const height = host.clientHeight / CANVAS_SCALE;
    const scale = quad.fit();
    const curve = curveNow(width, height, time);
    if (place?.isConnected) {
      const box = place.getBoundingClientRect();
      if (box.width) rest = [box.x + box.width / 2, box.y + box.height / 2, box.width / 2, box.height / 2];
    }
    const tall = Math.min(height * 0.47, (width * 0.44) / ratio);
    const raised: Frame = [width / 2, height * 0.53, tall * ratio, tall];
    quad.draw({
      ...colors,
      u_size: [quad.canvas.width, quad.canvas.height],
      u_time: time / 1000,
      ...curveUniforms(curve, scale),
      u_lift: smooth(0.04, 0.5, now.lift),
      u_cover: now.cover,
      u_lines: now.lines,
      u_fill: now.fill,
      u_warp: now.warp,
      u_frame: raised.map((value, index) => mix(value, rest[index] ?? value, now.settle) * scale),
    });
  }

  function tick(time: number) {
    request = requestAnimationFrame(tick);
    const elapsed = last ? Math.min(time - last, LONGEST_FRAME_MS) : 0;
    last = time;
    for (const one of steps) {
      one.elapsed += elapsed;
      const at = Math.min(one.elapsed / one.ms, 1);
      one.step(at);
      if (at === 1) {
        steps.delete(one);
        one.end();
      }
    }
    draw(time);
  }

  function begin(from: Partial<typeof now>) {
    Object.assign(now, from);
    steps.clear();
    risen = null;
    host.hidden = false;
    cancelAnimationFrame(request);
    last = 0;
    request = requestAnimationFrame(tick);
    return ++run;
  }

  function end() {
    steps.clear();
    cancelAnimationFrame(request);
    risen = null;
    host.hidden = true;
    now.cover = 0;
    document.body.classList.remove("wave-from-hero");
  }

  const takeHorizon = () => document.body.classList.toggle("wave-from-hero", scrollY < innerHeight * HERO_SHARE);

  /** Put `photo` on the canvas, unless another journey began while it loaded. Throws when it does not load. */
  async function loadPhoto(photo: HTMLImageElement, mine: number) {
    await photo.decode();
    const height = Math.min(photo.naturalHeight, 1600);
    const picture = await createImageBitmap(photo, { resizeHeight: height, resizeQuality: "high" });
    if (mine === run) {
      ratio = photo.naturalWidth / photo.naturalHeight;
      quad.setTexture(picture);
    }
    picture.close();
  }

  /** Fade out whatever the canvas shows, and drop the journey it was on. */
  function clear() {
    if (host.hidden) return;
    const mine = ++run;
    steps.clear();
    risen = null;
    tween(300, (at) => {
      now.cover = Math.min(now.cover, 1 - at);
      now.lines = Math.min(now.lines, 1 - at);
      now.fill = Math.min(now.fill, 1 - at);
    }).then(() => mine === run && end());
  }

  return {
    quad,

    async rise(photoUrl: string) {
      const mine = begin({ lift: 0, cover: 1, lines: 0, fill: 0, settle: 0, warp: 1 });
      returnTo = scrollY;
      place = null;
      takeHorizon();
      const photo = new Image();
      photo.src = photoUrl;
      loadPhoto(photo, mine).then(
        () => {
          if (mine === run) tween(420, (at) => (now.lines = at));
        },
        () => {}, // the page that opens asks for the photo again, and says so when it does not load
      );
      risen = tween(RISE_MS, (at) => (now.lift = gather(at)));
      await tween(LEAVE_MS, () => {});
    },

    /** Throws when the photo does not load. */
    async reveal(photo: HTMLImageElement, { half, done }: RevealSteps) {
      const arrived = risen;
      const mine = arrived ? ++run : begin({ lift: 1, cover: 0, lines: 0, fill: 0, settle: 1, warp: 0 });
      place = photo;
      await arrived;
      if (mine !== run) return;
      if (now.lines === 0) {
        await loadPhoto(photo, mine);
        if (mine !== run) return;
        await tween(520, (at) => (now.lines = at));
      }
      if (arrived) {
        tween(850, (at) => {
          now.settle = smooth(0, 1, at);
          now.warp = 1 - now.settle;
        });
        tween(700, (at) => (now.cover = 1 - smooth(0.25, 1, at)));
      }
      tween(480, () => {}).then(half);
      await tween(1050, (at) => (now.fill = smooth(-0.2, 1.1, at)));
      if (mine !== run) return;
      now.fill = 1;
      done();
      await tween(80, () => {}); // the real photo is painted before this one goes
      if (mine === run) end();
    },

    async dissolve(to: Landing) {
      landing = to;
      // As much of the photo as the canvas was given: none when it did not load.
      begin({ lift: 1, cover: 0, settle: 1, warp: 0 });
      const filled = now.fill;
      await tween(460, (at) => {
        now.fill = filled * (1 - smooth(0, 1, at));
        now.cover = smooth(0, 0.7, at);
      });
    },

    fall() {
      // Not our own link: the page has already changed, so the wave starts from a covered screen.
      const mine = begin({ lift: 1, cover: 1, fill: 0 });
      if (returnTo !== null) scrollTo({ top: returnTo, behavior: "instant" });
      else if (landing === "samples") document.getElementById("samples")?.scrollIntoView({ behavior: "instant" });
      else if (landing === "top") scrollTo({ top: 0, behavior: "instant" });
      returnTo = null;
      landing = null;
      place = null;
      takeHorizon();
      draw(performance.now());
      tween(FALL_MS * 0.3, (at) => (now.warp = at));
      tween(FALL_MS * 0.6, (at) => (now.lines = Math.min(now.lines, 1 - at)));
      tween(FALL_MS, (at) => (now.lift = gather(1 - at))).then(() => mine === run && end());
    },

    clear,

    /** The browser's Back or Forward while the wave still rises: the receipt it was for does not open any more. */
    turnBack() {
      if (!risen || place) return;
      returnTo = null;
      clear();
    },

    destroy() {
      end();
      stopTheme();
    },
  };
}
