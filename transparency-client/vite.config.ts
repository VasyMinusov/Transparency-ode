import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Tauri dev host (мобильная разработка) — опционально
const host = process.env.TAURI_DEV_HOST;

export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          react: ["react", "react-dom"],
          graph: ["d3"],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
    restoreMocks: true,
    // E2E-спеки Playwright не должны запускаться через Vitest.
    include: ["src/**/*.{test,spec}.{ts,tsx}"],
  },
  server: {
    port: 1420,
    strictPort: true,
    host: host || false,
    hmr: host ? { protocol: "ws", host, port: 1421 } : undefined,
    watch: { ignored: ["**/src-tauri/**"] },
  },
});
