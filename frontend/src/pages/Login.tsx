import { useRef, useState, type FormEvent } from "react";
import { useI18n } from "../i18n";
import { ApiError } from "../lib/api";
import { useSession } from "../lib/session";
import { LangSelect } from "../components/ui";

/** Basic sign-in (Phase B adds create account, forgot password and the demo-account buttons). */
export default function Login() {
  const { t } = useI18n();
  const { login } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErr, setFieldErr] = useState<{ email?: boolean; password?: boolean }>({});
  const [busy, setBusy] = useState(false);
  const emailRef = useRef<HTMLInputElement>(null), pwRef = useRef<HTMLInputElement>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const fe = { email: !email.trim(), password: !password };
    setFieldErr(fe);
    if (fe.email) return emailRef.current?.focus();
    if (fe.password) return pwRef.current?.focus();
    setBusy(true); setError(null);
    try { await login(email.trim(), password); }
    catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? t("errWrong") : err instanceof ApiError && err.status === 0 ? t("errNetwork") : t("errGeneric"));
    } finally { setBusy(false); }
  };

  return (
    <div className="app">
      <header className="top"><div className="who"><b>♥ Maganty</b></div><LangSelect /></header>
      <main className="main center">
        <form className="card" onSubmit={submit} noValidate style={{ gap: 18, padding: 22 }}>
          <h1 className="status-title">{t("signInTitle")}</h1>
          <div className="field">
            <label htmlFor="email">{t("email")}</label>
            <input ref={emailRef} id="email" className="input" type="email" autoComplete="username" inputMode="email" value={email}
              aria-invalid={fieldErr.email || undefined} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="password">{t("password")}</label>
            <div className="pw">
              <input ref={pwRef} id="password" className="input" type={show ? "text" : "password"} autoComplete="current-password" value={password}
                aria-invalid={fieldErr.password || undefined} onChange={(e) => setPassword(e.target.value)} />
              <button type="button" className="btn icon" aria-pressed={show} aria-label={show ? t("hidePw") : t("showPw")} onClick={() => setShow(!show)}>{show ? "🙈" : "👁"}</button>
            </div>
          </div>
          {error && <p className="notice red" role="alert">{error}</p>}
          <button type="submit" className={`btn big primary ${busy ? "busy" : ""}`} disabled={busy}>{t("signInBtn")}</button>
        </form>
        <p className="notice">{t("prototype")}</p>
      </main>
    </div>
  );
}
