import type { NextConfig } from "next";

const config: NextConfig = {
  // Both off, else `next dev` writes its own AGENTS.md into the repo.
  agentRules: false,
  experimental: { agentUpgrade: false },
  rewrites: async () => [
    // Local only: on Vercel, vercel.json sends /api to FastAPI before Next.js sees it.
    { source: "/api/:path*", destination: "http://127.0.0.1:8000/api/:path*" },
    // No receipt id has a %. A broken one, as in /receipt/%E0%A4%A, is a bare 500 from Next.js unless it goes to our 404.
    { source: "/(receipt|review)/(.*%.*)", destination: "/no-such-page" },
  ],
};

export default config;
