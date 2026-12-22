"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, type ReactNode, use, useLayoutEffect, useMemo, useRef, useState } from "react";
import { imageUrl } from "@/lib/api";
import { onTheme, prefersStill, type Quad, runQuad } from "@/lib/gl";
import { CANVAS_SCALE, type Curve, HORIZON_SHADER, horizonColors, restingCurve } from "@/lib/horizon";

const RISE_MS = 1400;
const LEAVE_MS = 1080; // by now the wave hides the old page, so the next one is asked for
const FALL_MS = 1050;
const PATIENCE_MS = 900; // a photo waits this long for a graphics driver that is still getting ready
const LONGEST_FRAME_MS = 34; // a slow frame slows the scene down instead of making it jump

/** `half`: half of the photo is there. `done`: the real photo may show. */
type RevealSteps = { half: () => void; done: () => void };

type Stage = {
  /** Open a receipt behind the rising wave. False when there is no wave to show: navigate as usual. */
  open: (receiptId: string) => boolean;
  /** Leave the receipt under the falling wave. False as above. */
  back: () => boolean;
  /** Turn the photo's outlines into the photo, where `photo` stands. */
  reveal: (photo: HTMLImageElement, steps: RevealSteps) => void;
  /** There is no photo to reveal after all: show the page. */
  clear: () => void;
};

const StageContext = createContext<Stage | null>(null);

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
        const wave = playing();
        wave?.rise(imageUrl(receiptId)).then(() => router.push(`/receipt/${receiptId}`));
        return wave !== null;
      },
      back() {
        const wave = playing();
        wave?.dissolve().then(() => router.push("/", { scroll: false }));
        return wave !== null;
      },
      async reveal(photo, steps) {
        await Promise.race([ready.given, new Promise((next) => setTimeout(next, prefersStill() ? 0 : PATIENCE_MS))]);
        if (!photo.isConnected) return;
        const wave = playing();
        if (wave) wave.reveal(photo, steps);
        else {
          steps.half();
          steps.done();
        }
      },
      clear: () => scene.current?.clear(),
    };
  }, [router, ready]);

  // Home again, by our link or by the browser's Back: the wave comes down over it, before the first paint.
  const before = useRef(pathname);
  useLayoutEffect(() => {
    if (pathname === "/" && before.current !== "/" && !prefersStill()) scene.current?.fall();
    before.current = pathname;
  }, [pathname]);

  return (
    <StageContext value={stage}>
      {children}
      <div ref={host} aria-hidden="true" hidden className="horizon-canvas pointer-events-none fixed z-50" />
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
  let risen: Promise<void> | null = null; // set while a wave is carrying a photo to a receipt page

  const tween = (ms: number, step: (at: number) => void) =>
    new Promise<void>((end) => steps.add({ elapsed: 0, ms, step, end }));

  function curveNow(width: number, height: number, time: number): Curve {
    const home = restingCurve(width, height, time);
    // From the hero the wave is its own horizon; from further down the page it comes up from under the screen.
    const from = scrollY < height * 0.45 ? home.crest - scrollY : height * 1.25;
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
    const risen: Frame = [width / 2, height * 0.53, tall * ratio, tall];
    quad.draw({
      ...colors,
      u_size: [quad.canvas.width, quad.canvas.height],
      u_time: time / 1000,
      u_center: curve.center * scale,
      u_crest: curve.crest * scale,
      u_rise: curve.rise * scale,
      u_spread: curve.spread * scale,
      u_unit: curve.unit * scale,
      u_lift: smooth(0.04, 0.5, now.lift),
      u_cover: now.cover,
      u_lines: now.lines,
      u_fill: now.fill,
      u_warp: now.warp,
      u_frame: risen.map((value, index) => mix(value, rest[index] ?? value, now.settle) * scale),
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

  const takeHorizon = () => document.body.classList.toggle("wave-from-hero", scrollY < innerHeight * 0.45);

  async function usePhoto(source: ImageBitmapSource & { naturalWidth: number; naturalHeight: number }) {
    ratio = source.naturalWidth / source.naturalHeight;
    const height = Math.min(source.naturalHeight, 1600);
    quad.setTexture(await createImageBitmap(source, { resizeHeight: height, resizeQuality: "high" }));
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
      photo
        .decode()
        .then(() => usePhoto(photo))
        .then(
          () => {
            if (mine === run) tween(420, (at) => (now.lines = at));
          },
          () => {}, // no photo: the page that opens says so
        );
      risen = tween(RISE_MS, (at) => (now.lift = gather(at)));
      await tween(LEAVE_MS, () => {});
    },

    async reveal(photo: HTMLImageElement, { half, done }: RevealSteps) {
      const arrived = risen;
      const mine = arrived ? ++run : begin({ lift: 1, cover: 0, lines: 0, fill: 0, settle: 1, warp: 0 });
      place = photo;
      await arrived;
      if (mine !== run) return;
      if (now.lines === 0) {
        await photo.decode().then(
          () => usePhoto(photo),
          () => {},
        );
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

    async dissolve() {
      begin({ lift: 1, cover: 0, lines: 1, fill: 1, settle: 1, warp: 0 });
      await tween(460, (at) => {
        now.fill = 1 - smooth(0, 1, at);
        now.cover = smooth(0, 0.7, at);
      });
    },

    fall() {
      // Not our own link: the page has already changed, so the wave starts from a covered screen.
      const mine = begin({ lift: 1, cover: 1, fill: 0 });
      if (returnTo !== null) scrollTo({ top: returnTo, behavior: "instant" });
      returnTo = null;
      place = null;
      takeHorizon();
      draw(performance.now());
      tween(FALL_MS * 0.3, (at) => (now.warp = at));
      tween(FALL_MS * 0.6, (at) => (now.lines = Math.min(now.lines, 1 - at)));
      tween(FALL_MS, (at) => (now.lift = gather(1 - at))).then(() => mine === run && end());
    },

    clear() {
      if (host.hidden) return;
      const mine = ++run;
      tween(300, (at) => {
        now.cover = Math.min(now.cover, 1 - at);
        now.lines = Math.min(now.lines, 1 - at);
      }).then(() => mine === run && end());
    },

    destroy() {
      end();
      stopTheme();
    },
  };
}
