import Link from "next/link";
import { Notice } from "@/components/notice";

export default function NotFound() {
  return (
    <Notice title="No such page">
      <Link className="pill pill-ink" href="/">
        See all samples
      </Link>
    </Notice>
  );
}
