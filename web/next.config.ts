import type { NextConfig } from "next";

const config: NextConfig = {
  // Both off, else `next dev` writes its own AGENTS.md into the repo.
  agentRules: false,
  experimental: { agentUpgrade: false },
  // Local only: on Vercel, vercel.json sends /api to FastAPI before Next.js sees it.
  rewrites: async () => [{ source: "/api/:path*", destination: "http://127.0.0.1:8000/api/:path*" }],
};

export default config;
