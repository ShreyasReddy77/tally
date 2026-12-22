import type { Metadata } from "next";
import { ReceiptView } from "@/components/receipt-view";

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return { title: (await params).id };
}

export default async function ReceiptPage({ params }: Props) {
  return <ReceiptView receiptId={(await params).id} />;
}
