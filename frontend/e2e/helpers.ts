import { test as base, expect, type APIRequestContext, type Page } from "@playwright/test";

/** Every test fails if the page logs a console error or throws. */
export const test = base.extend<{ errors: string[] }>({
  errors: [async ({ page }, use) => {
    const errors: string[] = [];
    page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(String(e)));
    await use(errors);
    expect(errors, "console errors").toEqual([]);
  }, { auto: true }],
});
export { expect };

export const uniq = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
export const PW = "e2e-pass-12345";

/** An access token for the page's signed-in user (the refresh cookie lives in the browser context). */
export async function token(page: Page): Promise<string> {
  const r = await page.request.post("/api/auth/refresh");
  expect(r.ok()).toBeTruthy();
  return (await r.json()).access_token;
}

export async function api(page: Page, method: string, path: string, data?: unknown) {
  const t = await token(page);
  const r = await page.request.fetch(`/api${path}`, { method, data, headers: { Authorization: `Bearer ${t}` } });
  return { status: r.status(), body: r.status() === 204 ? null : await r.json().catch(() => null) };
}

/** Sign the browser in with an API answer (register / demo-login): cookie from the response + the app's session. */
async function adopt(page: Page, tok: { role: string; user_id: number; name: string; onboarded: boolean; language: string }) {
  await page.goto("/login");
  await page.evaluate((s) => {
    localStorage.setItem("maganty_session", JSON.stringify({ role: s.role, userId: s.user_id, name: s.name, onboarded: s.onboarded, language: s.language }));
    localStorage.setItem("maganty_lang", s.language);
    localStorage.setItem("maganty_tutorial_done", "1");
  }, tok);
}

export async function register(page: Page, role: "patient" | "caregiver" | "doctor", extra: Record<string, unknown> = {}) {
  const email = `${role}.${uniq()}@example.com`;
  const r = await page.request.post("/api/auth/register", { data: {
    role, name: `${role[0].toUpperCase()}${role.slice(1)} ${uniq().slice(0, 4)}`, email, phone: "+212 600 000 000",
    password: PW, language: "en", accept_terms: true, ...extra } });
  expect(r.status(), await r.text()).toBe(201);
  const tok = await r.json();
  await adopt(page, tok);
  return { email, ...tok };
}

/** A patient ready to use: onboarded, consent answered, English. */
export async function readyPatient(page: Page, consent = true) {
  const p = await register(page, "patient");
  await api(page, "PUT", "/me/settings", { call_consent: consent });
  await api(page, "POST", "/me/onboarding/complete");
  await page.evaluate(() => { const s = JSON.parse(localStorage.getItem("maganty_session")!); s.onboarded = true; localStorage.setItem("maganty_session", JSON.stringify(s)); });
  return p;
}

export async function demoLogin(page: Page, email: string) {
  const r = await page.request.post("/api/auth/demo-login", { data: { email } });
  expect(r.status()).toBe(200);
  const tok = await r.json();
  await adopt(page, { ...tok, language: "en" });
  await api(page, "PUT", "/auth/me", { language: "en" });
  return tok;
}

/** Answer the current question by meaning (the mock's questions vary per patient). */
export async function answerUntil(page: Page, intent: "reassuring" | "concerning", state: string, max = 6) {
  for (let i = 0; i < max; i++) {
    const s = (await api(page, "GET", "/alerts/state")).body;
    if (s.alert && s.alert.state === state) return s;
    if (!s.alert || s.alert.state !== "asking" || !s.alert.question) { await page.waitForTimeout(400); continue; }
    await api(page, "POST", "/dev/autoanswer", { intent });
  }
  return (await api(page, "GET", "/alerts/state")).body;
}

export async function reading(page: Page, hr: number, ox = 97) {
  return api(page, "POST", "/dev/reading", { heart_rate: hr, oxygen: ox, fast_forward: true });
}

export const unusedRequest = (r: APIRequestContext) => r;  // keep the type import used
