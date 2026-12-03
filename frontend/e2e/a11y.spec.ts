import AxeBuilder from "@axe-core/playwright";
import { api, demoLogin, expect, test } from "./helpers";

/** WCAG 2.1 A/AA checks (axe) on the main screens of every role: no serious or critical violation. */
async function scan(page: import("@playwright/test").Page, what: string) {
  await page.waitForTimeout(600);
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const bad = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(bad.map((v) => `${what}: ${v.id} (${v.impact}) ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

test("accessibility: sign-in pages", async ({ page }) => {
  for (const path of ["/login", "/register", "/forgot-password"]) {
    await page.goto(path);
    await scan(page, path);
  }
});

test("accessibility: patient screens", async ({ page }) => {
  await demoLogin(page, "aalia@maganty.demo");
  await api(page, "POST", "/dev/reset");
  for (const path of ["/patient", "/patient/history", "/patient/plan", "/patient/caregivers", "/patient/settings"]) {
    await page.goto(path);
    await expect(page.locator(".tabs")).toBeVisible();
    await scan(page, path);
  }
});

test("accessibility: caregiver and doctor screens", async ({ page }) => {
  await demoLogin(page, "samira@maganty.demo");
  for (const path of ["/caregiver", "/caregiver/patients", "/caregiver/invitations", "/caregiver/settings"]) {
    await page.goto(path);
    await scan(page, path);
  }
  await page.request.post("/api/auth/logout");
  await demoLogin(page, "karim@maganty.demo");
  for (const path of ["/doctor", "/doctor/plan", "/doctor/history"]) {
    await page.goto(path);
    await scan(page, path);
  }
});
