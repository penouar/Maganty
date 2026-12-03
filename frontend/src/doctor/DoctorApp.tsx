import { lazy, Suspense } from "react";
import { Link, Navigate, Route, Routes } from "react-router-dom";
import { useI18n } from "../i18n";
import { useSession } from "../lib/session";
import { LangSelect, StatusCircle } from "../components/ui";

const Account = lazy(() => import("../pages/Account"));

/** Doctor home. Patient linking (the patient approves a doctor) and the plan editor arrive in Phases C and D:
 *  until then a doctor sees no patient data at all. */
export default function DoctorApp() {
  const { t, dir } = useI18n();
  const { session, logout } = useSession();
  return (
    <div className="app">
      <header className="top">
        <div className="who"><b>{session?.name}</b><span>{t("role_doctor")}</span></div>
        <nav className="actions" aria-label={t("settings")}>
          <Link className="btn icon" to="/doctor/account" aria-label={t("account")} title={t("account")}>⚙</Link>
          <LangSelect />
        </nav>
      </header>
      <main className="main">
        <Suspense fallback={<p className="status-sub" role="status">{t("loading")}</p>}>
          <Routes>
            <Route index element={<>
              <StatusCircle tone="grey" icon="🩺" label={t("doctorHome")} sub={t("doctorEmpty")} />
              <button type="button" className="btn ghost" onClick={() => logout()}>{t("signOut")}</button>
            </>} />
            <Route path="account" element={<>
              <Link className="btn ghost" to="/doctor" style={{ justifySelf: "start" }}>{dir === "rtl" ? "→" : "←"} {t("back")}</Link>
              <Account />
            </>} />
            <Route path="*" element={<Navigate to="/doctor" replace />} />
          </Routes>
        </Suspense>
      </main>
    </div>
  );
}
