import { forwardRef, useState, type ReactNode } from "react";
import { useI18n } from "../i18n";
import { LangSelect } from "./ui";

/** Same rule as the server (app/security.py password_problem). */
export function passwordChecks(pw: string) {
  return { len: pw.length >= 10, letter: /\p{L}/u.test(pw), digit: /\d/.test(pw) };
}
export const passwordOk = (pw: string) => Object.values(passwordChecks(pw)).every(Boolean) && new TextEncoder().encode(pw).length <= 72;
export const emailOk = (e: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e.trim());
export const phoneOk = (p: string) => /^\+?[0-9][0-9 ().-]{5,30}$/.test(p.trim());

type FieldProps = {
  id: string; label: string; value: string; onChange: (v: string) => void; error?: string | null; hint?: string;
  type?: string; autoComplete?: string; inputMode?: "email" | "tel" | "text"; dir?: "ltr" | "rtl" | "auto";
};

/** Labelled input with its hint and error (announced, and linked with aria-describedby). */
export const Field = forwardRef<HTMLInputElement, FieldProps>(function Field(
  { id, label, value, onChange, error, hint, type = "text", autoComplete, inputMode, dir }, ref) {
  const desc = [hint ? id + "-hint" : "", error ? id + "-err" : ""].filter(Boolean).join(" ") || undefined;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {hint && <span id={id + "-hint"} className="hint">{hint}</span>}
      <input ref={ref} id={id} className="input" type={type} value={value} autoComplete={autoComplete} inputMode={inputMode} dir={dir}
        aria-invalid={error ? true : undefined} aria-describedby={desc} onChange={(e) => onChange(e.target.value)} />
      {error && <span id={id + "-err"} className="field-error" role="alert">{error}</span>}
    </div>
  );
});

export const PasswordField = forwardRef<HTMLInputElement, Omit<FieldProps, "type"> & { rules?: boolean }>(function PasswordField(
  { id, label, value, onChange, error, autoComplete = "current-password", rules }, ref) {
  const { t } = useI18n();
  const [show, setShow] = useState(false);
  const desc = [rules ? id + "-rules" : "", error ? id + "-err" : ""].filter(Boolean).join(" ") || undefined;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="pw">
        <input ref={ref} id={id} className="input" type={show ? "text" : "password"} autoComplete={autoComplete} value={value} dir="ltr"
          aria-invalid={error ? true : undefined} aria-describedby={desc} onChange={(e) => onChange(e.target.value)} />
        <button type="button" className="btn icon" aria-pressed={show} aria-label={show ? t("hidePw") : t("showPw")} onClick={() => setShow(!show)}>{show ? "🙈" : "👁"}</button>
      </div>
      {rules && <PasswordRules id={id + "-rules"} pw={value} />}
      {error && <span id={id + "-err"} className="field-error" role="alert">{error}</span>}
    </div>
  );
});

function PasswordRules({ id, pw }: { id: string; pw: string }) {
  const { t } = useI18n();
  const c = passwordChecks(pw);
  const row = (ok: boolean, label: string) => <li className={ok ? "ok" : ""}><span aria-hidden="true">{ok ? "✓" : "○"}</span> {label}</li>;
  return (
    <div id={id} className="rules">
      <span>{t("pwRules")}</span>
      <ul>{row(c.len, t("pwLen"))}{row(c.letter, t("pwLetter"))}{row(c.digit, t("pwDigit"))}</ul>
    </div>
  );
}

/** Page frame for the signed-out pages: brand, language switch, centred card. */
export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <div className="app">
      <header className="top"><div className="who"><b>♥ Maganty</b></div><LangSelect /></header>
      <main className="main center auth">{children}</main>
    </div>
  );
}
