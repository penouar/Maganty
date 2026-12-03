import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { isLang, LANGS, useI18n, type Key } from "../i18n";
import { api, ApiError, fieldErrors, type Role } from "../lib/api";
import { useSession } from "../lib/session";
import { AuthShell, emailOk, Field, PasswordField, passwordOk, phoneOk } from "../components/forms";
import { authError } from "./Login";

const ROLES: { role: Role; icon: string; sub: Key }[] = [
  { role: "patient", icon: "♥", sub: "roleP_s" },
  { role: "caregiver", icon: "🤝", sub: "roleC_s" },
  { role: "doctor", icon: "🩺", sub: "roleD_s" },
];

type Errs = Partial<Record<"name" | "email" | "phone" | "password" | "accept_terms" | "form", string>>;

export function Register() {
  const { t, lang, setLang } = useI18n();
  const { register } = useSession();
  const [params] = useSearchParams();
  const invite = params.get("invite");  // from an invite link: a caregiver account that accepts it
  const [inviter, setInviter] = useState<string | null>(null);
  const [inviteBad, setInviteBad] = useState(false);
  useEffect(() => {
    if (invite) api<{ patient_name: string }>(`/invites/${encodeURIComponent(invite)}`, { auth: false })
      .then((i) => setInviter(i.patient_name)).catch(() => setInviteBad(true));
  }, [invite]);
  const [role, setRole] = useState<Role>(invite ? "caregiver" : "patient");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [terms, setTerms] = useState(false);
  const [errs, setErrs] = useState<Errs>({});
  const [busy, setBusy] = useState(false);
  const refs = { name: useRef<HTMLInputElement>(null), email: useRef<HTMLInputElement>(null), phone: useRef<HTMLInputElement>(null),
                 password: useRef<HTMLInputElement>(null), accept_terms: useRef<HTMLInputElement>(null) };

  const focusFirst = (e: Errs) => {
    for (const k of ["name", "email", "phone", "password", "accept_terms"] as const) if (e[k]) { refs[k].current?.focus(); return; }
  };

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    const e: Errs = {};
    if (!name.trim()) e.name = t("errRequired");
    if (!email.trim()) e.email = t("errRequired"); else if (!emailOk(email)) e.email = t("errEmail");
    if (!phone.trim()) e.phone = t("errRequired"); else if (!phoneOk(phone)) e.phone = t("errPhone");
    if (!passwordOk(password)) e.password = t("errPwRule");
    if (!terms) e.accept_terms = t("errTerms");
    setErrs(e);
    if (Object.keys(e).length) return focusFirst(e);
    setBusy(true);
    try {
      await register({ role: invite ? "caregiver" : role, name: name.trim(), email: email.trim(), phone: phone.trim(), password,
                       language: lang, accept_terms: true, ...(invite && !inviteBad ? { invite_code: invite } : {}) });
    } catch (err) {
      const fe = fieldErrors(err);
      const se: Errs = {};
      if (err instanceof ApiError && err.status === 409) se.email = t("errEmailTaken");
      if (err instanceof ApiError && err.status === 404 && invite) { setInviteBad(true); se.form = t("invBad"); }
      if (fe.email) se.email = /reserved/i.test(fe.email) ? t("errEmailTaken") : t("errEmail");
      if (fe.phone) se.phone = t("errPhone");
      if (fe.password) se.password = t("errPwRule");
      if (fe.name) se.name = t("errRequired");
      if (!Object.keys(se).length) se.form = authError(err, t);
      setErrs(se);
      focusFirst(se);
    } finally { setBusy(false); }
  };

  return (
    <AuthShell>
      <form className="card" onSubmit={submit} noValidate>
        <h1 className="status-title">{t("registerTitle")}</h1>
        {invite && inviter && !inviteBad && <p className="notice info" role="note">{t("invRegNote", { p: inviter })}</p>}
        {invite && inviteBad && <p className="notice red" role="alert">{t("invBad")}</p>}
        {!invite && <fieldset className="roles">
          <legend>{t("iAm")}</legend>
          {ROLES.map((r) => (
            <label key={r.role} className={`role ${role === r.role ? "on" : ""}`}>
              <input type="radio" name="role" value={r.role} checked={role === r.role} onChange={() => setRole(r.role)} />
              <span className="demo-ico" aria-hidden="true">{r.icon}</span>
              <span className="demo-txt"><b>{t(`role_${r.role}` as Key)}</b><span>{t(r.sub)}</span></span>
            </label>
          ))}
        </fieldset>}
        <Field ref={refs.name} id="name" label={t("fullName")} autoComplete="name" value={name} onChange={setName} error={errs.name} />
        <Field ref={refs.email} id="email" label={t("email")} type="email" autoComplete="email" inputMode="email" dir="ltr"
          value={email} onChange={setEmail} error={errs.email} />
        <Field ref={refs.phone} id="phone" label={t("phone")} type="tel" autoComplete="tel" inputMode="tel" dir="ltr"
          hint={t("phoneHint")} value={phone} onChange={setPhone} error={errs.phone} />
        <PasswordField ref={refs.password} id="password" label={t("password")} autoComplete="new-password" rules
          value={password} onChange={setPassword} error={errs.password} />
        <div className="field">
          <label htmlFor="reg-lang">{t("lang")}</label>
          <select id="reg-lang" className="input" value={lang} onChange={(e) => isLang(e.target.value) && setLang(e.target.value)}>
            {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </select>
        </div>
        <p className="notice info" id="proto-notice">{t("protoNotice")}</p>
        <div className="field">
          <label className="check">
            <input ref={refs.accept_terms} type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)}
              aria-invalid={errs.accept_terms ? true : undefined} aria-describedby="proto-notice" />
            <span>{t("terms")}</span>
          </label>
          {errs.accept_terms && <span className="field-error" role="alert">{errs.accept_terms}</span>}
        </div>
        {errs.form && <p className="notice red" role="alert">{errs.form}</p>}
        <button type="submit" className={`btn big primary ${busy ? "busy" : ""}`} disabled={busy}>{t("registerBtn")}</button>
        <p className="center-text">{t("haveAccount")} <Link className="link" to="/login">{t("signInBtn")}</Link></p>
      </form>
    </AuthShell>
  );
}

export function ForgotPassword() {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [sent, setSent] = useState<{ link: string | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const ref = useRef<HTMLInputElement>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!emailOk(email)) { setErr(email.trim() ? t("errEmail") : t("errRequired")); ref.current?.focus(); return; }
    setErr(null); setBusy(true);
    try {
      const r = await api<{ message: string; dev_reset_link: string | null }>("/auth/forgot", { method: "POST", body: { email: email.trim() }, auth: false });
      setSent({ link: r.dev_reset_link });
    } catch (x) { setErr(authError(x, t)); } finally { setBusy(false); }
  };

  // the link is built for this same site: open it inside the app (keeps the SPA, works on any host)
  const local = sent?.link ? "/reset-password" + sent.link.slice(sent.link.indexOf("?")) : null;
  return (
    <AuthShell>
      <form className="card" onSubmit={submit} noValidate>
        <h1 className="status-title">{t("forgotTitle")}</h1>
        {sent ? (
          <>
            <p className="notice info" role="status">{t("forgotSent")}</p>
            {local && <div className="notice"><p>{t("devLinkNote")}</p><Link className="btn block" to={local}>{t("openLink")}</Link></div>}
          </>
        ) : (
          <>
            <p>{t("forgotS")}</p>
            <Field ref={ref} id="email" label={t("email")} type="email" autoComplete="email" inputMode="email" dir="ltr" value={email} onChange={setEmail} error={err} />
            <button type="submit" className={`btn big primary ${busy ? "busy" : ""}`} disabled={busy}>{t("sendLink")}</button>
          </>
        )}
        <Link className="link" to="/login">{t("backToLogin")}</Link>
      </form>
    </AuthShell>
  );
}

export function ResetPassword() {
  const { t } = useI18n();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [pw, setPw] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [bad, setBad] = useState(!token);
  const [busy, setBusy] = useState(false);
  const ref = useRef<HTMLInputElement>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!passwordOk(pw)) { setErr(t("errPwRule")); ref.current?.focus(); return; }
    setErr(null); setBusy(true);
    try {
      await api("/auth/reset", { method: "POST", body: { token, new_password: pw }, auth: false });
      nav("/login", { replace: true, state: { notice: "resetDone" } });
    } catch (x) {
      if (x instanceof ApiError && x.status === 400) setBad(true);
      else if (x instanceof ApiError && x.status === 422) setErr(t("errPwRule"));
      else setErr(authError(x, t));
    } finally { setBusy(false); }
  };

  return (
    <AuthShell>
      <form className="card" onSubmit={submit} noValidate>
        <h1 className="status-title">{t("resetTitle")}</h1>
        {bad ? (
          <>
            <p className="notice red" role="alert">{t("resetBad")}</p>
            <Link className="btn block" to="/forgot-password">{t("forgotPw")}</Link>
          </>
        ) : (
          <>
            <PasswordField ref={ref} id="new-pw" label={t("newPw")} autoComplete="new-password" rules value={pw} onChange={setPw} error={err} />
            <button type="submit" className={`btn big primary ${busy ? "busy" : ""}`} disabled={busy}>{t("savePw")}</button>
          </>
        )}
        <Link className="link" to="/login">{t("backToLogin")}</Link>
      </form>
    </AuthShell>
  );
}
