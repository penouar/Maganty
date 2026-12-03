import { lazy, Suspense, type ReactElement } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { I18nProvider, useI18n } from "./i18n";
import { SessionProvider, useSession } from "./lib/session";
import { OfflineBanner, ToastProvider } from "./components/ui";
import Login from "./pages/Login";

const PatientApp = lazy(() => import("./patient/PatientApp"));
const CaregiverApp = lazy(() => import("./caregiver/CaregiverApp"));
const DevPage = lazy(() => import("./pages/DevPage"));

function Loading() {
  const { t } = useI18n();
  return <main className="main center"><p className="status-sub" role="status" style={{ margin: "0 auto" }}>{t("loading")}</p></main>;
}

function NoScreen() {
  const { t } = useI18n();
  const { logout } = useSession();
  return <main className="main center"><p className="notice">{t("notForRole")}</p><button className="btn" onClick={logout}>{t("signOut")}</button></main>;
}

function Routed() {
  const { session } = useSession();
  const home = !session ? "/login" : session.role === "patient" ? "/patient" : session.role === "caregiver" ? "/caregiver" : "/other";
  const only = (role: string, el: ReactElement) => (!session ? <Navigate to="/login" replace /> : session.role === role ? el : <Navigate to={home} replace />);
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/login" element={session ? <Navigate to={home} replace /> : <Login />} />
        <Route path="/patient/*" element={only("patient", <PatientApp />)} />
        <Route path="/caregiver/*" element={only("caregiver", <CaregiverApp />)} />
        <Route path="/other" element={session ? <NoScreen /> : <Navigate to="/login" replace />} />
        <Route path="/dev" element={<DevPage />} />
        <Route path="*" element={<Navigate to={home} replace />} />
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <ToastProvider>
        <SessionProvider>
          <BrowserRouter>
            <OfflineBanner />
            <Routed />
          </BrowserRouter>
        </SessionProvider>
      </ToastProvider>
    </I18nProvider>
  );
}
