"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type Ref, type RefObject, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { type Upload, useUploads } from "@/lib/api";
import { focusPart } from "@/lib/focus";
import { breakableMoney, OUTCOME_LABELS } from "@/lib/reading";
import { showTime } from "@/lib/review";
import { buttonsMoved } from "@/lib/second-tap";
import {
  askUploads,
  capReached,
  fitted,
  LOST,
  NOT_A_PHOTO,
  nextPoll,
  opensAt,
  PHOTO_TYPES,
  pillWords,
  readPhoto,
  refusalOf,
} from "@/lib/upload";
import { Icon } from "./icon";
import { NoticeCard, TryAgain } from "./notice";
import { ReviewPage, RowsTitle } from "./review-list";
import { Waves } from "./waves";

type Chosen = { file: File; url: string };
type Step =
  | { name: "idle"; refusal: string | null }
  | ({ name: "chosen"; failure: string | null } & Chosen)
  | ({ name: "reading"; calls: number } & Chosen);

const IDLE: Step = { name: "idle", refusal: null };

/** The upload page: what happens to a photo, the box it is dropped in, and the visitor's uploads. */
export function UploadView() {
  const answer = useUploads();
  const uploads = answer.state === "ready" ? answer.data : null;

  // "Your uploads" on a receipt leads here, before the list has come.
  const isLoaded = uploads !== null;
  useEffect(() => {
    if (isLoaded && location.hash === "#your-uploads") document.getElementById("your-uploads")?.scrollIntoView();
  }, [isLoaded]);

  return (
    <ReviewPage title="Upload a receipt">
      <div className="mt-4 grid gap-x-10 gap-y-3 text-pretty text-ink-soft sm:grid-cols-2">
        <p>
          Your photo goes through an outside AI gateway to Google and Anthropic. The gateway says it normally keeps what
          it is sent for 7 days; Google and Anthropic have their own rules.
        </p>
        <p>
          Tally keeps the photo and its reading in its database for 7 days, shows them only in this browser, and then
          deletes them in a nightly clean-up.{" "}
          <strong className="font-medium text-ink">Do not upload anything private.</strong>
        </p>
      </div>
      {answer.state === "ready" ? (
        <DropBox answer={answer} />
      ) : answer.state === "loading" ? (
        <div role="status" className="drop-box mt-7">
          <span className="sr-only">Loading</span>
        </div>
      ) : (
        <div className="mt-10 grid justify-items-center">
          <NoticeCard title="This page did not load">
            <TryAgain onPress={answer.retry}>The server did not answer. It may only need a moment.</TryAgain>
          </NoticeCard>
        </div>
      )}
      {uploads && uploads.uploads.length > 0 && (
        <div id="your-uploads" className="mt-12 scroll-mt-6 long-ids">
          <RowsTitle count={uploads.uploads.length}>Your uploads</RowsTitle>
          <ul className="border-[var(--hairline)] border-b">
            {uploads.uploads.map((upload) => (
              <li key={upload.receipt_id}>
                <UploadRow upload={upload} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </ReviewPage>
  );
}

/** While `isWaiting`, a photo sent before is still being read: ask for the list again each second. */
function useWaitForOthers(isWaiting: boolean, update: ReturnType<typeof useUploads>["update"]) {
  useEffect(() => {
    if (!isWaiting) return;
    let isHere = true;
    (async () => {
      for (await nextPoll(); isHere; await nextPoll()) {
        const uploads = await askUploads();
        if (uploads && isHere) update(uploads);
      }
    })();
    return () => {
      isHere = false;
    };
  }, [isWaiting, update]);
}

type DropBoxProps = { answer: Extract<ReturnType<typeof useUploads>, { state: "ready" }> };

/** The box: a photo is dropped or chosen, looked at once more, then read. Nothing is sent before "Read it" is pressed. */
function DropBox({ answer }: DropBoxProps) {
  const { uploads, cap, left_today: left, opens_at: opens } = answer.data;
  const router = useRouter();
  const [step, setStep] = useState<Step>(IDLE);
  const box = useRef<HTMLElement>(null);
  const photo = useRef<HTMLImageElement>(null);
  const pill = useRef<HTMLParagraphElement>(null);
  const isHere = useRef(true);
  const isReading = step.name === "reading";
  const failure = step.name === "chosen" ? step.failure : null;
  const isClosed = left === 0 && !isReading && !failure;
  useWaitForOthers(!isReading && uploads.some((upload) => !upload.outcome), answer.update);

  useEffect(() => {
    isHere.current = true;
    return () => {
      isHere.current = false;
    };
  }, []);
  const url = step.name === "idle" ? null : step.url;
  useEffect(() => () => URL.revokeObjectURL(url ?? ""), [url]);

  /** Show the next step, and go on with the keyboard from the control that `selector` names there. With no upload left there
   * is none: then from the way to the samples. */
  function go(next: Step, selector: string) {
    flushSync(() => setStep(next));
    const control = box.current?.querySelector<HTMLElement>(selector) ?? box.current?.querySelector("a");
    control?.focus({ preventScroll: true });
    box.current?.scrollIntoView({ block: step.name === next.name ? "nearest" : "center" });
  }

  function take(file: File | undefined) {
    if (!file || isReading || isClosed) return;
    const refusal = refusalOf(file);
    if (refusal) go({ name: "idle", refusal }, "input");
    else go({ name: "chosen", file, url: URL.createObjectURL(file), failure: null }, "[data-read]");
  }

  function cancel() {
    buttonsMoved();
    go(IDLE, "input");
  }

  async function read(chosen: Chosen) {
    const { file } = chosen;
    flushSync(() => setStep({ name: "reading", file, url: chosen.url, calls: 0 }));
    if (box.current) focusPart(box.current); // the button is gone
    const photo = await fitted(file);
    if (!isHere.current) return; // the visitor left before anything was sent
    const reading =
      "refusal" in photo
        ? photo
        : await readPhoto(photo, uploads, (list, own) => {
            if (!isHere.current) return;
            answer.update(list);
            if (own) setStep((last) => (last.name === "reading" ? { ...last, calls: own.calls } : last));
          });
    if (!isHere.current) return; // it is read to its end, and waits in the list
    if ("receiptId" in reading) return router.push(`/receipt/${reading.receiptId}`);
    if ("refusal" in reading) go({ name: "idle", refusal: reading.refusal }, "input");
    else go({ name: "chosen", file, url: chosen.url, failure: reading.failure }, "[data-read]");
  }

  const isDragging = useDrop(box, take) && !isReading && !isClosed;

  return (
    <section
      ref={box}
      aria-label="Your photo"
      className="drop-box mt-7"
      data-step={isDragging ? "dragging" : step.name}
      onKeyDown={(event) => event.key === "Escape" && step.name === "chosen" && cancel()}
    >
      <Waves
        mood={isClosed ? "asleep" : isReading ? "reading" : isDragging ? "lifted" : "idle"}
        photo={photo}
        pill={pill}
      />
      {isClosed ? (
        <>
          {/* Said aloud when it comes in the place of a photo that was chosen already. */}
          <div role={step === IDLE ? undefined : "alert"}>
            <h2 className="font-display text-title">{capReached(cap)}</h2>
            <p className="mt-2 text-balance text-ink-soft">
              New ones open at {opensAt(opens)}. The samples are always open.
            </p>
          </div>
          <Link href="/#samples" className="pill pill-solid mt-7">
            See the samples
          </Link>
        </>
      ) : step.name === "idle" ? (
        <>
          <h2 className="font-display text-title">
            {isDragging ? (
              "Drop it"
            ) : (
              <>
                <span className="max-sm:hidden">Drop a receipt photo here</span>
                <span className="sm:hidden">Add a receipt photo</span>
              </>
            )}
          </h2>
          {step.refusal && (
            <p role="alert" className="drop-refusal mt-4">
              {step.refusal}
            </p>
          )}
          <ChoosePill look={`pill-solid mt-6 ${isDragging ? "invisible" : ""}`} rules="photo-rules" onChoose={take}>
            Choose a photo
          </ChoosePill>
          <div className={`mt-4 grid gap-1 text-ink-soft text-label ${isDragging ? "invisible" : ""}`}>
            <p id="photo-rules">JPEG, PNG or WebP. A photo over 2 MB is made smaller before it is sent.</p>
            <p>
              {left} of {cap} uploads left today
            </p>
          </div>
        </>
      ) : (
        <>
          <div className="drop-photo">
            <img
              ref={photo}
              src={step.url}
              alt="The receipt you chose"
              onError={() => go({ name: "idle", refusal: NOT_A_PHOTO }, "input")}
            />
          </div>
          {step.name === "chosen" && (
            <div className="drop-words">
              {failure ? (
                <p role="alert" className="drop-refusal">
                  {failure}
                </p>
              ) : (
                <>
                  <p className="drop-file">
                    <Icon name="receipt" />
                    <span className="truncate">{step.file.name}</span>
                  </p>
                  <h2 className="mt-3 font-display text-title">Read this receipt?</h2>
                </>
              )}
              <div className="mt-5 flex flex-wrap justify-center gap-2.5">
                {failure ? (
                  <Link href="/#samples" className="pill pill-line">
                    See the samples
                  </Link>
                ) : (
                  <button type="button" className="pill pill-line" onClick={cancel}>
                    Cancel
                  </button>
                )}
                {failure && left > 0 && (
                  <ChoosePill look="pill-line" onChoose={take}>
                    Choose another photo
                  </ChoosePill>
                )}
                {(!failure || left > 0 || failure === LOST) && ( // a photo that did arrive needs no upload of today
                  <button type="button" data-read className="pill pill-solid" onClick={() => read(step)}>
                    {failure ? "Try again" : "Read it"}
                  </button>
                )}
              </div>
              {!failure && (
                <p className="mt-4 text-balance text-ink-soft text-label">
                  This sends it through an AI gateway to Google and Anthropic.
                </p>
              )}
            </div>
          )}
        </>
      )}
      <div className={isReading ? "drop-words justify-end" : "sr-only"}>
        {/* Always there, so that a screen reader hears each step from the first one on. */}
        <div role="status">{isReading && <CountingPill ref={pill} calls={step.calls} />}</div>
        {isReading && (
          // The dev run's medians (MODELS.md). It waits until the light has gone into the pill above it.
          <p className="appear mt-4 text-balance text-ink-soft text-label [animation-delay:2300ms]">
            Usually about 6 seconds. A vote makes it about 16, sometimes a minute.
          </p>
        )}
      </div>
    </section>
  );
}

type ChoosePillProps = { look: string; rules?: string; onChoose: (file: File | undefined) => void; children: string };

/** A pill with the real file input in it. `rules` is the id of the words that say which files it takes. */
function ChoosePill({ look, rules, onChoose, children }: ChoosePillProps) {
  return (
    <label className={`pill drop-choose ${look}`}>
      {children}
      <input
        type="file"
        accept={PHOTO_TYPES.join()}
        className="sr-only"
        aria-describedby={rules}
        onChange={(event) => {
          onChoose(event.target.files?.[0]);
          event.target.value = ""; // else the same file cannot be chosen again
        }}
      />
    </label>
  );
}

function CountingPill({ ref, calls }: { ref: Ref<HTMLParagraphElement>; calls: number }) {
  const [words, all] = pillWords(calls).split("/");
  return (
    <p ref={ref} className="count-pill">
      <i aria-hidden="true" />
      <span key={calls}>
        {words}
        {all && <span className="text-ink-soft">/{all}</span>}
      </span>
    </p>
  );
}

/**
 * A photo can be dropped anywhere on the page: a drop beside the box would open the file and leave Tally. The box gets the
 * pointer's place as `--at`. Returns whether a file is over the page.
 */
function useDrop(box: RefObject<HTMLElement | null>, onDrop: (file: File | undefined) => void): boolean {
  const [isOver, setIsOver] = useState(false);
  const take = useRef(onDrop);
  useEffect(() => {
    take.current = onDrop;
  });
  useEffect(() => {
    const leaving = new AbortController();
    const listen = (type: "dragover" | "dragleave" | "drop", act: (event: DragEvent) => void) =>
      window.addEventListener(
        type,
        (event) => {
          if (!event.dataTransfer?.types.includes("Files")) return;
          event.preventDefault();
          act(event);
        },
        { signal: leaving.signal },
      );
    listen("dragover", (event) => {
      setIsOver(true);
      const frame = box.current?.getBoundingClientRect();
      if (frame) box.current?.style.setProperty("--at", `${event.clientX - frame.x}px ${event.clientY - frame.y}px`);
    });
    listen("dragleave", (event) => event.relatedTarget === null && setIsOver(false)); // out of the window
    listen("drop", (event) => {
      setIsOver(false);
      take.current(event.dataTransfer?.files[0]);
    });
    return () => leaving.abort();
  }, [box]);
  return isOver;
}

function UploadRow({ upload: { receipt_id, outcome, total, at, near_duplicate_of } }: { upload: Upload }) {
  const cells = (
    <>
      <span className="row-id">{receipt_id}</span>
      <span className="grid text-ink-soft max-sm:order-last max-sm:col-span-3">
        <span className={outcome ? "text-ink" : ""}>
          {outcome ? OUTCOME_LABELS[outcome] : "Being read"}
          {near_duplicate_of && ", near-duplicate"}
        </span>
        <time dateTime={at} className="text-label">
          {showTime(at)}
        </time>
      </span>
      <span className="row-total text-right font-display text-title">{outcome && breakableMoney(total)}</span>
    </>
  );
  if (!outcome) return <div className="queue-row">{cells}</div>;
  return (
    <Link href={`/receipt/${receipt_id}`} className="queue-row queue-link">
      {cells}
      <Icon name="forward" />
    </Link>
  );
}
