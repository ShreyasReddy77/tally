import type { Metadata } from "next";
import { Newsreader, Red_Hat_Mono, Zalando_Sans, Zalando_Sans_Expanded } from "next/font/google";
import type { ReactNode } from "react";
import { SiteHeader } from "@/components/site-header";
import { StageProvider } from "@/components/stage";
import "./globals.css";

const display = Zalando_Sans_Expanded({ subsets: ["latin"], variable: "--font-face-display" });
const text = Zalando_Sans({ subsets: ["latin"], variable: "--font-face-text" });
const mono = Red_Hat_Mono({ subsets: ["latin"], variable: "--font-face-mono" });
// Not preloaded: only the method page is set in it.
const lead = Newsreader({
  subsets: ["latin"],
  style: ["normal", "italic"],
  axes: ["opsz"],
  variable: "--font-face-lead",
  preload: false,
});

export const metadata: Metadata = {
  title: { default: "Tally", template: "%s · Tally" },
  description: "Tally reads expense receipts and approves only the ones it is sure of.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="en"
      data-scroll-behavior="smooth"
      className={`${display.variable} ${text.variable} ${mono.variable} ${lead.variable}`}
    >
      <body className="antialiased">
        <StageProvider>
          {/* Clips the paper that falls off a printer, here and not on body, where it would stop the page scrolling. */}
          <div className="relative flex min-h-svh flex-col overflow-clip">
            <SiteHeader />
            <noscript>
              <p className="px-5 pt-20 text-balance text-center">
                The receipts and their readings load with JavaScript, which is off in this browser.
              </p>
            </noscript>
            <main className="flex flex-1 flex-col">{children}</main>
            <footer className="afterglow relative text-balance px-5 pt-24 pb-8 text-center text-ink-soft text-label">
              Sample receipt photos:{" "}
              <a className="link" href="https://huggingface.co/datasets/naver-clova-ix/cord-v2">
                CORD v2
              </a>
              ,{" "}
              <a className="link" href="https://creativecommons.org/licenses/by/4.0/">
                CC BY 4.0
              </a>
              , converted to JPEG
            </footer>
          </div>
        </StageProvider>
      </body>
    </html>
  );
}
