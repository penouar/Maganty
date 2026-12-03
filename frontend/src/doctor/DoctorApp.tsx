import { lazy, Suspense, useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, Route, Routes, useParams } from "react-router-dom";
import { load, save } from "../lib/storage";
import { DisplaySettings, NavShell, TestNotification, type Tab } from "../components/nav";
import { useI18n, type Key } from "../i18n";
import { api, ApiError } from "../lib/api";
import { useSession } from "../lib/session";
import type { HistoryItem } from "../lib/types";
import { LangSelect, timeAgo, useToast } from "../components/ui";
import { PlanManager } from "../patient/PlanManager";
import { Field } from "../components/forms";

const Account = lazy(() => import("../pages/Account"));

type DocPatient = { link_id: number; status: "pending" | "accepted"; patient: { user_id: number; name: string; phone?: string } };

/** Doctor: ask a patient for access; once approved, edit the medical plan and read finished alerts.
 *  Doctors never receive live alerts (those go to the patient's caregivers). */
export default function DoctorApp() {
  const { t, dir } = useI18n();
  const { session, logout } = useSession();
  const tabs: Tab[] = [
    { to: "/doctor", label: t("patientsT"), icon: "👥", end: true },
    { to: "/doctor/plan", label: t("tabPlan"), icon: "💊" },
    { to: "/doctor/history", label: t("historyT"), icon: "📈" },
    { to: "/doctor/settings", label: t("settings"), icon: "⚙" },
  ];
  const header = (
    <header className="top">
      <div className="who"><b>{session?.name}</b><span>{t("role_doctor")}</span></div>
      <LangSelect />
    </header>
  );
  return (
    <NavShell header={header} tabs={tabs}>
      <Suspense fallback={<p className="status-sub" role="status">{t("loading")}</p>}>
        <Routes>
          <Route index element={<Patients />} />
          <Route path="plan" element={<Selected>{(id) => <PlanEditor id={id} />}</Selected>} />
          <Route path="history" element={<Selected>{(id) => <DocHistory id={id} />}</Selected>} />
          <Route path="patients/:id" element={<OpenPatient />} />
          <Route path="settings" element={<>
            <h1 className="status-title">{t("settings")}</h1>
            <Link className="btn block" to="/doctor/account">👤 {t("accountLink")}</Link>
            <DisplaySettings /><TestNotification />
            <p className="notice">{t("prototype")}</p>
            <button type="button" className="btn block" onClick={() => logout()}>{t("signOut")}</button>
          </>} />
          <Route path="account" element={<><Link className="btn ghost" to="/doctor/settings" style={{ justifySelf: "start" }}>{dir === "rtl" ? "→" : "←"} {t("back")}</Link><Account /></>} />
          <Route path="*" element={<Navigate to="/doctor" replace />} />
        </Routes>
      </Suspense>
    </NavShell>
  );
}

const SEL = "maganty_d_patient";

/** /doctor/patients/:id - remember the patient and open their plan. */
function OpenPatient() {
  const { id } = useParams();
  save(SEL, id ?? null);
  return <Navigate to="/doctor/plan" replace />;
}

/** Patient picker shared by the Plan and History tabs (approved patients only). */
function Selected({ children }: { children: (id: number) => React.ReactNode }) {
  const { t } = useI18n();
  const [list, setList] = useState<DocPatient[] | null>(null);
  const [sel, setSel] = useState<number | null>(() => Number(load(SEL)) || null);
  useEffect(() => { api<DocPatient[]>("/doctor/patients").then((l) => setList(l.filter((p) => p.status === "accepted"))).catch(() => setList([])); }, []);
  if (!list) return <p className="status-sub" role="status">{t("loading")}</p>;
  if (!list.length) return <p className="notice info">{t("doctorEmpty")}</p>;
  const cur = list.find((p) => p.patient.user_id === sel) ?? list[0];
  return (
    <>
      <div className="field">
        <label htmlFor="doc-pick">{t("pickPatient")}</label>
        <select id="doc-pick" className="input" value={cur.patient.user_id}
          onChange={(e) => { setSel(Number(e.target.value)); save(SEL, e.target.value); }}>
          {list.map((p) => <option key={p.patient.user_id} value={p.patient.user_id}>{p.patient.name}</option>)}
        </select>
      </div>
      {children(cur.patient.user_id)}
    </>
  );
}

function Patients() {
  const { t } = useI18n();
  const toast = useToast();
  const [list, setList] = useState<DocPatient[] | null>(null);
  const [contact, setContact] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const reload = useCallback(async () => { try { setList(await api<DocPatient[]>("/doctor/patients")); } catch { /* banner */ } }, []);
  useEffect(() => { reload(); }, [reload]);
  const request = async (e: FormEvent) => {
    e.preventDefault();
    if (contact.trim().length < 3) { setErr(t("errRequired")); return; }
    setErr(null);
    try { await api("/doctor/requests", { method: "POST", body: { contact: contact.trim() } }); setContact(""); toast(t("reqSent"), "ok"); reload(); }
    catch (x) { setErr(x instanceof ApiError && x.status === 404 ? t("errNoPatient") : x instanceof ApiError && x.status === 409 ? t("errAlreadyReq") : t("errGeneric")); }
  };
  return (
    <>
      <h1 className="status-title">{t("doctorHome")}</h1>
      <p className="hint">{t("docNoLive")}</p>
      {list && !list.length && <p className="notice info">{t("doctorEmpty")}</p>}
      <ul className="list">
        {(list ?? []).map((p) => (
          <li key={p.link_id} className="card row-between">
            <span><b>{p.patient.name}</b> <span className={`chip st-${p.status}`}>{t(`st_${p.status}` as Key)}</span></span>
            {p.status === "accepted" && <Link className="btn primary" to={`/doctor/patients/${p.patient.user_id}`}>{t("openPatient")}</Link>}
          </li>
        ))}
      </ul>
      <form className="card" onSubmit={request} noValidate aria-labelledby="req-h">
        <h2 id="req-h">{t("reqTitle")}</h2>
        <Field id="req-contact" label={t("reqContact")} dir="ltr" value={contact} onChange={setContact} error={err} />
        <button type="submit" className="btn primary">{t("reqBtn")}</button>
      </form>
    </>
  );
}

function PlanEditor({ id }: { id: number }) {
  const { t } = useI18n();
  return (
    <>
      <h1 className="status-title">{t("planT")}</h1>
      <PlanManager doctorPatient={id} />
    </>
  );
}

function DocHistory({ id }: { id: number }) {
  const { t, lang } = useI18n();
  const [h, setH] = useState<HistoryItem[] | null>(null);
  useEffect(() => { setH(null); api<HistoryItem[]>(`/doctor/patients/${id}/history`).then(setH).catch(() => setH([])); }, [id]);
  return (
    <>
      <h1 className="status-title">{t("historyT")}</h1>
      <p className="hint">{t("docNoLive")}</p>
      {h && !h.length && <p className="hint">{t("noHistory")}</p>}
      <ul className="list">
        {(h ?? []).map((x) => (
          <li key={x.alert_id} className="item hist">
            <b>{x.outcome ? t(`out_${x.outcome}` as Key) : "—"}</b>
            <span dir="ltr">{x.readings.heart_rate} bpm · {x.readings.oxygen}%</span>
            <span>{x.reasons.map((r) => t(`r_${r}` as Key)).join(", ")}</span>
            {x.answers.length > 0 && <span className="hint">{x.answers.map((a) => `${a.question} — ${a.answer}`).join(" · ")}</span>}
            <small>{timeAgo(x.time, lang)}</small>
          </li>
        ))}
      </ul>
    </>
  );
}
