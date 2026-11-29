import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const base = env.VITE_ROAMSYNC_BASE ?? "/";
  if (base !== "/" && base !== "/roamsync/") throw Error("VITE_ROAMSYNC_BASE must be / or /roamsync/");
  if (base !== "/" && env.VITE_ROAMSYNC_ACCOUNTS !== "true") throw Error("The public subpath requires VITE_ROAMSYNC_ACCOUNTS=true");
  const target = new URL(env.VITE_ROAMSYNC_API_TARGET ?? "http://127.0.0.1:8000");
  if (!["http:", "https:"].includes(target.protocol) || !["127.0.0.1", "localhost", "[::1]"].includes(target.hostname)
    || target.username || target.password || target.pathname !== "/" || target.search || target.hash) {
    throw Error("VITE_ROAMSYNC_API_TARGET must be a local HTTP(S) origin");
  }
  const proxy = {
    [`${base}api`]: { target: target.origin, rewrite: (path: string) => base === "/" ? path : path.slice(base.length - 1) },
  };
  return {
    base,
    define: env.VITE_ROAMSYNC_ACCOUNTS === "true" ? {
      "import.meta.env.VITE_TRAVEL_CONTENT_CONTRACT": JSON.stringify("place-content-v1"),
      "import.meta.env.VITE_ASSISTANT_CONTEXT_CONTRACT": JSON.stringify("assistant-context-v1"),
    } : undefined,
    plugins: [react()],
    server: { host: "127.0.0.1", port: 3000, strictPort: true, proxy },
    preview: { host: "127.0.0.1", port: 3000, strictPort: true, proxy },
    test: {
      environment: "jsdom",
      // DiscoveryApp mounts a broad route tree; unrestricted file workers can
      // starve its async navigation check past Vitest's 5 s per-test budget.
      maxWorkers: 2,
      setupFiles: "./src/test/setup.ts",
      globals: true,
      include: ["src/**/*.test.{ts,tsx}"],
      css: true,
    },
  };
});
