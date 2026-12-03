import { useEffect, useRef, useState } from "react";

/** Calls fn now and every `ms` while mounted. Faster when the tab is visible; keeps a slow pace in background. */
export function usePoll(fn: () => Promise<unknown> | void, ms: number, deps: unknown[] = []): void {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    let stop = false;
    let timer: number | undefined;
    const run = async () => {
      try { await ref.current(); } catch { /* the caller shows its own errors */ }
      if (!stop) timer = window.setTimeout(run, document.hidden ? Math.max(ms, 5000) : ms);
    };
    run();
    const onVis = () => { if (!document.hidden) { window.clearTimeout(timer); run(); } };
    document.addEventListener("visibilitychange", onVis);
    return () => { stop = true; window.clearTimeout(timer); document.removeEventListener("visibilitychange", onVis); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}

/** A countdown driven by the server's seconds_left. `key` identifies the wait (a new key starts a new bar). */
export function useCountdown(secondsLeft: number | null | undefined, key: string): { left: number; fraction: number } | null {
  const [now, setNow] = useState(() => Date.now());
  const state = useRef<{ key: string; deadline: number; total: number } | null>(null);
  if (secondsLeft != null) {
    const deadline = Date.now() + secondsLeft * 1000;
    const st = state.current;
    if (!st || st.key !== key) state.current = { key, deadline, total: Math.max(1, secondsLeft) };
    else state.current = { key, deadline, total: Math.max(st.total, secondsLeft, 1) };
  }
  useEffect(() => {
    if (secondsLeft == null) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [secondsLeft, key]);
  if (secondsLeft == null || !state.current) return null;
  const left = Math.max(0, Math.ceil((state.current.deadline - now) / 1000));
  return { left, fraction: Math.min(1, left / state.current.total) };
}
