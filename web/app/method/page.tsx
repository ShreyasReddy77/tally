import type { Metadata } from "next";
import { MethodView } from "@/components/method-view";

export const metadata: Metadata = { title: "Method" };

export default function MethodPage() {
  return <MethodView />;
}
