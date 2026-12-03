import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError, onOnlineChange } from "../lib/api";
import { loadJSON, save } from "../lib/storage";
import { useI18n, type Key } from "../i18n";

/** Developer tool (DEV_TOOLS only): behaves like a real watch - it posts to the REAL /readings endpoint every 5 s,
 * so the rules check runs exactly as in production (e.g. a fast heart rate must last 30 s before a check-in). */
export type Mode = "normal" | "fast" | "slow" | "oxygen" | "fall";
export const MODES: Mode[] = ["normal", "fast", "slow", "oxygen", "fall"];
const INTERVAL_MS = 5000;
const jitter = (a: number, b: number) => Math.round(a + Math.random() * (b - a));
function sample(mode: Mode): { heart_rate: number; oxygen: number } {
  switch (mode) {
    case "fast": return { heart_rate: jitter(128, 142), oxygen: jitter(95, 98) };
    case "slow": return { heart_rate: jitter(34, 38), oxygen: jitter(95, 98) };
    case "oxygen": return { heart_rate: jitter(84, 96), oxygen: jitter(85, 89) };
    default: return { heart_rate: jitter(66, 78), oxygen: jitter(96, 99) };
  }
}

type Ctx = { mode: Mode | null; last: { heart_rate: number; oxygen: number } | null; connect: (m: Mode) => void; disconnect: () => void;
  queued: number };
const WatchCtx = createContext<Ctx>({ mode: null, last: null, connect: () => {}, disconnect: () => {}, queued: 0 });

// Phase F: readings taken while offline are kept on the phone (with their real time) and sent when back online
type Queued = { heart_rate: number; oxygen: number; measured_at: string; event?: "fall" };
const QUEUE = "maganty_watch_queue";
const MAX_QUEUE = 500;
export const useWatch = () => useContext(WatchCtx);

export function WatchProvider({ enabled, children }: { enabled: boolean; children: ReactNode }) {
  const [mode, setMode] = useState<Mode | null>(() => (enabled ? loadJSON<Mode | null>("maganty_watch_mode", null) : null));
  const [last, setLast] = useState<{ heart_rate: number; oxygen: number } | null>(null);
  const fallSent = useRef(false);
  const [queued, setQueued] = useState(() => loadJSON<Queued[]>(QUEUE, []).length);
  const flushing = useRef(false);

  const flush = async () => {  // oldest first; stop at the first failure (still offline)
    if (flushing.current) return;
    flushing.current = true;
    try {
      let q = loadJSON<Queued[]>(QUEUE, []);
      while (q.length) {
        try { await api("/readings", { method: "POST", body: q[0] }); }
        catch (e) { if (e instanceof ApiError && e.status === 0) break; }  // other errors (e.g. too old): drop it
        q = q.slice(1);
        save(QUEUE, q.length ? JSON.stringify(q) : null);
        setQueued(q.length);
      }
    } finally { flushing.current = false; }
  };
  useEffect(() => onOnlineChange((on) => { if (on) flush(); }), []);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!enabled || !mode) return;
    fallSent.current = false;
    const send = async () => {
      const r = sample(mode);
      const fall = mode === "fall" && !fallSent.current;  // one fall event, then normal readings
      fallSent.current = fallSent.current || fall;
      const body = { ...r, ...(fall ? { event: "fall" as const } : {}) };
      try {
        const res = await api<{ remeasure?: boolean }>("/readings", { method: "POST", body });
        setLast(r);
        if (loadJSON<Queued[]>(QUEUE, []).length) flush();
        if (res.remeasure) window.setTimeout(send, 1500);  // an odd value: measure again right away
      } catch (e) {
        if (e instanceof ApiError && e.status === 0) {  // offline: keep it with its real time
          const q = [...loadJSON<Queued[]>(QUEUE, []), { ...body, measured_at: new Date().toISOString() }].slice(-MAX_QUEUE);
          save(QUEUE, JSON.stringify(q));
          setQueued(q.length);
        }
      }
    };
    send();
    const id = window.setInterval(send, INTERVAL_MS);
    return () => window.clearInterval(id);
  }, [enabled, mode]);

  const connect = (m: Mode) => { setMode(m); save("maganty_watch_mode", JSON.stringify(m)); };
  const disconnect = () => { setMode(null); save("maganty_watch_mode", null); };
  return <WatchCtx.Provider value={{ mode: enabled ? mode : null, last, connect, disconnect, queued }}>{children}</WatchCtx.Provider>;
}

export function WatchScreen() {
  const { t } = useI18n();
  const { mode, last, connect, disconnect } = useWatch();
  return (
    <>
      <h1 className="status-title">⌚ {t("watchTitle")}</h1>
      <p className="status-sub">{t("watchSub")}</p>
      <div className="card" role="radiogroup" aria-label={t("watchTitle")}>
        {MODES.map((m) => (
          <button key={m} type="button" role="radio" aria-checked={mode === m}
            className={`btn block ${mode === m ? "accent" : ""}`} onClick={() => connect(m)}>
            {t(`mode_${m}` as Key)}
          </button>
        ))}
      </div>
      <p className="notice info" aria-live="polite">
        {mode ? t("watchOn", { m: t(`mode_${mode}` as Key) }) : t("watchOff")}
        {last ? <><br />{t("watchLast", { hr: last.heart_rate, ox: last.oxygen })}</> : null}
      </p>
      {mode && <button type="button" className="btn block" onClick={disconnect}>{t("watchStop")}</button>}
    </>
  );
}
