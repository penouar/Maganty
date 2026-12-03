import { Link } from "react-router-dom";
import { ReachLine } from "./Caregivers";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { useI18n, type Key } from "../i18n";
import { useCountdown } from "../lib/hooks";
import { speech } from "../lib/speech";
import { Bar, StatusCircle } from "../components/ui";
import type { PatientAlert, PatientState } from "../lib/types";
import { resultText, type View } from "./model";
import { usePatient } from "./PatientContext";
import { VoiceBlock } from "./Voice";

const odd = (S: PatientState) => {
  const r = S.latest_reading;
  return !!r && !S.paused && (r.heart_rate > 120 || r.heart_rate < 40 || r.oxygen < 92);
};

export function Vitals({ S }: { S: PatientState }) {
  const { t } = useI18n();
  const r = S.latest_reading;
  if (!r) return <p className="status-sub" style={{ margin: "0 auto" }}>{t("noReading")}</p>;
  return (
    <div className="vitals" dir="ltr" aria-label={`${t("heartRate")} ${r.heart_rate}, ${t("oxygenLbl")} ${r.oxygen}%`}>
      <span><b>{r.heart_rate}</b> bpm</span><span><b>{r.oxygen}</b>% SpO₂</span>
    </div>
  );
}

/** Patient home: one big colour circle + one big button (PRD). */
/** v4 design: the live heart rate (big number + sparkline of the last readings), one sentence, one big button. */
function HeartLive({ S, alert = false, small = false }: { S: PatientState; alert?: boolean; small?: boolean }) {
  const r = S.latest_reading;
  const hist = useRef<{ t: string; hr: number }[]>([]);
  if (r && hist.current[hist.current.length - 1]?.t !== r.time) hist.current = [...hist.current, { t: r.time, hr: r.heart_rate }].slice(-40);
  const pts = hist.current.length > 1 ? hist.current : r ? [{ t: "a", hr: r.heart_rate }, { t: "b", hr: r.heart_rate }] : [];
  const y = (v: number) => (58 - (Math.min(Math.max(v, 40), 150) - 40) / 110 * 54).toFixed(1);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${(i / (pts.length - 1) * 200).toFixed(1)} ${y(p.hr)}`).join("");
  return (
    <div className={`live-hr ${alert ? "bad" : ""}`} dir="ltr">
      <div className={`num ${small ? "s" : ""}`}><span className="hrn">{S.paused || !r ? "--" : r.heart_rate}</span><small>bpm</small>
        {!small && r && !S.paused && <small className="o2">· {r.oxygen}% SpO₂</small>}</div>
      {!small && (
        <svg className="g" viewBox="0 0 200 60" preserveAspectRatio="none" aria-hidden="true">
          {!S.paused && d && <path className="ga" d={d + "L200 60L0 60Z"} />}
          <path className="gl" d={S.paused || !d ? "M0 50L200 50" : d} />
        </svg>
      )}
    </div>
  );
}

export function Home({ S }: { S: PatientState }) {
  const { t } = useI18n();
  const { act, busy } = usePatient();
  const unusual = odd(S);
  return (
    <>
      <div className="v4-mid">
        <HeartLive S={S} alert={unusual} />
        <h1 className="q home-q">{S.paused ? t("pausedT") : unusual ? t("unusual") : t("idle")}</h1>
        <p className="sub">{S.paused ? t("pausedS") : unusual ? t("unusualS") : S.latest_reading ? t("idleS") : t("noReading")}</p>
      </div>
      {S.remeasure && <p className="notice info" role="status"><span aria-hidden="true">⌚ </span>{t("remeasure")}</p>}
      <Reminders S={S} />
      <Warnings S={S} />
      <div className="foot">
        {S.paused
          ? <button type="button" className="btn big primary" disabled={busy} onClick={() => act("pause", "false")}>{t("resume")}</button>
          : <button type="button" className="btn big primary" disabled={busy} onClick={() => act("manual")}>{t("dont")}</button>}
        <button type="button" className="btn sos" disabled={busy} onClick={() => act("sos")}>{t("sos")}</button>
        {!S.paused && <button type="button" className="btn ghost" disabled={busy} onClick={() => act("pause", "true")}>{t("pause")}</button>}
      </div>
    </>
  );
}

const REM_TITLE: Record<string, Key> = { medicine: "remMed", restriction: "remTip", appointment: "remAppt", attended: "remAttended" };
const REM_BTN: Record<string, Key> = { taken: "taken", later: "laterBtn", seen: "gotIt", yes: "wentYes", no: "wentNo" };

/** Phase F: medicine (Taken / Later), the day's restrictions, appointments, "did you go?". Two at a time. */
function Reminders({ S }: { S: PatientState }) {
  const { t } = useI18n();
  const { refresh } = usePatient();
  const [busy, setBusy] = useState<number | null>(null);
  if (!S.reminders?.length) return null;
  const order = (a: string) => (a === "taken" || a === "seen" || a === "yes" ? 0 : 1);
  const answer = async (id: number, action: string) => {
    setBusy(id);
    try { await api(`/me/reminders/${id}`, { method: "POST", body: { action } }); await refresh(); } catch { /* banner */ } finally { setBusy(null); }
  };
  return (
    <div className="reminders">
      {S.reminders.slice(0, 2).map((r) => (
        <div key={r.reminder_id} className={`card reminder ${r.kind}`} role="region" aria-label={t(REM_TITLE[r.kind])}>
          <span className="hint">{t(REM_TITLE[r.kind])}</span>
          <b>{r.kind === "medicine" ? "💊 " : r.kind === "restriction" ? "⚠ " : "📅 "}{r.title}</b>
          <div className="row">
            {[...r.actions].sort((a, b) => order(a) - order(b)).map((a) => (
              <button key={a} type="button" className={`btn ${order(a) === 0 ? "primary" : ""}`} disabled={busy === r.reminder_id}
                onClick={() => answer(r.reminder_id, a)}>{t(REM_BTN[a])}</button>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

/** Visible, persistent safety warnings on the home screen (PRD: the patient must know what will NOT happen). */
function Warnings({ S }: { S: PatientState }) {
  const { t } = useI18n();
  return (
    <div className="warnings">
      {S.doctor_requests > 0 && (
        <p className="notice info" role="note">{t("doctorReqBanner")} <Link className="link" to="/patient/caregivers#doctors">{t("review")}</Link></p>
      )}
      {!S.call_consent && (
        <p className="notice" role="note"><span aria-hidden="true">⚠ </span>{t("warnNoCall")} <Link className="link" to="/patient/settings#consent">{t("change")}</Link></p>
      )}
      {!S.caregivers.length && (
        <p className="notice" role="note"><span aria-hidden="true">⚠ </span>{t("warnNoCg")} <Link className="link" to="/patient/caregivers">{t("change")}</Link></p>
      )}
      {S.caregiver_status.length > 0 && (
        <div className="who-alerted">
          <span className="hint">{t("whoAlerted")}</span>
          <ul>{S.caregiver_status.map((c) => <li key={c.name}><b>{c.name}</b> <ReachLine r={c} /></li>)}</ul>
        </div>
      )}
    </div>
  );
}

function Countdown({ a, label, tone }: { a: PatientAlert; label: string; tone?: "accent" | "red" | "amber" }) {
  const cd = useCountdown(a.seconds_left, `${a.alert_id}:${a.state}:${a.question?.qa_id ?? ""}`);
  if (!cd) return null;
  return (
    <div role="timer" aria-label={`${label} ${cd.left}`}>
      <div className="timer"><span>{label}</span><span>{cd.left}s</span></div>
      <Bar fraction={cd.fraction} tone={tone} />
    </div>
  );
}

export function Asking({ S, a }: { S: PatientState; a: PatientAlert }) {
  const { t } = useI18n();
  const { act, busy, voicePhase, setVoicePhase } = usePatient();
  const q = a.question!;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus(); }, [q.qa_id]);
  const tap = (value: string) => {
    if (voicePhase !== "idle") { speech.input.stop(); setVoicePhase("idle"); }  // a tap always wins (it ends the pause)
    act("answer", value);
  };
  const two = q.choices.length > 3 || voicePhase !== "idle";
  return (
    <>
      <div className="qmeta" aria-hidden="true">
        {Array.from({ length: S.max_questions }, (_, i) => <i key={i} className={i < q.number ? "on" : ""} />)}
      </div>
      <h1 ref={heading} tabIndex={-1} className="question" dir="auto">{q.text}</h1>
      <span className="sr-only">{t("qn", { n: q.number, m: S.max_questions })}</span>
      {a.speaking
        ? <p className="timer" style={{ color: "var(--green)" }}>⏸ {t("speakPause", { n: a.pause_left_seconds })}</p>
        : <Countdown a={a} label="" />}
      <VoiceBlock />
      <div className={`choices ${two ? "two" : ""}`}>
        {q.choices.map((c) => (
          <button key={c.value} type="button" className="btn" disabled={busy} onClick={() => tap(c.value)}>{c.label}</button>
        ))}
      </div>
      <div className="foot">
        <button type="button" className="btn sos" disabled={busy} onClick={() => act("sos")}>{t("sos")}</button>
        <button type="button" className="btn ghost" disabled={busy} onClick={() => act("stopQ")}>{t("stopQ")}</button>
      </div>
    </>
  );
}

export function Approve({ S, a }: { S: PatientState; a: PatientAlert }) {
  const { t, names } = useI18n();
  const { act, busy } = usePatient();
  return (
    <>
      <StatusCircle tone="orange" icon="?" label={t("ask", { c: names(S.caregivers) })} sub={t("askS")} />
      <Countdown a={a} label="" tone="amber" />
      <div className="choices two">
        <button type="button" className="btn big primary" disabled={busy} onClick={() => act("approve", "true")}>{t("yes")}</button>
        <button type="button" className="btn big" disabled={busy} onClick={() => act("approve", "false")}>{t("no")}</button>
      </div>
      <button type="button" className="btn sos" disabled={busy} onClick={() => act("sos")}>{t("sos")}</button>
    </>
  );
}

export function Waiting({ S, a }: { S: PatientState; a: PatientAlert }) {
  const { t, names } = useI18n();
  const { act, busy } = usePatient();
  const cg = a.actions.find((x) => x.tool === "send_caregiver_alert");
  return (
    <>
      <StatusCircle tone="orange" icon="…" label={t("wait", { c: names(S.caregivers) })} />
      {cg && cg.recipients.length > 0 && (
        <div className="card" aria-live="polite">
          {cg.recipients.map((r) => (
            <div className="rec" key={r.name}><b>{r.name}</b><span className={`chip ${r.status}`}>{t(`rs_${r.status}`)}</span></div>
          ))}
        </div>
      )}
      <Countdown a={a} label={t("waitS")} tone="red" />
      <button type="button" className="btn sos" disabled={busy} onClick={() => act("sos")}>{t("sos")}</button>
    </>
  );
}

/** Full-screen red emergency flow - overrides every other screen and the navigation. */
export function Emergency({ a }: { a: PatientAlert }) {
  const { t } = useI18n();
  const { act, busy } = usePatient();
  const cd = useCountdown(a.seconds_left, `${a.alert_id}:${a.state}`);
  const stopBtn = useRef<HTMLButtonElement>(null);
  useEffect(() => { stopBtn.current?.focus(); }, [a.state]);
  if (a.state === "calling") {
    return (
      <main className="emergency" role="alert">
        <h1>{t("calling")}</h1>
        <p>{t("callingS")}</p>
      </main>
    );
  }
  const willCall = a.actions.some((x) => x.tool === "place_call");  // no call consent: only the caregivers are alerted
  return (
    <main className="emergency" role="alert">
      <h1>{willCall ? t("emg") : t("emgNoCall")}</h1>
      <div className="count" aria-live="assertive">{cd ? cd.left : ""}</div>
      <p>{willCall ? t("emgS") : t("emgNoCallS")}</p>
      <button ref={stopBtn} type="button" className="btn" disabled={busy} onClick={() => act("cancel")}>{t("stop")}</button>
    </main>
  );
}

export function ResultScreen({ v }: { v: Extract<View, { kind: "result" }> }) {
  const { t, names } = useI18n();
  const { dismiss } = usePatient();
  const [title, sub] = resultText(v, t, names);
  const why = v.a.reasons?.length ? (
    <details className="card why-card">
      <summary>{t("whyShort")}</summary>
      <ul className="why">{v.a.reasons.map((r) => <li key={r}>{t(`r_${r}` as Key)}</li>)}</ul>
    </details>
  ) : null;
  const tone = v.r === "called" || v.r === "callFail" ? "red" : ["fine", "stopped", "cancelled", "come", "onway"].includes(v.r) ? "green" : "orange";
  const icon = tone === "green" ? "✓" : tone === "red" ? "!" : "i";
  return (
    <>
      <StatusCircle tone={tone} icon={icon} label={title} sub={sub} />
      {why}
      <button type="button" className="btn big primary" onClick={dismiss}>{t("okb")}</button>
    </>
  );
}

/** Phase F: the emergency button pressed with no connection. The phone counts down and "calls" 15 itself
 *  (simulated); the server is told as soon as the connection is back. */
export function OfflineEmergency() {
  const { t } = useI18n();
  const { offlineSos, cancelOfflineSos } = usePatient();
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const id = window.setInterval(() => setNow(Date.now()), 250); return () => window.clearInterval(id); }, []);
  const stop = useRef<HTMLButtonElement>(null);
  useEffect(() => { stop.current?.focus(); }, []);
  if (!offlineSos) return null;
  if (offlineSos.phase === "called") {
    return (
      <main className="emergency" role="alert">
        <h1>{t("offlineCalled")}</h1>
        <p>{t("offlineCalledS")}</p>
        <button type="button" className="btn" onClick={cancelOfflineSos}>{t("okb")}</button>
      </main>
    );
  }
  return (
    <main className="emergency" role="alert">
      <h1>{t("offlineSos")}</h1>
      <p>{t("offlineSosS")}</p>
      <div className="count" aria-live="assertive">{Math.max(0, Math.ceil((offlineSos.endsAt - now) / 1000))}</div>
      <button ref={stop} type="button" className="btn" onClick={cancelOfflineSos}>{t("stop")}</button>
    </main>
  );
}
