import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useI18n, type Key } from "../i18n";
import { api } from "../lib/api";
import type { AppointmentView, PlanItem, ReminderView } from "../lib/types";
import { useToast } from "../components/ui";
import { Field } from "../components/forms";

const TYPES: PlanItem["item_type"][] = ["medicine", "food_eat", "food_avoid", "activity_avoid", "restriction"];
const SECTION: Record<PlanItem["item_type"], Key> = {
  medicine: "medicinesT", food_eat: "foodEatT", food_avoid: "foodAvoidT", activity_avoid: "activityAvoidT", restriction: "restrictionsT",
};
const ICON: Record<PlanItem["item_type"], string> = { medicine: "💊", food_eat: "🥗", food_avoid: "🚫", activity_avoid: "⛔", restriction: "⚠" };

/** The health plan (medicines with dose + reminder times, foods, activities, restrictions) and appointments.
 *  `doctorPatient` = a doctor editing an approved patient's plan; otherwise the patient's own plan. */
export function PlanManager({ doctorPatient }: { doctorPatient?: number }) {
  const { t, lang } = useI18n();
  const toast = useToast();
  const base = doctorPatient ? `/doctor/patients/${doctorPatient}` : "/me";
  const [items, setItems] = useState<PlanItem[] | null>(null);
  const [appts, setAppts] = useState<AppointmentView[]>([]);
  const [today, setToday] = useState<ReminderView[]>([]);
  const reload = useCallback(async () => {
    try {
      if (doctorPatient) {
        const r = await api<{ items: PlanItem[]; appointments: AppointmentView[] }>(`${base}/plan`);
        setItems(r.items); setAppts(r.appointments);
      } else {
        const [i, a, rem] = await Promise.all([api<PlanItem[]>("/me/medical-plan"), api<AppointmentView[]>("/me/appointments"),
          api<{ today: ReminderView[] }>("/me/reminders")]);
        setItems(i); setAppts(a); setToday(rem.today);
      }
    } catch { /* banner */ }
  }, [base, doctorPatient]);
  useEffect(() => { reload(); }, [reload]);
  const del = async (url: string) => { try { await api(url, { method: "DELETE" }); reload(); } catch { toast(t("errGeneric"), "error"); } };
  const fmt = (iso: string) => new Date(iso).toLocaleString(lang === "darija" ? "ar-MA" : lang, { dateStyle: "medium", timeStyle: "short" });
  const time = (iso: string) => new Date(iso).toLocaleTimeString(lang === "darija" ? "ar-MA" : lang, { timeStyle: "short" });
  if (!items) return <p className="status-sub" role="status">{t("loading")}</p>;
  return (
    <div className="stack">
      {!doctorPatient && (
        <section className="card" aria-labelledby="today-h">
          <h2 id="today-h">{t("todayDoses")}</h2>
          {!today.length && <p className="hint">{t("noDosesToday")}</p>}
          <ul className="list compact">
            {today.map((r) => <li key={r.reminder_id} className="row-between"><span>{time(r.due_at)} · {r.title}</span>
              <span className={`chip dose-${r.status}`}>{t(`st_${r.status}` as Key)}</span></li>)}
          </ul>
        </section>
      )}
      {TYPES.map((ty) => {
        const list = items.filter((i) => i.item_type === ty);
        if (!list.length) return null;
        return (
          <section key={ty} className="card" aria-labelledby={`pl-${ty}`}>
            <h2 id={`pl-${ty}`}><span aria-hidden="true">{ICON[ty]}</span> {t(SECTION[ty])}</h2>
            <ul className="list">
              {list.map((p) => (
                <li key={p.plan_id} className="item row-between">
                  <span><b>{p.item}</b>{p.dose ? ` · ${p.dose}` : ""}{p.times.length ? ` · ⏰ ${p.times.join(", ")}` : ""}
                    {p.notes ? <span className="hint"> · {p.notes}</span> : null}</span>
                  <button type="button" className="btn" onClick={() => del(`${base}/${doctorPatient ? "plan" : "medical-plan"}/${p.plan_id}`)}
                    aria-label={`${t("remove")} ${p.item}`}>{t("remove")}</button>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      <AddItem base={base} doctor={!!doctorPatient} onDone={reload} />
      <section className="card" aria-labelledby="appt-h">
        <h2 id="appt-h"><span aria-hidden="true">📅</span> {t("appointmentsT")}</h2>
        {!appts.length && <p className="hint">{t("noAppts")}</p>}
        <ul className="list">
          {appts.map((a) => (
            <li key={a.appointment_id} className="item row-between">
              <span><b>{a.title}</b> · {fmt(a.at)}{a.place ? ` · ${a.place}` : ""}
                {a.attended != null && <span className={`chip ${a.attended ? "st-accepted" : "st-declined"}`}> {a.attended ? t("attendedYes") : t("attendedNo")}</span>}</span>
              <button type="button" className="btn" onClick={() => del(`${base}/appointments/${a.appointment_id}`)} aria-label={`${t("remove")} ${a.title}`}>{t("remove")}</button>
            </li>
          ))}
        </ul>
        <AddAppointment base={base} onDone={reload} />
      </section>
    </div>
  );
}

function AddItem({ base, doctor, onDone }: { base: string; doctor: boolean; onDone: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [type, setType] = useState<PlanItem["item_type"]>("medicine");
  const [item, setItem] = useState(""), [dose, setDose] = useState(""), [time, setTime] = useState("08:00");
  const [times, setTimes] = useState<string[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!item.trim()) { setErr(t("errRequired")); return; }
    setErr(null);
    try {
      await api(`${base}/${doctor ? "plan" : "medical-plan"}`, { method: "POST", body: {
        item_type: type, item: item.trim(), dose: type === "medicine" && dose.trim() ? dose.trim() : null, times: type === "medicine" ? times : [] } });
      setItem(""); setDose(""); setTimes([]); onDone();
    } catch { toast(t("errGeneric"), "error"); }
  };
  return (
    <form className="card" onSubmit={submit} noValidate aria-labelledby="add-h">
      <h2 id="add-h">{t("addItem")}</h2>
      <div className="field">
        <label htmlFor="pl-type">{t("whatL")}</label>
        <select id="pl-type" className="input" value={type} onChange={(e) => setType(e.target.value as PlanItem["item_type"])}>
          {TYPES.map((x) => <option key={x} value={x}>{t(`type_${x}` as Key)}</option>)}
        </select>
      </div>
      <Field id="plan-item" label={t(`type_${type}` as Key)} hint={type === "medicine" ? t("itemPh") : undefined} value={item} onChange={setItem} error={err} />
      {type === "medicine" && (
        <>
          <Field id="plan-dose" label={t("doseL")} value={dose} onChange={setDose} />
          <div className="field">
            <label htmlFor="plan-time">{t("timesL")}</label>
            <div className="row">
              <input id="plan-time" className="input" type="time" value={time} onChange={(e) => setTime(e.target.value)} />
              <button type="button" className="btn" onClick={() => time && !times.includes(time) && setTimes([...times, time].sort())}>{t("addTime")}</button>
            </div>
            {times.length > 0 && <div className="row chips">{times.map((x) => (
              <button key={x} type="button" className="chip" onClick={() => setTimes(times.filter((y) => y !== x))} aria-label={`${t("remove")} ${x}`}>⏰ {x} ✕</button>
            ))}</div>}
          </div>
        </>
      )}
      <button type="submit" className="btn primary">{t("addItem")}</button>
    </form>
  );
}

function AddAppointment({ base, onDone }: { base: string; onDone: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [title, setTitle] = useState(""), [when, setWhen] = useState(""), [place, setPlace] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !when) { setErr(t("errRequired")); return; }
    setErr(null);
    try {
      await api(`${base}/appointments`, { method: "POST", body: { title: title.trim(), at: new Date(when).toISOString(), place: place.trim() || null } });
      setTitle(""); setWhen(""); setPlace(""); onDone();
    } catch { toast(t("errGeneric"), "error"); }
  };
  return (
    <form className="stack" onSubmit={submit} noValidate>
      <Field id="ap-title" label={t("apptTitle")} value={title} onChange={setTitle} error={err} />
      <div className="field"><label htmlFor="ap-when">{t("whenL")}</label>
        <input id="ap-when" className="input" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} /></div>
      <Field id="ap-place" label={t("whereL")} value={place} onChange={setPlace} />
      <button type="submit" className="btn">{t("addAppt")}</button>
    </form>
  );
}
