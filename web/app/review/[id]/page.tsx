import type { Metadata } from "next";
import { ReviewView } from "@/components/review-view";

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return { title: `Review ${(await params).id}` };
}

export default async function ReviewPage({ params }: Props) {
  return <ReviewView receiptId={(await params).id} />;
}
