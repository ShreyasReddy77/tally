import Link from "next/link";

/** Why a near-duplicate waits for a person, with the way to the earlier receipt it repeats. */
export function NearDuplicate({ of }: { of: string }) {
  return (
    <>
      Same total, same items and a very similar photo as{" "}
      <Link href={`/receipt/${of}`} className="link whitespace-nowrap font-mono text-ink text-mono">
        {of}
      </Link>
      , which you sent before.
    </>
  );
}
