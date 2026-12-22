import Link from "next/link";
import { Notice } from "@/components/notice";

export default function NotFound() {
  return (
    <Notice title="No such page">
      <Link className="button" href="/">
        See all samples
      </Link>
    </Notice>
  );
}
