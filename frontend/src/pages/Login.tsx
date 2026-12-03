import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { useI18n, type Key } from "../i18n";
import { api, ApiError } from "../lib/api";
import { takeNotice, useSession } from "../lib/session";
import type { DemoAccount } from "../lib/types";
import { AuthShell, Field, PasswordField } from "../components/forms";

export function authError(err: unknown, t: (k: Key, v?: Record<string, string | number>) => string): string {
  if (!(err instanceof ApiError)) return t("errGeneric");
  if (err.status === 0) return t("errNetwork");
  if (err.status === 401) return t("errWrong");
  if (err.status === 423) return t("errLocked", { m: Math.max(1, Math.ceil((err.retryAfter ?? 900) / 60)) });
  if (err.status === 429) return t("errTooMany");
  if (err.status === 403) return t("errDemoOff");
  return t("errGeneric");
}

const ICON: Record<DemoAccount["role"], string> = { patient: "♥", caregiver: "🤝", doctor: "🩺" };

export default function Login() {
  const { t } = useI18n();
  const { login, demoLogin, config } = useSession();
  const stateNotice = (useLocation().state as { notice?: string } | null)?.notice;
  const [notice] = useState(() => stateNotice ?? takeNotice());
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [fieldErr, setFieldErr] = useState<{ email?: string; password?: string }>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [demos, setDemos] = useState<DemoAccount[]>([]);
  const emailRef = useRef<HTMLInputElement>(null), pwRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!config?.demo_accounts) return;
    api<DemoAccount[]>("/auth/demo-accounts", { auth: false }).then(setDemos).catch(() => setDemos([]));
  }, [config?.demo_accounts]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const fe = { email: email.trim() ? undefined : t("errRequired"), password: password ? undefined : t("errRequired") };
    setFieldErr(fe);
    if (fe.email) return emailRef.current?.focus();
    if (fe.password) return pwRef.current?.focus();
    setBusy("form"); setError(null);
    try { await login(email.trim(), password); }
    catch (err) { setError(authError(err, t)); }
    finally { setBusy(null); }
  };

  const demo = async (d: DemoAccount) => {
    setBusy(d.email); setError(null);
    try { await demoLogin(d.email); } catch (err) { setError(authError(err, t)); } finally { setBusy(null); }
  };

  return (
    <AuthShell>
      <form className="card" onSubmit={submit} noValidate>
        <h1 className="status-title">{t("signInTitle")}</h1>
        {notice && <p className="notice info" role="status">{t(notice as Key)}</p>}
        <Field ref={emailRef} id="email" label={t("email")} type="email" autoComplete="username" inputMode="email" dir="ltr"
          value={email} onChange={setEmail} error={fieldErr.email} />
        <PasswordField ref={pwRef} id="password" label={t("password")} value={password} onChange={setPassword} error={fieldErr.password} />
        {error && <p className="notice red" role="alert">{error}</p>}
        <button type="submit" className={`btn big primary ${busy === "form" ? "busy" : ""}`} disabled={!!busy}>{t("signInBtn")}</button>
        <Link className="link" to="/forgot-password">{t("forgotPw")}</Link>
      </form>
      <div className="card">
        <p className="lead">{t("noAccount")}</p>
        <Link className="btn block" to="/register">{t("createAccount")}</Link>
      </div>
      {demos.length > 0 && (
        <section className="card" aria-labelledby="demo-h">
          <h2 id="demo-h">{t("demoTitle")}</h2>
          {(() => {
            const btn = (d: DemoAccount) => (
              <button key={d.email} type="button" className={`btn demo ${busy === d.email ? "busy" : ""}`} disabled={!!busy} onClick={() => demo(d)}>
                <span className="demo-ico" aria-hidden="true">{ICON[d.role]}</span>
                <span className="demo-txt"><b>{d.name}</b><span>{t(`role_${d.role}` as Key)} · {t(`demo_${d.about}` as Key)}</span></span>
              </button>
            );
            // the five main accounts first; the extra patient profiles (different histories) behind "more"
            const main = demos.filter((d) => ["aalia", "youssef", "samira", "samir", "karim"].includes(d.about));
            const more = demos.filter((d) => !main.includes(d));
            return (
              <>
                <div className="demo-list">{main.map(btn)}</div>
                {more.length > 0 && (
                  <details className="demo-more">
                    <summary>{t("demoMore", { n: more.length })}</summary>
                    <div className="demo-list">{more.map(btn)}</div>
                  </details>
                )}
              </>
            );
          })()}
          <p className="hint">{t("demoNote")}</p>
        </section>
      )}
      <p className="notice">{t("prototype")}</p>
    </AuthShell>
  );
}
