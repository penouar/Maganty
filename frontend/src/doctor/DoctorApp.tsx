import { lazy, Suspense, useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, Route, Routes, useParams } from "react-router-dom";
import { useI18n, type Key } from "../i18n";
import { api, ApiError } from "../lib/api";
import { useSession } from "../lib/session";
import type { HistoryItem } from "../lib/types";
import { LangSelect, timeAgo, useToast } from "../components/ui";
import { Field } from "../components/forms";

const Account = lazy(() => import("../pages/Account"));

type DocPatient = { link_id: number; status: "pending" | "accepted"; patient: { user_id: number; name: string; phone?: string } };
type PlanItem = { plan_id: number; item_type: "medicine" | "restriction"; item: string };
type Detail = { patient: { user_id: number; name: string; phone: string }; plan: PlanItem[]; history: HistoryItem[] };

/** Doctor: ask a patient for access; once approved, edit the medical plan and read finished alerts.
 *  Doctors never receive live alerts (those go to the patient's caregivers). */
export default function DoctorApp() {
  const { t, dir } = useI18n();
  const { session } = useSession();
  const back = (to: string) => <Link className="btn ghost" to={to} style={{ justifySelf: "start" }}>{dir === "rtl" ? "→" : "←"} {t("back")}</Link>;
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
            <Route index element={<Patients />} />
            <Route path="patients/:id" element={<>{back("/doctor")}<PatientDetail /></>} />
            <Route path="account" element={<>{back("/doctor")}<Account /></>} />
            <Route path="*" element={<Navigate to="/doctor" replace />} />
          </Routes>
        </Suspense>
      </main>
    </div>
  );
}

function Patients() {
  const { t } = useI18n();
  const { logout } = useSession();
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
      <button type="button" className="btn ghost" onClick={() => logout()}>{t("signOut")}</button>
    </>
  );
}

function PatientDetail() {
  const { t, lang } = useI18n();
  const { id } = useParams();
  const [d, setD] = useState<Detail | null>(null);
  const [missing, setMissing] = useState(false);
  const [type, setType] = useState<PlanItem["item_type"]>("medicine");
  const [text, setText] = useState("");
  const reload = useCallback(async () => {
    try { setD(await api<Detail>(`/doctor/patients/${id}`)); } catch (x) { if (x instanceof ApiError && x.status === 404) setMissing(true); }
  }, [id]);
  useEffect(() => { reload(); }, [reload]);
  if (missing) return <Navigate to="/doctor" replace />;
  if (!d) return <p className="status-sub" role="status">{t("loading")}</p>;
  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    try { await api(`/doctor/patients/${id}/plan`, { method: "POST", body: { item_type: type, item: text.trim() } }); setText(""); reload(); } catch { /* banner */ }
  };
  const remove = async (planId: number) => { try { await api(`/doctor/patients/${id}/plan/${planId}`, { method: "DELETE" }); reload(); } catch { /* banner */ } };
  return (
    <>
      <h1 className="status-title">{d.patient.name}</h1>
      <p className="hint" dir="ltr">{d.patient.phone}</p>
      <section className="card" aria-labelledby="plan-h">
        <h2 id="plan-h">{t("planT")}</h2>
        <ul className="list">
          {d.plan.map((p) => (
            <li key={p.plan_id} className="item row-between">
              <span>{p.item_type === "medicine" ? "💊" : "⛔"} {p.item}</span>
              <button type="button" className="btn" onClick={() => remove(p.plan_id)} aria-label={`${t("remove")} ${p.item}`}>{t("remove")}</button>
            </li>
          ))}
        </ul>
        <form onSubmit={add} className="stack" noValidate>
          <div className="field">
            <label htmlFor="doc-type">{t("medicine")} / {t("restriction")}</label>
            <select id="doc-type" className="input" value={type} onChange={(e) => setType(e.target.value as PlanItem["item_type"])}>
              <option value="medicine">{t("medicine")}</option><option value="restriction">{t("restriction")}</option>
            </select>
          </div>
          <Field id="doc-item" label={type === "medicine" ? t("medicine") : t("restriction")} hint={t("itemPh")} value={text} onChange={setText} />
          <button type="submit" className="btn primary">{t("addItem")}</button>
        </form>
      </section>
      <section className="card" aria-labelledby="hist-h">
        <h2 id="hist-h">{t("historyT")}</h2>
        {!d.history.length && <p className="hint">{t("noHistory")}</p>}
        <ul className="list">
          {d.history.map((h) => (
            <li key={h.alert_id} className="item hist">
              <b>{h.outcome ? t(`out_${h.outcome}` as Key) : "—"}</b>
              <span dir="ltr">{h.readings.heart_rate} bpm · {h.readings.oxygen}%</span>
              <span>{h.reasons.map((r) => t(`r_${r}` as Key)).join(", ")}</span>
              <small>{timeAgo(h.time, lang)}</small>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
