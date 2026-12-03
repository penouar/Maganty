/** localStorage that never throws (private mode, blocked storage): falls back to memory. */
const mem = new Map<string, string>();

export function load(key: string): string | null {
  try { return localStorage.getItem(key); } catch { return mem.get(key) ?? null; }
}

export function save(key: string, value: string | null): void {
  try {
    if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value);
  } catch {
    if (value === null) mem.delete(key); else mem.set(key, value);
  }
}

export function loadJSON<T>(key: string, fallback: T): T {
  try { const v = load(key); return v ? (JSON.parse(v) as T) : fallback; } catch { return fallback; }
}
