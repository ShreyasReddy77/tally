"use client";

import { type ReactNode, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { SampleReceipt } from "@/lib/api";
import { prefersStill } from "@/lib/gl";
import { linesOf, OUTCOME_LABELS } from "@/lib/reading";
import { Icon } from "./icon";
import { Paper } from "./paper";

const SLIT_MS = 660; // the card closes to a slit before the first line
const LINE_MS = 135;
const DOUBTFUL_LINE_MS = 330; // time to see the line catch light
const READY_HEIGHT = 262; // px: the panel that opens behind the falling paper
const SCRAPS = [4, 13, 24, 33, 47, 58, 69, 81, 92]; // where along the tear, in %, a scrap of paper comes loose

type Props = {
  receiptId: string;
  sample: SampleReceipt | null;
  /** The photo is coming in: the first print starts by itself. */
  start: boolean;
  onPrinted: (printed: boolean) => void;
};

/** The receipt printer: ready, printing line by line, printed, and torn off back to ready. */
export function Printer({ receiptId, sample, start, onPrinted }: Props) {
  const lines = useMemo(() => (sample ? linesOf(sample) : []), [sample]);
  const [phase, setPhase] = useState<"waiting" | "ready" | "printing" | "tearing">("waiting");
  const [printed, setPrinted] = useState(0);
  const done = phase === "printing" && printed === lines.length;
  const shell = useRef<HTMLElement>(null);
  const slot = useRef<HTMLDivElement>(null);
  const paper = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (start && sample) setPhase("printing");
  }, [start, sample]);

  useEffect(() => {
    if (phase !== "printing" || printed === lines.length) return;
    if (prefersStill()) {
      setPrinted(lines.length);
      return;
    }
    const last = lines[printed - 1];
    const wait = !last ? SLIT_MS : last.doubt === null ? LINE_MS : DOUBTFUL_LINE_MS;
    const timer = setTimeout(() => {
      setPrinted(printed + 1);
      // The roller grips: the paper snaps down and settles.
      paper.current?.animate(
        { transform: ["translateY(-4px)", "translateY(1.5px)", "translateY(0)"] },
        { duration: 120, easing: "ease-out" },
      );
    }, wait);
    return () => clearTimeout(timer);
  }, [phase, printed, lines]);

  useEffect(() => onPrinted(done), [done, onPrinted]);

  // The button pressed is gone in the next state, so the focus goes to the one that takes its place.
  const pressed = useRef(false);
  useEffect(() => {
    if (!pressed.current || !(done || phase === "ready")) return;
    pressed.current = false;
    button.current?.focus({ preventScroll: true });
  }, [done, phase]);

  function print() {
    pressed.current = true;
    shell.current?.focus({ preventScroll: true });
    setPrinted(0);
    setPhase("printing");
  }

  function tear() {
    pressed.current = true;
    shell.current?.focus({ preventScroll: true });
    setPhase(prefersStill() ? "ready" : "tearing");
  }

  useLayoutEffect(() => {
    if (phase !== "tearing" || !paper.current || !slot.current) return;
    const animations = tearOff(paper.current, slot.current);
    animations[0]?.finished.then(
      () => setPhase("ready"),
      () => {}, // left the page while it fell
    );
    return () => {
      for (const animation of animations) animation.cancel();
    };
  }, [phase]);

  const items = sample?.fields.line_items.slice(0, 2).map((item) => item.name);
  return (
    <section
      ref={shell}
      tabIndex={-1}
      aria-label="Tally's reading"
      data-phase={phase}
      className="printer w-full max-w-[380px] outline-none"
    >
      <header className="flex h-[52px] items-center gap-2 px-3.5">
        <h1 className="font-semibold text-[17px] tracking-tight">Receipt</h1>
        <span className="rounded-full bg-chip px-2.5 py-0.5 font-mono text-[13px]">{receiptId}</span>
        <span className="ml-auto font-mono text-[13px] text-ink-soft" aria-hidden={phase === "printing"}>
          {phase === "waiting" && (sample ? "loading photo" : "loading")}
          {(phase === "ready" || phase === "tearing") && "Ready"}
          {phase === "printing" && !done && `printing ${printed}/${lines.length}`}
        </span>
        {done && (
          <button ref={button} type="button" className="pill pill-tear" onClick={tear}>
            <Icon name="again" />
            Tear off
          </button>
        )}
      </header>
      <div ref={slot} className="relative">
        <div className="ready-panel" data-open={phase === "ready" || phase === "tearing"}>
          <div inert={phase !== "ready"}>
            <ShellPanel title="Reading ready">
              <p className="max-w-full truncate px-4 text-[14px] text-paper-soft">{items?.join(" · ")}</p>
              <button
                ref={phase === "ready" ? button : null}
                type="button"
                className="pill mt-2 bg-paper-ink text-paper"
                onClick={print}
              >
                Print receipt
              </button>
            </ShellPanel>
          </div>
        </div>
        {phase === "waiting" && <div className="slit" />}
        {sample && (phase === "printing" || phase === "tearing") && (
          <Paper ref={paper} lines={lines} printed={printed} mismatched={sample.mismatched_fields} />
        )}
        {phase === "tearing" && (
          <div aria-hidden="true">
            <div className="stub" />
            {SCRAPS.map((left) => (
              <i key={left} className="scrap" style={{ left: `${left}%` }} />
            ))}
          </div>
        )}
      </div>
      <p className="px-4 pt-4 pb-5 text-center text-[13px] text-ink-soft">
        {phase === "waiting" && "Warming up"}
        {(phase === "ready" || phase === "tearing") && "Press print to play the saved reading again"}
        {phase === "printing" && !done && "Printing..."}
        {done && sample && (
          <>
            <a href="#outcome" className="link font-medium text-ink xl:hidden">
              Outcome: {OUTCOME_LABELS[sample.outcome]}
            </a>
            <span className="max-xl:hidden">Tear off the receipt to reset</span>
          </>
        )}
      </p>
    </section>
  );
}

/** The white panel of the printer with an icon, a title and what to do next. */
export function ShellPanel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 text-balance rounded-[20px] bg-paper px-5 pt-10 pb-9 text-center text-paper-ink">
      <span className="mb-2 grid size-12 place-items-center rounded-full bg-paper-ink/7 text-lg">
        <Icon name="receipt" />
      </span>
      <h2 className="font-semibold text-[17px]">{title}</h2>
      {children}
    </div>
  );
}

/** Rip the paper off its slit from right to left, then let it fall. The first animation is the paper's own. */
function tearOff(paper: HTMLElement, slot: HTMLElement): Animation[] {
  const fall = innerHeight - slot.getBoundingClientRect().top + 80;
  // The printer keeps the paper's height until the paper has let go of it.
  const closing = slot.animate(
    { height: [`${paper.offsetHeight + 10}px`, `${READY_HEIGHT}px`] },
    { duration: 620, delay: 460, easing: "cubic-bezier(.16,1,.3,1)", fill: "backwards" },
  );
  const falling = paper.animate(
    [
      { transform: "none", easing: "cubic-bezier(.3,0,.2,1)" },
      { transform: "translate(0, 7px) rotate(.3deg)", offset: 0.09, easing: "cubic-bezier(.6,0,.5,1)" },
      { transform: "translate(1px, 9px) rotate(2.2deg) skewX(-.6deg)", offset: 0.2, easing: "cubic-bezier(.5,0,.6,1)" },
      {
        transform: "translate(2px, 10px) rotate(7deg) skewX(-1.2deg)",
        offset: 0.36,
        easing: "cubic-bezier(.45,0,.9,.6)",
      },
      {
        transform: `translate(34px, ${fall * 0.32}px) rotate(12deg)`,
        offset: 0.68,
        easing: "cubic-bezier(.3,.3,.8,.9)",
      },
      { transform: `translate(70px, ${fall}px) rotate(21deg)`, opacity: 1, offset: 0.97 },
      { transform: `translate(74px, ${fall + 40}px) rotate(22deg)`, opacity: 0 },
    ],
    { duration: 1350, fill: "forwards" },
  );
  const scraps = [...slot.querySelectorAll<HTMLElement>(".scrap")].map((scrap, index, all) => {
    const side = index % 2 ? 1 : -1;
    return scrap.animate(
      [
        { transform: "translateY(2px) scale(0)", opacity: 1 },
        { transform: `translate(${side * 9}px, -12px) rotate(${side * 90}deg) scale(1)`, opacity: 1, offset: 0.25 },
        {
          transform: `translate(${side * 26}px, ${150 + index * 17}px) rotate(${side * 420}deg) scale(.8)`,
          opacity: 0,
        },
      ],
      { duration: 950, delay: 130 + (all.length - index) * 34, easing: "ease-in", fill: "both" },
    );
  });
  return [falling, closing, ...scraps];
}
