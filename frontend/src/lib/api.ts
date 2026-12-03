import { load, save } from "./storage";

export type Role = "patient" | "caregiver" | "doctor";
export type Session = { token: string; role: Role; userId: number; name: string };

const KEY = "maganty_session";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export function getSession(): Session | null {
  try { const s = load(KEY); return s ? (JSON.parse(s) as Session) : null; } catch { return null; }
}

export function setSession(s: Session | null): void {
  save(KEY, s ? JSON.stringify(s) : null);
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

function errorText(data: unknown, status: number): string {
  const d = (data as { detail?: unknown } | null)?.detail;
  if (Array.isArray(d)) return d.map((x: { loc?: string[]; msg?: string }) => (x.loc ? x.loc[x.loc.length - 1] + ": " : "") + x.msg).join(". ");
  if (typeof d === "string") return d;
  return `HTTP ${status}`;
}

/** All API calls go through here: /api prefix, bearer token, JSON, friendly errors, offline detection. */
export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; auth?: boolean } = {}): Promise<T> {
  const s = opts.auth === false ? null : getSession();
  let r: Response;
  try {
    r = await fetch("/api" + path, {
      method: opts.method || "GET",
      headers: { "Content-Type": "application/json", ...(s ? { Authorization: "Bearer " + s.token } : {}) },
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
    });
  } catch {
    setOnline(false);
    throw new ApiError(0, "offline");
  }
  setOnline(true);
  if (r.status === 401 && s) {
    setSession(null);
    window.dispatchEvent(new Event("maganty:logout"));
    throw new ApiError(401, "auth");
  }
  const data = r.status === 204 ? null : await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, errorText(data, r.status));
  return data as T;
}
