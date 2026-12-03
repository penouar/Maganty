import { useState } from "react";
import { Link, Navigate, Route, Routes } from "react-router-dom";
import { useI18n, type Key } from "../i18n";
import { load } from "../lib/storage";
import { useSession } from "../lib/session";
import { LangSelect } from "../components/ui";
import { PatientProvider, usePatient } from "./PatientContext";
import { Approve, Asking, Emergency, Home, ResultScreen, Waiting } from "./Screens";
import { Tutorial } from "./Tutorial";
import { WatchProvider, WatchScreen, useWatch } from "./WatchSim";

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
  const { session } = useSession();
  const watch = useWatch();
  const [tut, setTut] = useState(() => !load("maganty_tutorial_done"));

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
        {!inCheckIn && (
          <nav className="actions" aria-label={t("settings")}>
            {devTools && <Link className="btn icon" to="/patient/watch" aria-label={t("watchTitle")} title={t("watchTitle")}>⌚</Link>}
            <Link className="btn icon" to="/patient/settings" aria-label={t("settings")} title={t("settings")}>⚙</Link>
          </nav>
        )}
      </header>
      <main className="main">
        <Routes>
          <Route index element={<CheckInOrHome />} />
          <Route path="watch" element={devTools ? <Page><WatchScreen /></Page> : <Navigate to="/patient" replace />} />
          <Route path="settings" element={<Page><Settings onTutorial={() => setTut(true)} /></Page>} />
          <Route path="*" element={<Navigate to="/patient" replace />} />
        </Routes>
      </main>
      {tut && view.kind === "idle" && <Tutorial onClose={() => setTut(false)} />}
    </div>
  );
}

/** A sub-page: during a check-in the check-in wins (never hidden behind settings). */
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

function CheckInOrHome() {
  const { t } = useI18n();
  const { S, view } = usePatient();
  if (view.kind === "loading" || !S) return <p className="status-sub" role="status">{t("loading")}</p>;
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
      <button type="button" className="btn block" onClick={onTutorial}>{t("tutBtn")}</button>
      <p className="notice">{t("prototype")}</p>
      <button type="button" className="btn block" onClick={logout}>{t("signOut")}</button>
    </>
  );
}
