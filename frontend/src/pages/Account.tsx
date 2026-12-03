import { useEffect, useRef, useState, type FormEvent } from "react";
import { useI18n } from "../i18n";
import { api, ApiError, type TokenOut } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../components/ui";
import { Field, PasswordField, passwordOk, phoneOk } from "../components/forms";

type Me = { name: string; phone: string; email: string; role: string };

/** Profile, password, sign out (here / everywhere), delete account. Same page for every role. */
export default function Account() {
  const { t } = useI18n();
  const toast = useToast();
  const { update, logout } = useSession();
  const [me, setMe] = useState<Me | null>(null);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [pErr, setPErr] = useState<{ name?: string; phone?: string }>({});
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [pwErr, setPwErr] = useState<{ cur?: string; next?: string }>({});
  const [delPw, setDelPw] = useState("");
  const [delErr, setDelErr] = useState<string | null>(null);
  const [delStep, setDelStep] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const curRef = useRef<HTMLInputElement>(null), nextRef = useRef<HTMLInputElement>(null), delRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api<Me>("/auth/me").then((m) => { setMe(m); setName(m.name); setPhone(m.phone); }).catch(() => {});
  }, []);

  const saveProfile = async (e: FormEvent) => {
    e.preventDefault();
    const fe = { name: name.trim() ? undefined : t("errRequired"), phone: phoneOk(phone) ? undefined : t("errPhone") };
    setPErr(fe);
    if (fe.name || fe.phone) return;
    setBusy("profile");
    try {
      const m = await api<Me>("/auth/me", { method: "PUT", body: { name: name.trim(), phone: phone.trim() } });
      setMe(m); update({ name: m.name }); toast(t("saved"), "ok");
    } catch { toast(t("errGeneric"), "error"); } finally { setBusy(null); }
  };

  const changePw = async (e: FormEvent) => {
    e.preventDefault();
    const fe = { cur: cur ? undefined : t("errRequired"), next: passwordOk(next) ? (next === cur ? t("errSamePw") : undefined) : t("errPwRule") };
    setPwErr(fe);
    if (fe.cur) return curRef.current?.focus();
    if (fe.next) return nextRef.current?.focus();
    setBusy("pw");
    try {
      const r = await api<TokenOut>("/auth/password", { method: "PUT", body: { current_password: cur, new_password: next } });
      update(r); setCur(""); setNext(""); toast(t("pwChanged"), "ok");
    } catch (x) {
      if (x instanceof ApiError && x.status === 400) { setPwErr({ cur: t("errCurrentPw") }); curRef.current?.focus(); }
      else if (x instanceof ApiError && x.status === 422) { setPwErr({ next: t("errPwRule") }); nextRef.current?.focus(); }
      else if (!(x instanceof ApiError && x.status === 401)) toast(t("errGeneric"), "error");
    } finally { setBusy(null); }
  };

  const signOutAll = async () => {
    setBusy("all");
    try { await api("/auth/logout-all", { method: "POST" }); } catch { /* signed out anyway */ }
    await logout();
  };

  const del = async (e: FormEvent) => {
    e.preventDefault();
    if (!delPw) { setDelErr(t("errRequired")); delRef.current?.focus(); return; }
    if (!delStep) { setDelStep(true); return; }
    setBusy("del"); setDelErr(null);
    try {
      await api("/auth/me", { method: "DELETE", body: { password: delPw } });
      await logout("deleted");
    } catch (x) {
      setDelStep(false);
      if (x instanceof ApiError && x.status === 400) { setDelErr(t("errPwWrong")); delRef.current?.focus(); }
      else if (x instanceof ApiError && x.status === 409) setDelErr(t("deleteActive"));
      else setDelErr(t("errGeneric"));
    } finally { setBusy(null); }
  };

  return (
    <>
      <h1 className="status-title">{t("account")}</h1>
      <form className="card" onSubmit={saveProfile} noValidate aria-labelledby="acc-profile">
        <h2 id="acc-profile">{t("profile")}</h2>
        {me && <p className="kv"><span>{t("email")}</span><b dir="ltr">{me.email}</b></p>}
        <Field id="acc-name" label={t("fullName")} autoComplete="name" value={name} onChange={setName} error={pErr.name} />
        <Field id="acc-phone" label={t("phone")} type="tel" inputMode="tel" dir="ltr" autoComplete="tel" value={phone} onChange={setPhone} error={pErr.phone} />
        <button type="submit" className={`btn primary ${busy === "profile" ? "busy" : ""}`} disabled={!!busy}>{t("save")}</button>
      </form>

      <form className="card" onSubmit={changePw} noValidate aria-labelledby="acc-pw">
        <h2 id="acc-pw">{t("changePw")}</h2>
        <PasswordField ref={curRef} id="acc-cur" label={t("currentPw")} value={cur} onChange={setCur} error={pwErr.cur} />
        <PasswordField ref={nextRef} id="acc-new" label={t("newPw")} autoComplete="new-password" rules value={next} onChange={setNext} error={pwErr.next} />
        <button type="submit" className={`btn primary ${busy === "pw" ? "busy" : ""}`} disabled={!!busy}>{t("changePw")}</button>
      </form>

      <div className="card">
        <button type="button" className="btn block" onClick={() => logout()}>{t("signOut")}</button>
        <button type="button" className={`btn block ${busy === "all" ? "busy" : ""}`} disabled={!!busy} onClick={signOutAll}>{t("signOutAll")}</button>
        <p className="hint">{t("signOutAllS")}</p>
      </div>

      <form className="card danger-zone" onSubmit={del} noValidate aria-labelledby="acc-del">
        <h2 id="acc-del">{t("deleteTitle")}</h2>
        <p>{t("deleteS")}</p>
        <PasswordField ref={delRef} id="acc-del-pw" label={t("deleteConfirm")} value={delPw} onChange={(v) => { setDelPw(v); setDelStep(false); }} error={delErr} />
        {delStep && <p className="notice red" role="alert">{t("deleteSure")}</p>}
        <button type="submit" className={`btn danger ${busy === "del" ? "busy" : ""}`} disabled={!!busy}>{delStep ? t("deleteBtn") + " ✓" : t("deleteBtn")}</button>
      </form>
    </>
  );
}
