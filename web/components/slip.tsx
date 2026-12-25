import Link from "next/link";
import type { ReactNode } from "react";
import { imageUrl } from "@/lib/api";
import { breakableMoney } from "@/lib/reading";

type Props = {
  receiptId: string;
  /** Null while there is nothing to open yet. */
  href: string | null;
  /** The receipt it repeats: that photo stands behind its own. */
  earlier: string | null;
  /** Null while it is being read. */
  total: string | null;
  isDecided?: boolean;
  /** Printed on the slip, between the id and the total. */
  children: ReactNode;
  /** Under the slip, not part of its link. */
  action?: ReactNode;
};

const SHORT_TOTAL = breakableMoney(999_999).length; // a longer one is printed smaller, to stay on one line

/** One receipt in a list: a slip of paper with the photo behind it, which comes up when the slip is pointed at. */
export function Slip({ receiptId, href, earlier, total, isDecided = false, children, action }: Props) {
  const slip = (
    <>
      <span className="slip-photos">
        {earlier && <SlipPhoto receiptId={earlier} />}
        <SlipPhoto receiptId={receiptId} />
      </span>
      <span className="paper slip-paper" data-cut="true">
        <span className="font-mono text-mono">{receiptId}</span>
        {children}
        <span className="slip-total font-display" data-long={(total?.length ?? 0) > SHORT_TOTAL}>
          {total ?? <Blank />}
        </span>
      </span>
    </>
  );
  return (
    <li className="slip" data-decided={isDecided}>
      {href ? (
        <Link href={href} className="slip-body">
          {slip}
        </Link>
      ) : (
        <div className="slip-body">{slip}</div>
      )}
      {action}
    </li>
  );
}

/** The id on the slip names it, so it has no words of its own. One that does not come (its upload is gone) leaves no hole. */
function SlipPhoto({ receiptId }: { receiptId: string }) {
  return (
    <img
      src={imageUrl(receiptId)}
      alt=""
      loading="lazy"
      decoding="async"
      onError={({ currentTarget }) => {
        currentTarget.hidden = true;
      }}
    />
  );
}

/** Where a total will stand. */
const Blank = () => <span className="slip-blank my-2 ml-auto block w-24" />;

const USUAL_SLIPS = 3; // the room kept while the list loads

export function LoadingSlips({ title }: { title: string }) {
  return (
    <div role="status">
      <h2 className="pb-3 font-medium">{title}</h2>
      <div className="slips" aria-hidden="true">
        {Array.from({ length: USUAL_SLIPS }, (_, slip) => (
          <div key={slip} className="slip">
            <span className="slip-photos" />
            <span className="paper slip-paper" data-cut="true">
              <span className="slip-blank w-24" />
              <span className="slip-blank w-16" />
              <span className="slip-total">
                <Blank />
              </span>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
