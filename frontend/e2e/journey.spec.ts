import { answerUntil, api, expect, PW, reading, register, test, uniq } from "./helpers";

/** The full story: a new patient registers, onboards, invites a caregiver with a link; the caregiver creates an
 *  account from the link; an abnormal reading starts a check-in; the caregiver gets the pop-up and acknowledges. */
test("register -> onboarding -> invite -> caregiver accepts -> check-in -> pop-up -> acknowledge", async ({ page, browser }) => {
  test.skip(test.info().project.name === "tablet", "phone + desktop cover the journey");
  // ---- patient: register through the UI and onboard
  await page.goto("/register");
  await page.getByRole("combobox").first().selectOption("en");
  await page.locator("#name").fill("Journey Patient");
  await page.locator("#email").fill(`journey.${uniq()}@example.com`);
  await page.locator("#phone").fill("+212 611 000 001");
  await page.locator("#password").fill(PW);
  await page.locator(".check input").check();
  await page.getByRole("button", { name: "Create my account" }).click();
  await expect(page.getByText("Step 1 of 8")).toBeVisible();
  await page.locator(".onboarding form button[type=submit]").click();                      // 1 profile
  await page.getByRole("radio", { name: "English" }).click();
  await page.getByRole("button", { name: "Next" }).click();                               // 2 language
  await expect(page.getByRole("button", { name: "Next" })).toBeDisabled();                // 3 consent cannot be skipped
  await page.getByRole("radio", { name: "Yes, call 15 for me" }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Create an invite link" }).click();              // 4 caregivers
  const code = (await page.locator(".invite-share .code").innerText()).trim();
  expect(code).toMatch(/^[A-Z0-9]{4}-[A-Z0-9]{4}$/);
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Next" }).click();                               // 5 plan
  for (let i = 0; i < 3; i++) await page.getByRole("button", { name: "Not now" }).first().click();  // 6 permissions
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Start the tour" }).click();                     // 7 tour (no Skip)
  await expect(page.getByRole("button", { name: "Skip" })).toHaveCount(0);
  for (let i = 0; i < 4; i++) await page.locator(".overlay").getByRole("button", { name: "Next" }).click();
  await page.locator(".overlay").getByRole("button", { name: "Start" }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Finish" }).click();                             // 8 watch
  await expect(page).toHaveURL(/\/patient$/);

  // ---- caregiver: opens the link in another browser, creates an account = accepts
  const cg = await browser.newContext({ viewport: page.viewportSize()!, locale: "en-US" });
  const cp = await cg.newPage();
  await cp.goto(`/invite/${code.replace("-", "")}`);
  await cp.getByRole("combobox").first().selectOption("en");
  await expect(cp.getByRole("heading", { name: "Journey invites you" })).toBeVisible();
  await cp.getByRole("link", { name: "Create a caregiver account and accept" }).click();
  await cp.locator("#name").fill("Journey Caregiver");
  await cp.locator("#email").fill(`journey.cg.${uniq()}@example.com`);
  await cp.locator("#phone").fill("+212 611 000 002");
  await cp.locator("#password").fill(PW);
  await cp.locator(".check input").check();
  await cp.getByRole("button", { name: "Create my account" }).click();
  await expect(cp).toHaveURL(/\/caregiver/);
  await cp.locator("select.lang-select").selectOption("en");

  // ---- an abnormal reading -> check-in -> "tell them?" -> yes
  await reading(page, 132);
  await expect(page.locator(".choices")).toBeVisible();
  await expect(page.locator(".tabs")).toHaveCount(0);  // the check-in takes the whole screen
  const st = await answerUntil(page, "concerning", "awaiting_approval");
  expect(st.alert.state).toBe("awaiting_approval");
  await page.getByRole("button", { name: /^Yes/ }).first().click();

  // ---- the caregiver's pop-up -> details -> "I'm coming"
  await expect(cp.getByRole("alertdialog")).toBeVisible({ timeout: 20_000 });
  await cp.getByRole("button", { name: "Open alert" }).click();
  await cp.getByRole("button", { name: /I.m coming/ }).click();
  await expect(cp.getByRole("button", { name: /I'm on my way/ })).toBeVisible();
  await expect(page.getByText("Journey Caregiver is coming")).toBeVisible({ timeout: 15_000 });
  await cg.close();
});

test("emergency button: red screen, Stop cancels", async ({ page }) => {
  await register(page, "patient", {});
  await api(page, "PUT", "/me/settings", { call_consent: true });
  await api(page, "POST", "/me/onboarding/complete");
  await page.evaluate(() => { const s = JSON.parse(localStorage.getItem("maganty_session")!); s.onboarded = true; localStorage.setItem("maganty_session", JSON.stringify(s)); });
  await page.goto("/patient");
  await page.getByRole("button", { name: "Emergency 15" }).click();
  await expect(page.locator(".emergency")).toBeVisible();
  await expect(page.locator(".tabs")).toHaveCount(0);
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.getByText(/Cancelled/i)).toBeVisible();
});

test("no answer -> emergency escalation", async ({ page }) => {
  await register(page, "patient");
  await api(page, "PUT", "/me/settings", { call_consent: true });
  await api(page, "POST", "/me/onboarding/complete");
  await page.evaluate(() => { const s = JSON.parse(localStorage.getItem("maganty_session")!); s.onboarded = true; localStorage.setItem("maganty_session", JSON.stringify(s)); });
  await page.goto("/patient");
  await reading(page, 132);
  await expect(page.locator(".choices")).toBeVisible();
  await api(page, "POST", "/dev/skip?seconds=16");
  await expect(page.locator(".emergency")).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "Stop" }).click();
});
