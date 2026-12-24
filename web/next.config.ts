import type { NextConfig } from "next";

const config: NextConfig = {
  // `agentRules` and `agentUpgrade` are off, else `next dev` writes its own AGENTS.md into the repo.
  agentRules: false,
  experimental: {
    agentUpgrade: false,
    proxyTimeout: 120_000, // local only: a vote can take longer than the 30 s that Next.js waits for the API
  },
  rewrites: async () => [
    // Local only: on Vercel, vercel.json sends /api to FastAPI before Next.js sees it.
    { source: "/api/:path*", destination: "http://127.0.0.1:8000/api/:path*" },
    // No receipt id has a %. A broken one, as in /receipt/%E0%A4%A, is a bare 500 from Next.js unless it goes to our 404.
    { source: "/(receipt|review)/(.*%.*)", destination: "/no-such-page" },
  ],
};

export default config;
