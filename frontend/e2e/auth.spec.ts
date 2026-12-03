import { api, demoLogin, expect, PW, register, test, uniq } from "./helpers";

test("login errors are clear and attached to the fields", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("combobox").first().selectOption("en");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.locator("#email")).toHaveAttribute("aria-invalid", "true");
  await page.locator("#email").fill("nobody@example.com");
  await page.locator("#password").fill("wrong-password-1");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Wrong email or password");
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(page.locator("#password")).toHaveAttribute("type", "text");
});

test("create account: validation, then the patient lands in onboarding", async ({ page }) => {
  await page.goto("/register");
  await page.getByRole("combobox").first().selectOption("en");
  await page.getByRole("button", { name: "Create my account" }).click();
  await expect(page.locator("#name")).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByText("Please accept the terms")).toBeVisible();
  await page.locator("#name").fill("Test Patient");
  await page.locator("#email").fill(`ui.${uniq()}@example.com`);
  await page.locator("#phone").fill("+212 611 000 000");
  await page.locator("#password").fill(PW);
  await page.locator(".check input").check();
  await page.getByRole("button", { name: "Create my account" }).click();
  await expect(page).toHaveURL(/\/patient\/welcome/);
  await expect(page.getByText("Step 1 of 8")).toBeVisible();
});

test("each role gets its own menu", async ({ page }) => {
  const cases: [string, RegExp, string[]][] = [
    ["aalia@maganty.demo", /\/patient/, ["Home", "History", "Plan", "Caregivers", "Settings"]],
    ["samira@maganty.demo", /\/caregiver/, ["Alerts", "Patients", "Invitations", "Settings"]],
    ["karim@maganty.demo", /\/doctor/, ["Patients", "Plan", "History", "Settings"]],
  ];
  await demoLogin(page, "aalia@maganty.demo");
  await api(page, "POST", "/dev/reset");  // no check-in left running (a check-in hides the menu on purpose)
  for (const [email, url, tabs] of cases) {
    await demoLogin(page, email);
    await page.goto("/");
    await expect(page).toHaveURL(url);
    if (await page.locator("select.lang-select").count()) await page.locator("select.lang-select").selectOption("en");
    await expect(page.locator(".tabs a .tab-lbl")).toHaveText(tabs);
    await expect(page.locator(".tabs a[aria-current=page]")).toHaveCount(1);
    await page.request.post("/api/auth/logout");
    await page.evaluate(() => localStorage.removeItem("maganty_session"));
  }
});

test("Arabic and Darija are right-to-left", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("combobox").first().selectOption("ar");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await page.getByRole("combobox").first().selectOption("darija");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await page.getByRole("combobox").first().selectOption("fr");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
});

test("offline banner", async ({ page, context }) => {
  await register(page, "caregiver");
  await page.goto("/caregiver");
  await expect(page.locator(".tabs")).toBeVisible();
  await context.setOffline(true);
  await page.evaluate(() => window.dispatchEvent(new Event("offline")));
  await expect(page.locator(".offline")).toBeVisible();
  await context.setOffline(false);
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(page.locator(".offline")).toHaveCount(0);
});
