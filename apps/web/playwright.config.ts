import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL: "http://127.0.0.1:3101",
    headless: true,
    launchOptions: {
      executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
    },
  },
  workers: 1,
  reporter: "list",
  webServer: [
    {
      command: "../../.venv/bin/python ../../scripts/e2e_api.py",
      url: "http://127.0.0.1:8101/api/health",
      reuseExistingServer: false,
    },
    {
      command:
        "NEXT_DIST_DIR=.next-e2e API_ORIGIN=http://127.0.0.1:8101 npm run dev -- --port 3101",
      url: "http://127.0.0.1:3101",
      reuseExistingServer: false,
      timeout: 120000,
    },
  ],
});
