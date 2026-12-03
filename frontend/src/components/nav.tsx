import { useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { useI18n } from "../i18n";
import { api } from "../lib/api";
import { getDisplay, setDisplay, type TextSize } from "../lib/display";
import { useToast } from "./ui";

export type Tab = { to: string; label: string; icon: string; badge?: number; end?: boolean };

/** App frame for every role: header, then a bottom tab bar (phones) or a side navigation (tablet / desktop).
 *  The active tab is highlighted (aria-current). `showNav=false` hides it (check-in in progress, onboarding). */
export function NavShell({ header, tabs, showNav = true, children, overlay }: {
  header: ReactNode; tabs: Tab[]; showNav?: boolean; children: ReactNode; overlay?: ReactNode;
}) {
  const { t } = useI18n();
  return (
    <div className={`app shell ${showNav ? "has-nav" : ""}`}>
      {header}
      <div className="shell-body">
        {showNav && (
          <nav className="tabs" aria-label={t("navLabel")}>
            {tabs.map((tb) => (
              <NavLink key={tb.to} to={tb.to} end={tb.end} className={({ isActive }) => `tab ${isActive ? "on" : ""}`}>
                <span className="tab-ico" aria-hidden="true">{tb.icon}{tb.badge ? <span className="n">{tb.badge}</span> : null}</span>
                <span className="tab-lbl">{tb.label}</span>
                {tb.badge ? <span className="sr-only"> ({tb.badge})</span> : null}
              </NavLink>
            ))}
          </nav>
        )}
        <main className="main">{children}</main>
      </div>
      {overlay}
    </div>
  );
}

/** Text size + high contrast (Settings, every role). */
export function DisplaySettings() {
  const { t } = useI18n();
  const [d, setD] = useState(getDisplay);
  const set = (p: Partial<{ text: TextSize; contrast: boolean }>) => { setDisplay(p); setD(getDisplay()); };
  return (
    <section className="card" aria-labelledby="disp-h">
      <h2 id="disp-h">{t("display")}</h2>
      <div className="field" role="radiogroup" aria-label={t("textSize")}>
        <span className="lbl">{t("textSize")}</span>
        <div className="row">
          {(["normal", "large", "xl"] as TextSize[]).map((x) => (
            <button key={x} type="button" role="radio" aria-checked={d.text === x} className={`btn ${d.text === x ? "primary" : ""}`}
              onClick={() => set({ text: x })}>{t(`ts_${x}`)}</button>
          ))}
        </div>
      </div>
      <label className="switch">{t("contrast")}<input type="checkbox" checked={d.contrast} onChange={(e) => set({ contrast: e.target.checked })} /></label>
    </section>
  );
}

/** Sends a real notification through the server to this account, and shows it as a system notification if allowed. */
export function TestNotification() {
  const { t } = useI18n();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try {
      await api("/notifications/test", { method: "POST" });
      if ("Notification" in window && Notification.permission === "granted") {
        try { new Notification(t("testTitle"), { body: t("testSent") }); } catch { /* some browsers need a service worker */ }
      }
      toast(t("testSent"), "ok");
    } catch { toast(t("errGeneric"), "error"); } finally { setBusy(false); }
  };
  return <button type="button" className={`btn block ${busy ? "busy" : ""}`} disabled={busy} onClick={send}>🔔 {t("testNotif")}</button>;
}
