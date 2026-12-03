import { lazy, Suspense, useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useI18n, type Key } from "../i18n";
import { api } from "../lib/api";
import { load } from "../lib/storage";
import { useSession } from "../lib/session";
import { LangSelect, timeAgo, useToast } from "../components/ui";
import { DisplaySettings, NavShell, TestNotification, type Tab } from "../components/nav";
import { Field } from "../components/forms";
import { PatientProvider, usePatient } from "./PatientContext";
import { Approve, Asking, Emergency, Home, OfflineEmergency, ResultScreen, Waiting } from "./Screens";
import { Tutorial } from "./Tutorial";
import { WatchProvider, WatchScreen, useWatch } from "./WatchSim";

const Onboarding = lazy(() => import("./Onboarding"));
const CaregiversManager = lazy(() => import("./Caregivers").then((m) => ({ default: m.CaregiversManager })));
const History = lazy(() => import("./History"));
const Plan = lazy(() => import("./Plan"));
const Account = lazy(() => import("../pages/Account"));

export default function PatientApp() {
  const { config } = useSession();
  return (
    <PatientProvider>
      <WatchProvider enabled={!!config?.dev_tools}>
        <PatientShell devTools={!!config?.dev_tools} />
      </WatchProvider>
    </PatientProvider>
  );
}

function PatientShell({ devTools }: { devTools: boolean }) {
  const { t } = useI18n();
  const { S, view, offlineSos } = usePatient();
  const { session, update } = useSession();
  const watch = useWatch();
  const [tut, setTut] = useState(() => !load("maganty_tutorial_done"));  // first use
  const [replay, setReplay] = useState(false);  // "Tutorial" button in Settings
  const pathname = useLocation().pathname;
  const onWelcome = pathname.startsWith("/patient/welcome");
  const onHome = pathname === "/patient" || pathname === "/patient/";
  // the server is the source of truth (e.g. onboarding finished in another tab)
  const onboarded = S ? S.onboarded : !!session?.onboarded;
  useEffect(() => { if (S && session && S.onboarded !== session.onboarded) update({ onboarded: S.onboarded }); }, [S, session, update]);

  // emergencies override every screen and the navigation (full-screen red flow)
  if (view.kind === "cancel" || view.kind === "calling") return <Emergency a={view.a} />;
  if (offlineSos) return <OfflineEmergency />;
  // during a check-in the questions take the whole screen: no navigation to wander off to
  const inCheckIn = view.kind === "asking" || view.kind === "approve" || view.kind === "waiting";

  const tabs: Tab[] = [
    { to: "/patient", label: t("tabHome"), icon: "🏠", end: true },
    { to: "/patient/history", label: t("historyT"), icon: "📈" },
    { to: "/patient/plan", label: t("tabPlan"), icon: "💊" },
    { to: "/patient/caregivers", label: t("cgTitle"), icon: "👥", badge: S?.doctor_requests || undefined },
    { to: "/patient/settings", label: t("settings"), icon: "⚙" },
  ];
  const header = (
    <header className="top">
      <div className="who">
        <b>{S?.patient_name || session?.name}</b>
        <span>{S?.paused ? t("pausedT") : t("mon")}{devTools && watch.mode ? ` · ⌚ ${t(`mode_${watch.mode}` as Key)}` : ""}
          {watch.queued ? ` · ${t("queued", { n: watch.queued })}` : ""}</span>
      </div>
    </header>
  );
  const overlay = (replay || (tut && !load("maganty_tutorial_done") && onHome)) && onboarded && !onWelcome && view.kind === "idle"
    ? <Tutorial onClose={() => { setTut(false); setReplay(false); }} /> : null;

  return (
    <NavShell header={header} tabs={tabs} showNav={onboarded && !onWelcome && !inCheckIn} overlay={overlay}>
      <Suspense fallback={<p className="status-sub" role="status">{t("loading")}</p>}>
        <Routes>
          <Route index element={<CheckInOrHome onboarded={onboarded} />} />
          <Route path="welcome" element={onboarded ? <Navigate to="/patient" replace /> : <CheckInFirst><Onboarding devTools={devTools} /></CheckInFirst>} />
          <Route path="history" element={<Tabbed><History /></Tabbed>} />
          <Route path="plan" element={<Tabbed><Plan /></Tabbed>} />
          <Route path="caregivers" element={<Tabbed><h1 className="status-title">{t("cgTitle")}</h1><CaregiversManager /></Tabbed>} />
          <Route path="settings" element={<Tabbed><Settings devTools={devTools} onTutorial={() => setReplay(true)} /></Tabbed>} />
          <Route path="account" element={<Tabbed back="/patient/settings"><Account /></Tabbed>} />
          <Route path="watch" element={devTools ? <Tabbed back="/patient/settings"><WatchScreen /></Tabbed> : <Navigate to="/patient" replace />} />
          <Route path="*" element={<Navigate to="/patient" replace />} />
        </Routes>
      </Suspense>
    </NavShell>
  );
}

/** During a check-in the check-in wins: it is never hidden behind settings or onboarding. */
function CheckInFirst({ children }: { children: React.ReactNode }) {
  const { view } = usePatient();
  if (view.kind === "asking" || view.kind === "approve" || view.kind === "waiting" || view.kind === "result") return <Navigate to="/patient" replace />;
  return <>{children}</>;
}

/** A tab page (or a sub-page with a Back link). A running check-in always wins over it. */
function Tabbed({ children, back }: { children: React.ReactNode; back?: string }) {
  const { t, dir } = useI18n();
  const { view } = usePatient();
  if (view.kind === "asking" || view.kind === "approve" || view.kind === "waiting") return <Navigate to="/patient" replace />;
  return (
    <>
      {back && <Link className="btn ghost" to={back} style={{ justifySelf: "start" }}>{dir === "rtl" ? "→" : "←"} {t("back")}</Link>}
      {children}
    </>
  );
}

function CheckInOrHome({ onboarded }: { onboarded: boolean }) {
  const { t } = useI18n();
  const { S, view } = usePatient();
  if (view.kind === "loading" || !S) return <p className="status-sub" role="status">{t("loading")}</p>;
  if (!onboarded && view.kind === "idle") return <Navigate to="/patient/welcome" replace />;
  switch (view.kind) {
    case "asking": return <Asking S={S} a={view.a} />;
    case "approve": return <Approve S={S} a={view.a} />;
    case "waiting": return <Waiting S={S} a={view.a} />;
    case "result": return <ResultScreen v={view} />;
    default: return <Home S={S} />;
  }
}

function Settings({ devTools, onTutorial }: { devTools: boolean; onTutorial: () => void }) {
  const { t } = useI18n();
  const { prefs, setPrefs, setLanguage } = usePatient();
  const { logout } = useSession();
  return (
    <>
      <h1 className="status-title">{t("settings")}</h1>
      <Link className="btn block" to="/patient/account">👤 {t("accountLink")}</Link>
      <section className="card" aria-labelledby="voice-h">
        <h2 id="voice-h">{t("lang")}</h2>
        <div className="field"><label htmlFor="lang">{t("lang")}</label><LangSelect id="lang" onChange={(l) => setLanguage(l)} /></div>
        <label className="switch">{t("sound")}<input type="checkbox" checked={prefs.sound} onChange={(e) => setPrefs({ sound: e.target.checked })} /></label>
        <div className="field">
          <label htmlFor="vol">{t("volume")}</label>
          <input id="vol" type="range" min={0} max={1} step={0.1} value={prefs.volume} onChange={(e) => setPrefs({ volume: Number(e.target.value) })} />
        </div>
      </section>
      <DisplaySettings />
      <CallConsent />
      <EmergencyContact />
      <section className="card" aria-labelledby="watch-h">
        <h2 id="watch-h">{t("watchSection")}</h2>
        {devTools ? <Link className="btn block" to="/patient/watch">⌚ {t("watchTitle")}</Link> : <p className="hint">{t("ob8none")}</p>}
      </section>
      <TestNotification />
      <Privacy />
      <button type="button" className="btn block" onClick={onTutorial}>{t("tutBtn")}</button>
      <p className="notice">{t("prototype")}</p>
      <button type="button" className="btn block" onClick={() => logout()}>{t("signOut")}</button>
    </>
  );
}

type MySettings = { share_location: boolean; share_medical_context: boolean; emergency_contact_name: string | null;
  emergency_contact_phone: string | null };

/** Phase F: a separate emergency contact (given to the simulated emergency call and to caregivers). */
function EmergencyContact() {
  const { t } = useI18n();
  const toast = useToast();
  const [name, setName] = useState(""), [phone, setPhone] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api<MySettings>("/me/settings").then((s) => { setName(s.emergency_contact_name ?? ""); setPhone(s.emergency_contact_phone ?? ""); }).catch(() => {});
  }, []);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (phone.trim() && !/^\+?[0-9][0-9 ().-]{5,30}$/.test(phone.trim())) { setErr(t("errPhone")); return; }
    setErr(null);
    try {
      await api("/me/settings", { method: "PUT", body: { emergency_contact_name: name.trim(), emergency_contact_phone: phone.trim() } });
      toast(t("saved"), "ok");
    } catch { toast(t("errGeneric"), "error"); }
  };
  return (
    <form className="card" onSubmit={save} noValidate aria-labelledby="ec-h" id="emergency-contact">
      <h2 id="ec-h">{t("ecT")}</h2>
      <p className="hint">{t("ecS")}</p>
      <Field id="ec-name" label={t("ecName")} value={name} onChange={setName} />
      <Field id="ec-phone" label={t("ecPhone")} type="tel" inputMode="tel" dir="ltr" value={phone} onChange={setPhone} error={err} />
      <button type="submit" className="btn primary">{t("save")}</button>
    </form>
  );
}

/** Phase F: what every caregiver may see (each caregiver can be limited further on the Caregivers page). */
function Sharing() {
  const { t } = useI18n();
  const [s, setS] = useState<MySettings | null>(null);
  useEffect(() => { api<MySettings>("/me/settings").then(setS).catch(() => {}); }, []);
  if (!s) return null;
  const set = async (k: "share_location" | "share_medical_context", v: boolean) => {
    try { setS(await api<MySettings>("/me/settings", { method: "PUT", body: { [k]: v } })); } catch { /* banner */ }
  };
  return (
    <>
      <h3 className="lbl">{t("sharingT")}</h3>
      <label className="switch">{t("shareLocAll")}<input type="checkbox" checked={s.share_location} onChange={(e) => set("share_location", e.target.checked)} /></label>
      <label className="switch">{t("shareMedAll")}<input type="checkbox" checked={s.share_medical_context} onChange={(e) => set("share_medical_context", e.target.checked)} /></label>
    </>
  );
}

type AccessRow = { who: string; role: string; what: string; at: string };

/** "Who saw my data" + export my data (+ delete, on the account page). */
function Privacy() {
  const { t, lang } = useI18n();
  const toast = useToast();
  const [rows, setRows] = useState<AccessRow[] | null>(null);
  useEffect(() => { api<AccessRow[]>("/me/access-log").then(setRows).catch(() => setRows([])); }, []);
  const download = async () => {
    try {
      const data = await api("/me/export");
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url; a.download = "maganty-my-data.json"; a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch { toast(t("errGeneric"), "error"); }
  };
  return (
    <section className="card" aria-labelledby="priv-h">
      <h2 id="priv-h">{t("privacyT")}</h2>
      <Sharing />
      <h3 className="lbl">{t("whoSaw")}</h3>
      {rows && !rows.length && <p className="hint">{t("whoSawNone")}</p>}
      <ul className="list compact">
        {(rows ?? []).slice(0, 10).map((r, i) => (
          <li key={i}><b>{r.who}</b> {t(`what_${r.what}` as Key)} <small className="hint">· {timeAgo(r.at, lang)}</small></li>
        ))}
      </ul>
      <button type="button" className="btn" onClick={download}>⬇ {t("exportBtn")}</button>
      <p className="hint">{t("exportS")}</p>
      <Link className="link" to="/patient/account">{t("deleteTitle")}</Link>
    </section>
  );
}

/** Emergency-call consent can be changed at any time (the 10 s cancel window always applies). */
function CallConsent() {
  const { t } = useI18n();
  const { S, refresh } = usePatient();
  const [busy, setBusy] = useState(false);
  if (!S) return null;
  const set = async (v: boolean) => {
    setBusy(true);
    try { await api("/me/settings", { method: "PUT", body: { call_consent: v } }); await refresh(); } catch { /* banner */ } finally { setBusy(false); }
  };
  return (
    <div className="card" id="consent">
      <label className="switch">{t("callConsent")}
        <input type="checkbox" checked={S.call_consent} disabled={busy} onChange={(e) => set(e.target.checked)} aria-describedby="consent-s" /></label>
      <p id="consent-s" className="hint">{S.call_consent ? t("callConsentS") : t("ob3noWarn")}</p>
    </div>
  );
}
