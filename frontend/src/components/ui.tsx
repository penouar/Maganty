import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { isOnline, onOnlineChange } from "../lib/api";
import { LANGS, isLang, useI18n } from "../i18n";

// ------------------------------------------------------------------ toasts (short, non-blocking feedback)
type Toast = { id: number; text: string; kind: "info" | "ok" | "warn" | "error" };
const ToastCtx = createContext<(text: string, kind?: Toast["kind"]) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((text: string, kind: Toast["kind"] = "info") => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, text, kind }]);
    window.setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 5000);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`} role={t.kind === "error" ? "alert" : "status"}>{t.text}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

// ------------------------------------------------------------------ offline banner (always visible when offline)
export function OfflineBanner() {
  const { t } = useI18n();
  const [online, setOnline] = useState(isOnline());
  useEffect(() => onOnlineChange(setOnline), []);
  if (online) return null;
  return <div className="offline" role="status"><span aria-hidden="true">⚠</span> {t("offline")}</div>;
}

// ------------------------------------------------------------------ language picker
export function LangSelect({ id, onChange }: { id?: string; onChange?: (l: string) => void }) {
  const { lang, setLang, t } = useI18n();
  return (
    <select id={id} className={id ? "input" : "lang-select"} aria-label={id ? undefined : t("lang")} value={lang}
      onChange={(e) => { if (isLang(e.target.value)) { setLang(e.target.value); onChange?.(e.target.value); } }}>
      {LANGS.map((l) => <option key={l.code} value={l.code} lang={l.code === "darija" ? "ar-MA" : l.code}>{l.label}</option>)}
    </select>
  );
}

// ------------------------------------------------------------------ countdown bar
export function Bar({ fraction, tone = "accent" }: { fraction: number; tone?: "accent" | "red" | "amber" }) {
  return <div className={`bar ${tone}`} aria-hidden="true"><i style={{ width: `${Math.round(fraction * 100)}%` }} /></div>;
}

// ------------------------------------------------------------------ the big status circle
export function StatusCircle({ tone, icon, label, sub }: { tone: "green" | "orange" | "red" | "grey"; icon: string; label: string; sub?: string }) {
  return (
    <div className="status">
      <div className={`circle ${tone}`} aria-hidden="true"><span>{icon}</span></div>
      <h1 className="status-title">{label}</h1>
      {sub ? <p className="status-sub">{sub}</p> : null}
    </div>
  );
}

export function timeAgo(iso: string, lang: string): string {
  const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  const rtf = new Intl.RelativeTimeFormat(lang === "darija" ? "ar-MA" : lang, { numeric: "auto" });
  if (s < 45) return rtf.format(0, "second");
  if (s < 3600) return rtf.format(-Math.round(s / 60), "minute");
  if (s < 86400) return rtf.format(-Math.round(s / 3600), "hour");
  return new Date(iso).toLocaleDateString(lang === "darija" ? "ar-MA" : lang);
}
