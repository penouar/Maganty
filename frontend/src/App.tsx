import { lazy, Suspense, type ReactElement } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { I18nProvider, useI18n } from "./i18n";
import { SessionProvider, useSession } from "./lib/session";
import type { Role } from "./lib/api";
import { OfflineBanner, ToastProvider } from "./components/ui";
import Login from "./pages/Login";

const PatientApp = lazy(() => import("./patient/PatientApp"));
const CaregiverApp = lazy(() => import("./caregiver/CaregiverApp"));
const DoctorApp = lazy(() => import("./doctor/DoctorApp"));
const DevPage = lazy(() => import("./pages/DevPage"));
const Invite = lazy(() => import("./pages/Invite"));
const Register = lazy(() => import("./pages/AuthPages").then((m) => ({ default: m.Register })));
const ForgotPassword = lazy(() => import("./pages/AuthPages").then((m) => ({ default: m.ForgotPassword })));
const ResetPassword = lazy(() => import("./pages/AuthPages").then((m) => ({ default: m.ResetPassword })));

const HOME: Record<Role, string> = { patient: "/patient", caregiver: "/caregiver", doctor: "/doctor" };

function Loading() {
  const { t } = useI18n();
  return <main className="main center"><p className="status-sub" role="status" style={{ margin: "0 auto" }}>{t("loading")}</p></main>;
}

function Routed() {
  const { session } = useSession();
  const home = !session ? "/login" : HOME[session.role] ?? "/login";
  const only = (role: Role, el: ReactElement) => (!session ? <Navigate to="/login" replace /> : session.role === role ? el : <Navigate to={home} replace />);
  // ?next= only ever leads back to an invitation page of THIS app (no open redirect)
  const next = new URLSearchParams(useLocation().search).get("next");
  const safeNext = next && /^\/invite\/[A-Za-z0-9-]{4,20}$/.test(next) ? next : null;
  const signedOut = (el: ReactElement) => (session ? <Navigate to={safeNext ?? home} replace /> : el);
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/login" element={signedOut(<Login />)} />
        <Route path="/register" element={signedOut(<Register />)} />
        <Route path="/forgot-password" element={signedOut(<ForgotPassword />)} />
        {/* a reset link works even if someone is signed in on this device */}
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/patient/*" element={only("patient", <PatientApp />)} />
        <Route path="/caregiver/*" element={only("caregiver", <CaregiverApp />)} />
        <Route path="/doctor/*" element={only("doctor", <DoctorApp />)} />
        <Route path="/invite/:code" element={<Invite />} />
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
