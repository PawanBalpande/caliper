import path from "node:path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Without this, Turbopack's workspace-root inference picks up an
  // unrelated lockfile at /Users/.../package-lock.json (outside this repo
  // entirely) and tries to walk up past it, which hits a permissions wall
  // reading the parent Desktop directory. Pin it to this project instead.
  turbopack: {
    root: path.join(__dirname),
  },
  // Minimal, self-contained production server for the Docker image —
  // node_modules pruned to only what's actually required at runtime.
  output: "standalone",
};

export default nextConfig;
