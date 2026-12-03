import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { isLang, LANGS, useI18n, type Key } from "../i18n";
import { api, ApiError } from "../lib/api";
import { useSession } from "../lib/session";
import { load, loadJSON, save } from "../lib/storage";
import { useToast } from "../components/ui";
import { emailOk, Field, phoneOk } from "../components/forms";
import { usePatient } from "./PatientContext";
import { Tutorial } from "./Tutorial";
import { useWatch } from "./WatchSim";

const STEPS = ["profile", "language", "consent", "caregivers", "plan", "permissions", "tutorial", "watch"] as const;
type Step = (typeof STEPS)[number];
const TITLE: Record<Step, [Key, Key]> = {
  profile: ["ob1", "ob1s"], language: ["ob2", "ob2s"], consent: ["ob3", "ob3s"], caregivers: ["ob4", "ob4s"],
  plan: ["ob5", "ob5s"], permissions: ["ob6", "ob6s"], tutorial: ["ob7", "ob7s"], watch: ["ob8", "ob8s"],
};
type Ob = { consent_answered: boolean; call_consent: boolean };
type Caregiver = { user_id: number; name: string; phone: string; email: string };
type PlanItem = { plan_id: number; item_type: "medicine" | "restriction"; item: string };
type Perm = "granted" | "denied" | "skipped" | "unsupported";

/** Patient onboarding. Safety steps cannot be skipped: the emergency-call question needs an explicit Yes or No
 *  (the server refuses to finish without it), "no caregivers" needs an explicit confirmation, and the tour has no
 *  Skip button here. Every step can be revisited with Back. */
export default function Onboarding({ devTools }: { devTools: boolean }) {
  const { t } = useI18n();
  const { session, update } = useSession();
  const nav = useNavigate();
  const toast = useToast();
  const stepKey = `maganty_ob_step_${session?.userId}`;
  const [i, setI] = useState(() => Math.min(STEPS.length - 1, Math.max(0, Number(load(stepKey) || 0))));
  const [ob, setOb] = useState<Ob | null>(null);
  const [ready, setReady] = useState<Partial<Record<Step, boolean>>>({});
  const heading = useRef<HTMLHeadingElement>(null);
  const step = STEPS[i];

  const reload = useCallback(async () => { try { setOb(await api<Ob>("/me/onboarding")); } catch { /* banner */ } }, []);
  useEffect(() => { reload(); }, [reload]);
  useEffect(() => { save(stepKey, String(i)); heading.current?.focus(); }, [i, stepKey]);

  const can = step === "consent" ? !!ob?.consent_answered : ready[step] ?? !["caregivers", "permissions", "tutorial"].includes(step);
  const setStepReady = useCallback((s: Step, v: boolean) => setReady((r) => (r[s] === v ? r : { ...r, [s]: v })), []);

  const finish = async () => {
    try {
      await api("/me/onboarding/complete", { method: "POST" });
      save("maganty_tutorial_done", "1");
      save(stepKey, null);
      update({ onboarded: true });
      nav("/patient", { replace: true });
    } catch (x) {
      if (x instanceof ApiError && x.status === 409) { setI(STEPS.indexOf("consent")); toast(t("ob3need"), "warn"); }
      else toast(t("errGeneric"), "error");
    }
  };

  const [title, sub] = TITLE[step];
  return (
    <section className="onboarding" aria-labelledby="ob-title">
      <p className="status-sub ob-step">{t("obTitle")} · {t("obStep", { n: i + 1, total: STEPS.length })}</p>
      <div className="dots" aria-hidden="true">{STEPS.map((s, k) => <i key={s} className={k <= i ? "on" : ""} />)}</div>
      <h1 id="ob-title" className="status-title" tabIndex={-1} ref={heading}>{t(title)}</h1>
      <p className="lead">{t(sub)}</p>
      {step === "profile" && <ProfileStep onSaved={() => setI(i + 1)} />}
      {step === "language" && <LanguageStep />}
      {step === "consent" && <ConsentStep ob={ob} onChange={reload} />}
      {step === "caregivers" && <CaregiversStep setReady={(v) => setStepReady("caregivers", v)} />}
      {step === "plan" && <PlanStep />}
      {step === "permissions" && <PermissionsStep setReady={(v) => setStepReady("permissions", v)} />}
      {step === "tutorial" && <TutorialStep done={!!ready.tutorial} onDone={() => setStepReady("tutorial", true)} />}
      {step === "watch" && <WatchStep devTools={devTools} />}
      <div className="ob-nav">
        {i > 0 && <button type="button" className="btn" onClick={() => setI(i - 1)}>{t("back")}</button>}
        {step === "profile" ? null : i < STEPS.length - 1
          ? <button type="button" className="btn primary" disabled={!can} onClick={() => setI(i + 1)}>{t("next")}</button>
          : <button type="button" className="btn primary big" onClick={finish}>{t("finish")}</button>}
      </div>
    </section>
  );
}

function ProfileStep({ onSaved }: { onSaved: () => void }) {
  const { t } = useI18n();
  const { update } = useSession();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [err, setErr] = useState<{ name?: string; phone?: string }>({});
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<{ name: string; phone: string }>("/auth/me").then((m) => { setName(m.name); setPhone(m.phone); }).catch(() => {}); }, []);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const fe = { name: name.trim() ? undefined : t("errRequired"), phone: phoneOk(phone) ? undefined : t("errPhone") };
    setErr(fe);
    if (fe.name || fe.phone) return;
    setBusy(true);
    try { const m = await api<{ name: string }>("/auth/me", { method: "PUT", body: { name: name.trim(), phone: phone.trim() } }); update({ name: m.name }); onSaved(); }
    catch { /* offline banner / toast */ } finally { setBusy(false); }
  };
  return (
    <form className="card" onSubmit={submit} noValidate>
      <Field id="ob-name" label={t("fullName")} autoComplete="name" value={name} onChange={setName} error={err.name} />
      <Field id="ob-phone" label={t("phone")} type="tel" inputMode="tel" dir="ltr" autoComplete="tel" hint={t("phoneHint")} value={phone} onChange={setPhone} error={err.phone} />
      <button type="submit" className={`btn primary ${busy ? "busy" : ""}`} disabled={busy}>{t("next")}</button>
    </form>
  );
}

function LanguageStep() {
  const { lang, setLang } = useI18n();
  const { setLanguage } = usePatient();
  return (
    <div className="choices" role="radiogroup">
      {LANGS.map((l) => (
        <button key={l.code} type="button" role="radio" aria-checked={lang === l.code} className={`btn big ${lang === l.code ? "primary" : ""}`}
          lang={l.code === "darija" ? "ar-MA" : l.code} onClick={() => { if (isLang(l.code)) { setLang(l.code); setLanguage(l.code); } }}>
          {l.label}
        </button>
      ))}
    </div>
  );
}

function ConsentStep({ ob, onChange }: { ob: Ob | null; onChange: () => void }) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const choose = async (yes: boolean) => {
    setBusy(true);
    try { await api("/me/settings", { method: "PUT", body: { call_consent: yes } }); await onChange(); } catch { /* banner */ } finally { setBusy(false); }
  };
  const answered = ob?.consent_answered;
  return (
    <>
      <p className="notice info">⏱️ {t("ob3how")}</p>
      <div className="choices" role="radiogroup" aria-label={t("ob3")}>
        <button type="button" role="radio" aria-checked={answered && ob?.call_consent ? true : false} disabled={busy}
          className={`btn big ${answered && ob?.call_consent ? "primary" : ""}`} onClick={() => choose(true)}>{t("ob3yes")}</button>
        <button type="button" role="radio" aria-checked={answered && !ob?.call_consent ? true : false} disabled={busy}
          className={`btn big ${answered && !ob?.call_consent ? "primary" : ""}`} onClick={() => choose(false)}>{t("ob3no")}</button>
      </div>
      {answered && <p className={`notice ${ob?.call_consent ? "info" : ""}`} role="status">
        {ob?.call_consent ? t("ob3on") : <>{t("ob3off")} {t("ob3noWarn")}</>}</p>}
      {!answered && <p className="hint">{t("ob3need")}</p>}
    </>
  );
}

function CaregiversStep({ setReady }: { setReady: (v: boolean) => void }) {
  const { t } = useI18n();
  const [list, setList] = useState<Caregiver[]>([]);
  const [name, setName] = useState(""), [phone, setPhone] = useState(""), [email, setEmail] = useState("");
  const [err, setErr] = useState<{ name?: string; phone?: string; email?: string; form?: string }>({});
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const load_ = useCallback(async () => { try { setList(await api<Caregiver[]>("/me/caregivers")); } catch { /* banner */ } }, []);
  useEffect(() => { load_(); }, [load_]);
  useEffect(() => { setReady(list.length > 0 || accepted); }, [list.length, accepted, setReady]);
  const add = async (e: FormEvent) => {
    e.preventDefault();
    const fe = { name: name.trim() ? undefined : t("errRequired"), phone: phoneOk(phone) ? undefined : t("errPhone"), email: emailOk(email) ? undefined : t("errEmail") };
    setErr(fe);
    if (fe.name || fe.phone || fe.email) return;
    setBusy(true);
    try {
      await api("/me/caregivers", { method: "POST", body: { name: name.trim(), phone: phone.trim(), email: email.trim() } });
      setName(""); setPhone(""); setEmail(""); await load_();
    } catch (x) { setErr({ form: x instanceof ApiError && x.status === 409 ? x.message : t("errGeneric") }); } finally { setBusy(false); }
  };
  const remove = async (id: number) => { try { await api(`/me/caregivers/${id}`, { method: "DELETE" }); await load_(); } catch { /* banner */ } };
  return (
    <>
      {list.length > 0 && (
        <ul className="list" aria-label={t("ob4")}>
          {list.map((c) => (
            <li key={c.user_id} className="item row-between">
              <span><b>{c.name}</b> <span dir="ltr">{c.phone}</span></span>
              <button type="button" className="btn" onClick={() => remove(c.user_id)} aria-label={`${t("remove")} ${c.name}`}>{t("remove")}</button>
            </li>
          ))}
        </ul>
      )}
      <form className="card" onSubmit={add} noValidate>
        <Field id="cg-name" label={t("fullName")} value={name} onChange={setName} error={err.name} />
        <Field id="cg-phone" label={t("phone")} type="tel" inputMode="tel" dir="ltr" value={phone} onChange={setPhone} error={err.phone} />
        <Field id="cg-email" label={t("email")} type="email" inputMode="email" dir="ltr" value={email} onChange={setEmail} error={err.email} />
        {err.form && <p className="notice red" role="alert">{err.form}</p>}
        <button type="submit" className={`btn primary ${busy ? "busy" : ""}`} disabled={busy}>{t("addCg")}</button>
      </form>
      {list.length === 0 && (
        <div className="notice" role="status">
          <p>{t("noCgWarn")}</p>
          <label className="check"><input type="checkbox" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} /> <span>{t("continueAnyway")}</span></label>
        </div>
      )}
    </>
  );
}

function PlanStep() {
  const { t } = useI18n();
  const [items, setItems] = useState<PlanItem[]>([]);
  const [type, setType] = useState<PlanItem["item_type"]>("medicine");
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const load_ = useCallback(async () => { try { setItems(await api<PlanItem[]>("/me/medical-plan")); } catch { /* banner */ } }, []);
  useEffect(() => { load_(); }, [load_]);
  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim()) { setErr(t("errRequired")); return; }
    setErr(null);
    try { await api("/me/medical-plan", { method: "POST", body: { item_type: type, item: text.trim() } }); setText(""); await load_(); } catch { /* banner */ }
  };
  const remove = async (id: number) => { try { await api(`/me/medical-plan/${id}`, { method: "DELETE" }); await load_(); } catch { /* banner */ } };
  return (
    <>
      {items.length > 0 && (
        <ul className="list">
          {items.map((p) => (
            <li key={p.plan_id} className="item row-between">
              <span>{p.item_type === "medicine" ? "💊" : "⛔"} {p.item}</span>
              <button type="button" className="btn" onClick={() => remove(p.plan_id)} aria-label={`${t("remove")} ${p.item}`}>{t("remove")}</button>
            </li>
          ))}
        </ul>
      )}
      <form className="card" onSubmit={add} noValidate>
        <div className="field">
          <label htmlFor="plan-type">{t("medicine")} / {t("restriction")}</label>
          <select id="plan-type" className="input" value={type} onChange={(e) => setType(e.target.value as PlanItem["item_type"])}>
            <option value="medicine">{t("medicine")}</option>
            <option value="restriction">{t("restriction")}</option>
          </select>
        </div>
        <Field id="plan-item" label={type === "medicine" ? t("medicine") : t("restriction")} hint={t("itemPh")} value={text} onChange={setText} error={err} />
        <button type="submit" className="btn primary">{t("addItem")}</button>
      </form>
    </>
  );
}

const PERMS: { id: "notif" | "mic" | "loc"; label: Key; sub: Key; icon: string }[] = [
  { id: "notif", label: "permNotif", sub: "permNotifS", icon: "🔔" },
  { id: "mic", label: "permMic", sub: "permMicS", icon: "🎤" },
  { id: "loc", label: "permLoc", sub: "permLocS", icon: "📍" },
];

async function ask(id: "notif" | "mic" | "loc"): Promise<Perm> {
  try {
    if (id === "notif") {
      if (!("Notification" in window)) return "unsupported";
      const r = await Notification.requestPermission();
      return r === "granted" ? "granted" : "denied";
    }
    if (id === "mic") {
      if (!navigator.mediaDevices?.getUserMedia) return "unsupported";
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((tr) => tr.stop());  // only asking: nothing is recorded
      return "granted";
    }
    if (!navigator.geolocation) return "unsupported";
    return await new Promise<Perm>((res) => navigator.geolocation.getCurrentPosition(() => res("granted"), () => res("denied"), { timeout: 15000 }));
  } catch { return "denied"; }
}

function PermissionsStep({ setReady }: { setReady: (v: boolean) => void }) {
  const { t } = useI18n();
  const [state, setState] = useState<Record<string, Perm>>(() => loadJSON("maganty_perms", {}));
  useEffect(() => {
    save("maganty_perms", JSON.stringify(state));
    setReady(PERMS.every((p) => state[p.id]));
  }, [state, setReady]);
  const set = (id: string, v: Perm) => setState((s) => ({ ...s, [id]: v }));
  return (
    <ul className="list">
      {PERMS.map((p) => (
        <li key={p.id} className="card perm">
          <h2><span aria-hidden="true">{p.icon}</span> {t(p.label)}</h2>
          <p>{t(p.sub)}</p>
          {state[p.id] ? <p className="chip" role="status">{t(state[p.id] === "skipped" ? "skipped" : (state[p.id] as Key))}</p> : (
            <div className="row">
              <button type="button" className="btn primary" onClick={async () => set(p.id, await ask(p.id))}>{t("allow")}</button>
              <button type="button" className="btn" onClick={() => set(p.id, "skipped")}>{t("notNow")}</button>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

function TutorialStep({ done, onDone }: { done: boolean; onDone: () => void }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  return (
    <>
      {done ? <p className="notice info" role="status">✓ {t("ob7done")}</p>
        : <button type="button" className="btn big primary" onClick={() => setOpen(true)}>{t("ob7start")}</button>}
      {open && <Tutorial required onClose={() => { setOpen(false); onDone(); }} />}
    </>
  );
}

function WatchStep({ devTools }: { devTools: boolean }): ReactNode {
  const { t } = useI18n();
  const watch = useWatch();
  if (!devTools) return <p className="notice">{t("ob8none")}</p>;
  return watch.mode
    ? <p className="notice info" role="status">⌚ {t("ob8connected")}</p>
    : <button type="button" className="btn big" onClick={() => watch.connect("normal")}>⌚ {t("ob8connect")}</button>;
}
