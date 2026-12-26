import type { NextConfig } from "next";

const BACKEND_URL = "https://twiggy-genie-aahw.onrender.com";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` },
      { source: "/mcp", destination: `${BACKEND_URL}/mcp` },
      { source: "/mcp/:path*", destination: `${BACKEND_URL}/mcp/:path*` },
      { source: "/health", destination: `${BACKEND_URL}/health` },
    ];
  },
};

export default nextConfig;