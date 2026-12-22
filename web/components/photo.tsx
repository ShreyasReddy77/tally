"use client";

import { useEffect, useRef } from "react";
import { imageUrl } from "@/lib/api";
import { Icon } from "./icon";
import { useStage } from "./stage";

type Props = { receiptId: string; shown: boolean; onHalf: () => void; onShown: () => void; onFailed: () => void };

/** The receipt photo, drawn as its own outlines first and then filled in. Opens at full size. */
export function Photo({ receiptId, shown, onHalf, onShown, onFailed }: Props) {
  const stage = useStage();
  const photo = useRef<HTMLImageElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const alt = `Receipt ${receiptId}`;

  // The full-size photo is a step in the browser's history: Back (and a phone's back swipe) closes it, a reload keeps it.
  useEffect(() => {
    const follow = () => (history.state?.fullPhoto ? dialog.current?.showModal() : dialog.current?.close());
    follow();
    window.addEventListener("popstate", follow);
    return () => window.removeEventListener("popstate", follow);
  }, []);

  useEffect(() => {
    if (photo.current) stage.reveal(photo.current, { half: onHalf, done: onShown, failed: onFailed });
  }, [stage, onHalf, onShown, onFailed]);

  function open() {
    history.pushState({ fullPhoto: true }, "");
    dialog.current?.showModal();
  }

  function close() {
    dialog.current?.close(); // now, not after going back: a second click would go back once more
    history.back();
  }

  return (
    <>
      <div className="grid h-[34svh] place-items-center md:h-[min(calc(100svh-190px),640px)]">
        <button
          type="button"
          onClick={open}
          aria-label={`Open the photo of receipt ${receiptId} at full size`}
          className="group relative cursor-zoom-in"
        >
          <img
            ref={photo}
            src={imageUrl(receiptId)}
            alt={alt}
            className={`max-h-[34svh] md:max-h-[min(calc(100svh-190px),640px)] ${shown ? "" : "opacity-0"}`}
          />
          <span
            className={`absolute right-3 bottom-3 grid size-10 max-md:-right-5 max-md:-bottom-2 place-items-center rounded-full bg-solid text-solid-ink transition duration-500 group-hover:scale-110 ${shown ? "" : "opacity-0"}`}
          >
            <Icon name="expand" />
          </span>
        </button>
      </div>
      <dialog
        ref={dialog}
        aria-label={alt}
        onCancel={close}
        className="m-0 h-dvh max-h-none w-screen max-w-none bg-page p-3 backdrop:bg-page"
      >
        <button type="button" onClick={close} className="pill pill-solid sticky top-0 z-10 float-right">
          <Icon name="close" />
          Close
        </button>
        <img src={imageUrl(receiptId)} alt={alt} className="mx-auto rounded-md" />
      </dialog>
    </>
  );
}
