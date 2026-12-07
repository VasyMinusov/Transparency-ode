import { defineConfig, devices } from "@playwright/test";
import { existsSync } from "node:fs";

// Локально можно указать системный Chromium: PLAYWRIGHT_CHROMIUM_PATH=/usr/bin/chromium
// В CI Playwright использует установленный браузер.
const localChromium = "/usr/bin/chromium";
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_PATH
  ?? (existsSync(localChromium) ? localChromium : undefined);

// Отдельные порты E2E, чтобы не пересекаться с dev-сервером и чужими процессами.
const API_PORT = 8018;
const WEB_PORT = 1421;
const API_BASE = `http://127.0.0.1:${API_PORT}/api/v1`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    launchOptions: {
      executablePath,
      args: executablePath ? ["--no-sandbox"] : [],
    },
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
  ],
  webServer: [
    {
      command:
        "cd ../transparency-api && rm -f /tmp/kp-e2e.db* && " +
        `APP_DATABASE_URL=sqlite+aiosqlite:////tmp/kp-e2e.db ` +
        `uv run uvicorn app.main:app --port ${API_PORT}`,
      url: `http://127.0.0.1:${API_PORT}/health`,
      reuseExistingServer: false,
      timeout: 180_000,
    },
    {
      command: `pnpm dev --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { VITE_API_BASE: API_BASE },
    },
  ],
});
