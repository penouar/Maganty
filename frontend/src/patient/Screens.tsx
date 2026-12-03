import { Link } from "react-router-dom";
import { ReachLine } from "./Caregivers";
import { useEffect, useRef } from "react";
import { useI18n } from "../i18n";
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
export function Home({ S }: { S: PatientState }) {
  const { t } = useI18n();
  const { act, busy } = usePatient();
  const unusual = odd(S);
  return (
    <>
      <StatusCircle tone={S.paused ? "grey" : unusual ? "orange" : "green"} icon={S.paused ? "⏸" : unusual ? "!" : "✓"}
        label={S.paused ? t("pausedT") : unusual ? t("unusual") : t("idle")}
        sub={S.paused ? t("pausedS") : unusual ? t("unusualS") : S.latest_reading ? t("idleS") : t("noReading")} />
      <Vitals S={S} />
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
  const tone = v.r === "called" || v.r === "callFail" ? "red" : ["fine", "stopped", "cancelled", "come"].includes(v.r) ? "green" : "orange";
  const icon = tone === "green" ? "✓" : tone === "red" ? "!" : "i";
  return (
    <>
      <StatusCircle tone={tone} icon={icon} label={title} sub={sub} />
      <button type="button" className="btn big primary" onClick={dismiss}>{t("okb")}</button>
    </>
  );
}
