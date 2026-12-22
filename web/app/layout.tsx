import type { Metadata } from "next";
import { Schibsted_Grotesk, Spline_Sans_Mono } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";
import { Icon } from "@/components/icon";
import "./globals.css";

const schibsted = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-schibsted" });
const spline = Spline_Sans_Mono({ subsets: ["latin"], variable: "--font-spline" });

export const metadata: Metadata = {
  title: { default: "Sample receipts · Tally", template: "%s · Tally" },
  description: "Tally reads expense receipts and approves only the ones it is sure of.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${schibsted.variable} ${spline.variable}`}>
      <body className="mx-auto flex min-h-svh max-w-[1080px] flex-col px-3 font-sans sm:px-6">
        <header className="pt-5">
          <Link href="/" className="inline-flex items-center gap-2 rounded-sm font-semibold text-lg tracking-tight">
            <Icon name="tally" />
            Tally
          </Link>
        </header>
        <main className="flex-1">{children}</main>
        <footer className="mt-16 text-balance pb-8 text-ink-soft text-sm">
          Receipt photos:{" "}
          <a className="link" href="https://huggingface.co/datasets/naver-clova-ix/cord-v2">
            CORD v2
          </a>
          ,{" "}
          <a className="link" href="https://creativecommons.org/licenses/by/4.0/">
            CC BY 4.0
          </a>
          , converted to JPEG
        </footer>
      </body>
    </html>
  );
}
