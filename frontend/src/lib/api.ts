import { load, save } from "./storage";

export type Role = "patient" | "caregiver" | "doctor";
/** What the app remembers between visits. The access token is NOT stored (memory only); the refresh token lives in
 *  an httpOnly cookie that JavaScript cannot read. */
export type Session = { role: Role; userId: number; name: string; onboarded: boolean; language: string };
export type TokenOut = { access_token: string; role: Role; user_id: number; name: string; language: string; onboarded: boolean };

const KEY = "maganty_session";
let accessToken: string | null = null;

export class ApiError extends Error {
  constructor(public status: number, message: string, public retryAfter: number | null = null) { super(message); }
}

export function getSession(): Session | null {
  try {
    const s = load(KEY);
    if (!s) return null;
    const v = JSON.parse(s) as Partial<Session> & { token?: string };
    if (!v.role || !v.userId) return null;
    return { role: v.role, userId: v.userId, name: v.name || "", onboarded: v.onboarded ?? true, language: v.language || "darija" };
  } catch { return null; }
}

export function setSession(s: Session | null): void {
  save(KEY, s ? JSON.stringify(s) : null);
  if (!s) accessToken = null;
}

/** Store a sign-in / refresh answer. */
export function applyToken(r: TokenOut): Session {
  accessToken = r.access_token;
  const s: Session = { role: r.role, userId: r.user_id, name: r.name, onboarded: r.onboarded, language: r.language };
  setSession(s);
  return s;
}

function endSession() {
  setSession(null);
  window.dispatchEvent(new Event("maganty:logout"));
}

// ---------------------------------------------------------------- online / offline status (visible banner)
type Listener = (online: boolean) => void;
const listeners = new Set<Listener>();
let online = typeof navigator === "undefined" ? true : navigator.onLine;
function setOnline(v: boolean) {
  if (v === online) return;
  online = v;
  listeners.forEach((l) => l(v));
}
export function onOnlineChange(l: Listener): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}
export const isOnline = () => online;
if (typeof window !== "undefined") {
  window.addEventListener("online", () => setOnline(true));
  window.addEventListener("offline", () => setOnline(false));
}

// ---------------------------------------------------------------- silent refresh
type RefreshResult = "ok" | "ended" | "offline";
let refreshing: Promise<RefreshResult> | null = null;

async function doRefresh(): Promise<RefreshResult> {
  let r: Response;
  try {
    r = await fetch("/api/auth/refresh", { method: "POST", credentials: "same-origin" });
  } catch {
    setOnline(false);
    return "offline";  // no network: keep the session, never sign a patient out because of a dead connection
  }
  setOnline(true);
  if (r.status === 401) return "ended";
  if (!r.ok) return "offline";
  const before = getSession();
  const s = applyToken(await r.json());
  if (before && before.userId !== s.userId) window.location.reload();  // another tab signed in as someone else
  return "ok";
}

/** One refresh at a time per tab, and across tabs (Web Locks), so the rotating cookie is never used twice. */
export function refreshAccess(): Promise<RefreshResult> {
  if (!refreshing) {
    const run = () => doRefresh();
    const locks = (navigator as Navigator & { locks?: { request: (n: string, cb: () => Promise<RefreshResult>) => Promise<RefreshResult> } }).locks;
    refreshing = (locks ? locks.request("maganty-refresh", run) : run()).finally(() => { refreshing = null; });
  }
  return refreshing;
}

function errorText(data: unknown, status: number): string {
  const d = (data as { detail?: unknown } | null)?.detail;
  if (Array.isArray(d)) return d.map((x: { loc?: string[]; msg?: string }) => (x.loc ? x.loc[x.loc.length - 1] + ": " : "") + x.msg).join(". ");
  if (typeof d === "string") return d;
  return `HTTP ${status}`;
}

/** Field-level validation errors from the server: { fieldName: message }. */
export function fieldErrors(e: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (e instanceof ApiError && e.status === 422) {
    for (const part of e.message.split(". ")) {
      const m = /^(\w+): (.*)$/.exec(part);
      if (m) out[m[1]] = m[2].replace(/^Value error, /, "");
    }
  }
  return out;
}

/** All API calls go through here: /api prefix, bearer token (refreshed when needed), JSON, errors, offline detection. */
export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; auth?: boolean } = {}): Promise<T> {
  const authed = opts.auth !== false && getSession() !== null;
  if (authed && !accessToken) {
    const r = await refreshAccess();
    if (r === "ended") { endSession(); throw new ApiError(401, "auth"); }
    if (r === "offline") throw new ApiError(0, "offline");
  }
  const send = () => fetch("/api" + path, {
    method: opts.method || "GET",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(authed && accessToken ? { Authorization: "Bearer " + accessToken } : {}) },
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
  });
  let r: Response;
  try {
    r = await send();
    if (r.status === 401 && authed) {  // access token expired (15 min) - e.g. in the middle of a check-in
      const rr = await refreshAccess();
      if (rr === "ended") { endSession(); throw new ApiError(401, "auth"); }
      if (rr === "offline") throw new ApiError(0, "offline");
      r = await send();
      if (r.status === 401) { endSession(); throw new ApiError(401, "auth"); }
    }
  } catch (e) {
    if (e instanceof ApiError) throw e;
    setOnline(false);
    throw new ApiError(0, "offline");
  }
  setOnline(true);
  const data = r.status === 204 ? null : await r.json().catch(() => null);
  const ra = Number(r.headers.get("Retry-After"));
  if (!r.ok) throw new ApiError(r.status, errorText(data, r.status), Number.isFinite(ra) && ra > 0 ? ra : null);
  return data as T;
}

/** Sign out on this device (revokes the refresh cookie on the server). */
export async function serverLogout(): Promise<void> {
  try { await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" }); } catch { /* offline: cookie expires anyway */ }
  setSession(null);
}
