"use client";

import { useEffect, useRef } from "react";
import { imageUrl } from "@/lib/api";
import { Icon } from "./icon";

/** The receipt photo in a frame of fixed size, so nothing moves when it arrives. Opens at full size. */
export function Photo({ receiptId }: { receiptId: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const alt = `Receipt ${receiptId}`;

  // The full-size photo is a step in the browser's history, so Back (and a phone's back swipe) closes it too.
  useEffect(() => {
    const close = () => dialog.current?.close();
    window.addEventListener("popstate", close);
    return () => window.removeEventListener("popstate", close);
  }, []);

  function open() {
    history.pushState(null, "");
    dialog.current?.showModal();
  }

  return (
    <>
      <button
        type="button"
        onClick={open}
        aria-label={`Open the photo of receipt ${receiptId} at full size`}
        className="relative flex h-[38svh] w-full cursor-zoom-in items-center justify-center rounded-[28px] bg-shell p-3 md:h-[420px] md:p-6 lg:h-[min(calc(100svh-150px),720px)]"
      >
        <img src={imageUrl(receiptId)} alt={alt} className="max-h-full max-w-full rounded-md" />
        <span className="pill absolute right-3 bottom-3 aspect-square justify-center px-0">
          <Icon name="expand" />
        </span>
      </button>
      <dialog
        ref={dialog}
        aria-label={alt}
        onCancel={(event) => {
          event.preventDefault();
          history.back();
        }}
        className="m-0 h-dvh max-h-none w-screen max-w-none bg-page p-3 backdrop:bg-page"
      >
        <button type="button" onClick={() => history.back()} className="pill sticky top-0 z-10 float-right">
          <Icon name="close" />
          Close
        </button>
        <img src={imageUrl(receiptId)} alt={alt} className="mx-auto rounded-md" />
      </dialog>
    </>
  );
}
