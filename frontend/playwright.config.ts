import { defineConfig, devices } from "@playwright/test";

/** Browser end-to-end tests against a running Maganty (default http://localhost:8000, dev tools + demo data on).
 *  Locally: PW_CHANNEL=chrome uses the installed Chrome. CI: `npx playwright install chromium`. */
export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,  // one server, shared demo data: run one test at a time
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL: process.env.BASE_URL || "http://localhost:8000",
    channel: process.env.PW_CHANNEL || undefined,
    trace: "retain-on-failure",
    actionTimeout: 10_000,
    screenshot: "only-on-failure",
    locale: "en-US",
    timezoneId: "Africa/Casablanca",
  },
  projects: [
    { name: "phone", use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 } } },
    { name: "tablet", use: { viewport: { width: 768, height: 1024 }, isMobile: false, hasTouch: true } },
    { name: "desktop", use: { viewport: { width: 1280, height: 860 } } },
  ],
});
