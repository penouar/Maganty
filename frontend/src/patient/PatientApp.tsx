import { lazy, Suspense, useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useI18n, type Key } from "../i18n";
import { api } from "../lib/api";
import { load } from "../lib/storage";
import { useSession } from "../lib/session";
import { LangSelect } from "../components/ui";
import { PatientProvider, usePatient } from "./PatientContext";
import { Approve, Asking, Emergency, Home, ResultScreen, Waiting } from "./Screens";
import { Tutorial } from "./Tutorial";
import { WatchProvider, WatchScreen, useWatch } from "./WatchSim";

const Onboarding = lazy(() => import("./Onboarding"));
const CaregiversManager = lazy(() => import("./Caregivers").then((m) => ({ default: m.CaregiversManager })));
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
  const { S, view } = usePatient();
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
  const inCheckIn = view.kind === "asking" || view.kind === "approve" || view.kind === "waiting";

  return (
    <div className="app">
      <header className="top">
        <div className="who">
          <b>{S?.patient_name || session?.name}</b>
          <span>{S?.paused ? t("pausedT") : t("mon")}{devTools && watch.mode ? ` · ⌚ ${t(`mode_${watch.mode}` as Key)}` : ""}</span>
        </div>
        {!inCheckIn && onboarded && (
          <nav className="actions" aria-label={t("settings")}>
            <Link className="btn icon" to="/patient/caregivers" aria-label={t("cgTitle")} title={t("cgTitle")}>👥</Link>
            {devTools && <Link className="btn icon" to="/patient/watch" aria-label={t("watchTitle")} title={t("watchTitle")}>⌚</Link>}
            <Link className="btn icon" to="/patient/settings" aria-label={t("settings")} title={t("settings")}>⚙</Link>
          </nav>
        )}
      </header>
      <main className="main">
        <Suspense fallback={<p className="status-sub" role="status">{t("loading")}</p>}>
        <Routes>
          <Route index element={<CheckInOrHome onboarded={onboarded} />} />
          <Route path="welcome" element={onboarded ? <Navigate to="/patient" replace /> : <CheckInFirst><Onboarding devTools={devTools} /></CheckInFirst>} />
          <Route path="account" element={<Page><Account /></Page>} />
          <Route path="caregivers" element={<Page><h1 className="status-title">{t("cgTitle")}</h1><CaregiversManager /></Page>} />
          <Route path="watch" element={devTools ? <Page><WatchScreen /></Page> : <Navigate to="/patient" replace />} />
          <Route path="settings" element={<Page><Settings onTutorial={() => setReplay(true)} /></Page>} />
          <Route path="*" element={<Navigate to="/patient" replace />} />
        </Routes>
        </Suspense>
      </main>
      {/* the saved flag is read on every render: onboarding's own tour sets it after this shell mounted */}
      {(replay || (tut && !load("maganty_tutorial_done") && onHome)) && onboarded && !onWelcome && view.kind === "idle"
        && <Tutorial onClose={() => { setTut(false); setReplay(false); }} />}
    </div>
  );
}

/** During a check-in the check-in wins: it is never hidden behind settings or onboarding. */
function CheckInFirst({ children }: { children: React.ReactNode }) {
  const { view } = usePatient();
  if (view.kind === "asking" || view.kind === "approve" || view.kind === "waiting" || view.kind === "result") return <Navigate to="/patient" replace />;
  return <>{children}</>;
}

/** A sub-page with a Back link. */
function Page({ children }: { children: React.ReactNode }) {
  const { t, dir } = useI18n();
  const { view } = usePatient();
  if (view.kind === "asking" || view.kind === "approve" || view.kind === "waiting") return <Navigate to="/patient" replace />;
  return (
    <>
      <Link className="btn ghost" to="/patient" style={{ justifySelf: "start" }}>{dir === "rtl" ? "→" : "←"} {t("back")}</Link>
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

function Settings({ onTutorial }: { onTutorial: () => void }) {
  const { t } = useI18n();
  const { prefs, setPrefs, setLanguage } = usePatient();
  const { logout } = useSession();
  return (
    <>
      <h1 className="status-title">{t("settings")}</h1>
      <div className="card">
        <div className="field"><label htmlFor="lang">{t("lang")}</label><LangSelect id="lang" onChange={(l) => setLanguage(l)} /></div>
        <label className="switch">{t("sound")}<input type="checkbox" checked={prefs.sound} onChange={(e) => setPrefs({ sound: e.target.checked })} /></label>
        <div className="field">
          <label htmlFor="vol">{t("volume")}</label>
          <input id="vol" type="range" min={0} max={1} step={0.1} value={prefs.volume} onChange={(e) => setPrefs({ volume: Number(e.target.value) })} />
        </div>
      </div>
      <CallConsent />
      <button type="button" className="btn block" onClick={onTutorial}>{t("tutBtn")}</button>
      <Link className="btn block" to="/patient/account">{t("accountLink")}</Link>
      <p className="notice">{t("prototype")}</p>
      <button type="button" className="btn block" onClick={() => logout()}>{t("signOut")}</button>
    </>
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
