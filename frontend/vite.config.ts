import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Demo code is only reachable when MODE is "demo" (vite --mode demo). CI checks that the
// production bundle contains none of it.
export default defineConfig(({ mode }) => {
  const demo = mode === "demo";
  return {
    // The demo build is one self-contained page, so it can be opened from anywhere.
    base: demo ? "./" : "/",
    build: demo ? { outDir: "dist-demo", assetsInlineLimit: 100_000_000, cssCodeSplit: false } : undefined,
    plugins: [
      react(),
      demo && {
        name: "conifer-demo-meta",
        transformIndexHtml: (html: string) =>
          html.replace(
            "<title>Conifer Wealth</title>",
            '<title>Conifer Wealth demo</title>\n    <meta name="claude:search" content="A clickable demo of Conifer, a portfolio diversification tool for Indian investors. Visitors read how it works, learn how to download their CAS, see what a report contains, log in with a demo code and try uploading a statement and confirming holdings. Similar to a fintech landing page and onboarding flow." />',
          ),
      },
    ],
    test: {
      environment: "jsdom",
      globals: true,
      setupFiles: ["./src/test/setup.ts"],
    },
  };
});
