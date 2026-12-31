import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: "http://127.0.0.1:8429",
    headless: true,
    trace: "retain-on-failure",
  },
  webServer: {
    command: "uv run agentgate ui --host 127.0.0.1 --port 8429 --no-open",
    url: "http://127.0.0.1:8429/api/health",
    reuseExistingServer: !process.env.CI,
    cwd: "..",
    timeout: 60_000,
  },
});
