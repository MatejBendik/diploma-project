import type { NextConfig } from "next";

const configuration: NextConfig = {
  poweredByHeader: false,
  devIndicators: false,
  agentRules: false,
  async rewrites() {
    const upstream = process.env.MAIS_LOCAL_API;
    return upstream ? [{ source: "/api/:path*", destination: upstream + "/api/:path*" }] : [];
  },
};

export default configuration;
