import Link from "next/link";
import { Notice } from "@/components/notice";

export default function NotFound() {
  return (
    <Notice title="No such page">
      <Link className="pill mt-2 bg-paper-ink text-paper" href="/">
        See all samples
      </Link>
    </Notice>
  );
}
