import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Link, Navigate, Route, Routes, useMatch, useNavigate } from "react-router-dom";
import { useI18n, type Key } from "../i18n";
import { api } from "../lib/api";
import { useCountdown, usePoll } from "../lib/hooks";
import { loadJSON, save } from "../lib/storage";
import { useSession } from "../lib/session";
import { LangSelect, StatusCircle, timeAgo, useToast } from "../components/ui";
import type { CaregiverAlert, CaregiverPatient, HistoryItem, Invitation, Notification } from "../lib/types";
import { relLabel } from "../patient/Caregivers";
import { DisplaySettings, NavShell, TestNotification, type Tab } from "../components/nav";
import { inQuietHours } from "../lib/display";

const Account = lazy(() => import("../pages/Account"));

// ------------------------------------------------------------------ text helpers
function noteText(n: Notification, t: (k: Key, v?: Record<string, string | number>) => string): [string, string] {
  const d = n.data || {}, p = d.patient || "";
  if (n.kind === "invitation") return [t("nInvite", { p }), t("nInviteB")];
  if (n.kind === "missed_medicine") return [t("nMissed", { p }), t("nMissedB")];
  if (n.kind === "test") return [t("testTitle"), t("testSent")];
  const title = d.category === "call_failed" ? t("nFail", { p }) : d.category === "emergency" ? t("nEm", { p }) : t("nAtt", { p });
  if (d.category === "call_failed") return [title, t("nFailB")];
  const body = (d.reasons || []).map((k) => t(`r_${k}` as Key)).join(", ");
  return [title, body ? body.charAt(0).toUpperCase() + body.slice(1) + "." : ""];
}

function whyBullets(d: CaregiverAlert, t: (k: Key, v?: Record<string, string | number>) => string): string[] {
  const p = d.patient.name, out: string[] = [], hr = d.readings.heart_rate, o2 = d.readings.oxygen;
  if (d.trigger_source === "sos") out.push(t("wSos", { p }));
  else if (d.trigger_source === "manual") out.push(t("wManual", { p }));
  else if (d.trigger_source === "fall") out.push(t("wFall", { p }));
  if (o2 < 92) out.push(t("wO2", { n: o2 }));
  if (hr > 120) out.push(t("wHigh", { n: hr })); else if (hr < 40) out.push(t("wLow", { n: hr }));
  const map: Record<string, string> = { how_feel: "a_", exertion: "ex_", persists_at_rest: "rest_", medicine: "med_" };
  d.symptoms.forEach((s) => {
    const k = (map[s.key] || "") + s.answer;
    const known = map[s.key] && t(k as Key) !== k;
    if (known) out.push(t(k as Key));
    else if (s.question_label && s.answer_label && s.source !== "voice") out.push(`${s.question_label} ${s.answer_label}`);
    else out.push(`“${s.transcript || s.answer}”`);
  });
  if (d.stop_reason === "no_answer") out.push(t("wNoAns", { p }));
  if (d.uncertain) out.push(t("wUnsure"));
  if (d.escalated && d.trigger_source !== "sos") out.push(t("wLate"));
  return out;
}

const beep = (() => {
  let ctx: AudioContext | null = null;
  return () => {
    try {
      ctx = ctx || new AudioContext();
      for (let i = 0; i < 3; i++) {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.connect(g); g.connect(ctx.destination); o.frequency.value = 880; g.gain.value = 0.15;
        o.start(ctx.currentTime + i * 0.35); o.stop(ctx.currentTime + i * 0.35 + 0.2);
      }
    } catch { /* no audio before the first tap in some browsers */ }
  };
})();

// ------------------------------------------------------------------ the app
export default function CaregiverApp() {
  const { t, lang } = useI18n();
  const { session } = useSession();
  const nav = useNavigate();
  const m = useMatch("/caregiver/alerts/:id");
  const openId = m ? Number(m.params.id) : null;  // the open alert lives in the URL (deep link / reload safe)
  const [notes, setNotes] = useState<Notification[]>([]);
  const [unread, setUnread] = useState(0);
  const [patients, setPatients] = useState<CaregiverPatient[] | null>(null);
  const [detail, setDetail] = useState<CaregiverAlert | null>(null);
  const [invites, setInvites] = useState<Invitation[]>([]);
  const [live, setLive] = useState<boolean | null>(null);
  const [laterIds, setLaterIds] = useState<Set<number>>(() => new Set(loadJSON<number[]>("maganty_later", [])));
  const [quiet, setQuiet] = useState<{ start: string | null; end: string | null }>({ start: null, end: null });
  const [busy, setBusy] = useState(false);
  const acked = useRef(new Set<number>());

  const ack = useCallback(async (n: Notification) => {  // the only proof of delivery: this app received it
    if (n.delivered_at || acked.current.has(n.notification_id)) return;
    acked.current.add(n.notification_id);
    try { await api(`/notifications/${n.notification_id}/delivered`, { method: "POST" }); } catch { acked.current.delete(n.notification_id); }
  }, []);

  const poll = useCallback(async () => {
    const [ps, inbox, inv] = await Promise.all([
      api<CaregiverPatient[]>("/caregiver/patients"),
      api<{ unread: number; items: Notification[] }>("/notifications"),
      api<Invitation[]>("/caregiver/invitations"),
    ]);
    setPatients(ps); setNotes(inbox.items); setUnread(inbox.unread); setInvites(inv);
    inbox.items.forEach(ack);
    if (openId != null) {
      try { setDetail(await api<CaregiverAlert>(`/caregiver/alerts/${openId}`)); }
      catch { setDetail(null); nav("/caregiver", { replace: true }); }  // e.g. the patient removed me
    } else setDetail(null);
  }, [ack, openId, nav]);
  usePoll(poll, 1500, [openId]);

  // tell the server whether this browser allows notifications (the patient sees "notifications are off"),
  // and read my quiet hours
  useEffect(() => {
    const perm = "Notification" in window ? Notification.permission : "unsupported";
    api("/notifications/presence", { method: "POST", body: { notifications: perm } }).catch(() => {});
    api<{ quiet_start: string | null; quiet_end: string | null }>("/auth/me")
      .then((me) => setQuiet({ start: me.quiet_start, end: me.quiet_end })).catch(() => {});
  }, []);

  // live stream (SSE) with a short-lived ticket; polling above is the fallback
  useEffect(() => {
    let es: EventSource | null = null, stopped = false, retry: number | undefined;
    const connect = async () => {
      try {
        const { ticket } = await api<{ ticket: string }>("/notifications/stream-ticket", { method: "POST" });
        if (stopped) return;
        es = new EventSource("/api/notifications/stream?ticket=" + encodeURIComponent(ticket));
        es.onopen = () => setLive(true);
        es.addEventListener("notification", (e) => {
          const n = JSON.parse((e as MessageEvent).data) as Notification;
          ack(n);
          setNotes((cur) => (cur.some((x) => x.notification_id === n.notification_id) ? cur : [n, ...cur]));
          if (!n.seen_at) setUnread((u) => u + 1);
        });
        es.onerror = () => {
          setLive(false);
          if (es && es.readyState === EventSource.CLOSED) { es = null; retry = window.setTimeout(connect, 5000); }
        };
      } catch { if (!stopped) retry = window.setTimeout(connect, 5000); }
    };
    connect();
    return () => { stopped = true; es?.close(); window.clearTimeout(retry); };
  }, [ack]);

  // pop-up: the newest unseen alert notification. Emergencies ALWAYS pop up and ring (no "Later", no quiet hours);
  // normal ones can be put off, and are silent during quiet hours (still in the Alerts list, with the badge).
  const hush = inQuietHours(quiet.start, quiet.end);
  const popup = notes.find((n) => !n.seen_at && n.alert_id && n.alert_id !== openId
    && (n.priority === "emergency" || (!laterIds.has(n.notification_id) && !hush))) || null;
  const ringing = useRef<number | null>(null);
  useEffect(() => {
    window.clearInterval(ringing.current ?? undefined);
    if (!popup) return;
    const ring = () => { beep(); try { navigator.vibrate?.(popup.priority === "emergency" ? [400, 150, 400, 150, 400] : 200); } catch { /* not allowed */ } };
    ring();
    if (popup.priority === "emergency") ringing.current = window.setInterval(ring, 2500);
    return () => window.clearInterval(ringing.current ?? undefined);
  }, [popup?.notification_id]);  // eslint-disable-line react-hooks/exhaustive-deps

  // the tab in the background (phone locked, other tab open): the title counts unread alerts, and the system shows a
  // notification for each new alert (an emergency stays on screen until clicked) - if the browser allows it
  useEffect(() => { document.title = unread ? `(${unread}) Maganty` : "Maganty"; return () => { document.title = "Maganty"; }; }, [unread]);
  const shown = useRef(new Set<number>());
  useEffect(() => {
    if (!popup || shown.current.has(popup.notification_id) || !document.hidden) return;
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    shown.current.add(popup.notification_id);
    const [title, body] = noteText(popup, t);
    try {
      const n = new Notification(title, { body, tag: `maganty-${popup.notification_id}`, requireInteraction: popup.priority === "emergency" });
      n.onclick = () => { window.focus(); open(popup.alert_id); n.close(); };
    } catch { /* some mobile browsers only allow notifications from a service worker */ }
  });  // eslint-disable-line react-hooks/exhaustive-deps

  const open = (alertId: number | null) => { if (alertId) nav(`/caregiver/alerts/${alertId}`); };
  const openNote = (n: Notification) => {
    if (n.alert_id) return open(n.alert_id);
    api(`/notifications/${n.notification_id}/seen`, { method: "POST" }).catch(() => {});
    if (n.kind === "invitation") nav("/caregiver/invitations");
  };
  const later = (n: Notification) => { const s = new Set(laterIds); s.add(n.notification_id); setLaterIds(s); save("maganty_later", JSON.stringify([...s].slice(-100))); };
  const confirm = async () => {
    if (!detail) return;
    setBusy(true);
    try { setDetail(await api<CaregiverAlert>(`/caregiver/alerts/${detail.alert_id}/confirm`, { method: "POST" })); } finally { setBusy(false); }
  };

  const tabs: Tab[] = [
    { to: "/caregiver", label: t("alertsT"), icon: "🔔", badge: unread || undefined, end: true },
    { to: "/caregiver/patients", label: t("patientsT"), icon: "👥" },
    { to: "/caregiver/invitations", label: t("invitesT"), icon: "📨", badge: invites.length || undefined },
    { to: "/caregiver/settings", label: t("settings"), icon: "⚙" },
  ];
  const header = (
    <header className="top">
      <div className="who"><b>{session?.name}</b>
        <span className={`live ${live ? "on" : ""}`}>{live == null ? "" : live ? `● ${t("live")}` : `● ${t("reconnecting")}`}</span></div>
      <LangSelect />
    </header>
  );
  return (
    <NavShell header={header} tabs={tabs}
      overlay={popup && <PopUp n={popup} t={t} onOpen={() => open(popup.alert_id)} onLater={() => later(popup)} />}>
      <Suspense fallback={<p className="status-sub" role="status">{t("loading")}</p>}>
        <Routes>
          <Route index element={<NoteList notes={notes} t={t} lang={lang} onOpen={openNote} />} />
          <Route path="alerts/:id" element={detail ? <AlertDetail d={detail} busy={busy} onConfirm={confirm} onClose={() => nav("/caregiver")} />
            : <p className="status-sub" role="status">{t("loading")}</p>} />
          <Route path="patients" element={<PatientsHome patients={patients} invites={invites.length} onInvites={() => nav("/caregiver/invitations")} onChanged={poll} />} />
          <Route path="invitations" element={<Invites invites={invites} onDone={poll} />} />
          <Route path="settings" element={<CaregiverSettings quiet={quiet} onQuiet={setQuiet} />} />
          <Route path="account" element={<><BackLink to="/caregiver/settings" /><Account /></>} />
          <Route path="*" element={<Navigate to="/caregiver" replace />} />
        </Routes>
      </Suspense>
    </NavShell>
  );
}

function BackLink({ to }: { to: string }) {
  const { t, dir } = useI18n();
  return <Link className="btn ghost" to={to} style={{ justifySelf: "start" }}>{dir === "rtl" ? "→" : "←"} {t("back")}</Link>;
}

function CaregiverSettings({ quiet, onQuiet }: { quiet: { start: string | null; end: string | null }; onQuiet: (q: { start: string | null; end: string | null }) => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const { logout } = useSession();
  const [start, setStart] = useState(quiet.start ?? "");
  const [end, setEnd] = useState(quiet.end ?? "");
  useEffect(() => { setStart(quiet.start ?? ""); setEnd(quiet.end ?? ""); }, [quiet.start, quiet.end]);
  const save_ = async () => {
    try {
      const me = await api<{ quiet_start: string | null; quiet_end: string | null }>("/auth/me", { method: "PUT", body: { quiet_start: start, quiet_end: end } });
      onQuiet({ start: me.quiet_start, end: me.quiet_end }); toast(t("saved"), "ok");
    } catch { toast(t("errGeneric"), "error"); }
  };
  return (
    <>
      <h1 className="status-title">{t("settings")}</h1>
      <Link className="btn block" to="/caregiver/account">👤 {t("accountLink")}</Link>
      <section className="card" aria-labelledby="quiet-h">
        <h2 id="quiet-h">{t("quietT")}</h2>
        <p className="hint">{t("quietS")}</p>
        <div className="row">
          <div className="field"><label htmlFor="q-from">{t("quietFrom")}</label><input id="q-from" className="input" type="time" value={start} onChange={(e) => setStart(e.target.value)} /></div>
          <div className="field"><label htmlFor="q-to">{t("quietTo")}</label><input id="q-to" className="input" type="time" value={end} onChange={(e) => setEnd(e.target.value)} /></div>
        </div>
        <button type="button" className="btn primary" onClick={save_}>{t("save")}</button>
      </section>
      <DisplaySettings />
      <TestNotification />
      <p className="notice">{t("prototype")}</p>
      <button type="button" className="btn block" onClick={() => logout()}>{t("signOut")}</button>
    </>
  );
}

/** Patients I follow (switcher when there are several), what each one shares with me, history if shared. */
function PatientsHome({ patients, invites, onInvites, onChanged }: { patients: CaregiverPatient[] | null; invites: number; onInvites: () => void; onChanged: () => void }) {
  const { t } = useI18n();
  const [sel, setSel] = useState<number | null>(() => loadJSON<number | null>("maganty_c_patient", null));
  if (!patients) return <p className="status-sub" role="status">{t("loading")}</p>;
  if (!patients.length) return (
    <>
      <StatusCircle tone="grey" icon="…" label={t("noNotes")} />
      {invites > 0 && <button type="button" className="btn big primary" onClick={onInvites}>{t("invitesT")} ({invites})</button>}
    </>
  );
  const p = patients.find((x) => x.user_id === sel) ?? patients[0];
  const choose = (id: number) => { setSel(id); save("maganty_c_patient", JSON.stringify(id)); };
  const r = p.latest_reading, oddR = r && !p.paused && (r.heart_rate > 120 || r.heart_rate < 40 || r.oxygen < 92);
  return (
    <>
      {patients.length > 4 ? (
        <div className="field">
          <label htmlFor="cg-pick">{t("switchPatient")}</label>
          <select id="cg-pick" className="input" value={p.user_id} onChange={(e) => choose(Number(e.target.value))}>
            {patients.map((x) => <option key={x.user_id} value={x.user_id}>{x.name}</option>)}
          </select>
        </div>
      ) : patients.length > 1 && (
        <div className="switcher" role="tablist" aria-label={t("switchPatient")}>
          {patients.map((x) => (
            <button key={x.user_id} type="button" role="tab" aria-selected={x.user_id === p.user_id}
              className={`btn ${x.user_id === p.user_id ? "primary" : ""}`} onClick={() => choose(x.user_id)}>{x.name}</button>
          ))}
        </div>
      )}
      <div className="status">
        <StatusCircle tone={p.paused ? "grey" : oddR ? "orange" : "green"} icon={p.paused ? "⏸" : oddR ? "!" : "✓"}
          label={p.paused ? t("cPaused", { p: p.name }) : oddR ? t("cOdd", { p: p.name }) : t("cIdle", { p: p.name })}
          sub={p.paused ? t("cPausedS") : oddR ? t("cOddS", { p: p.name }) : r ? t("cIdleS") : t("noReading")} />
        {r && <div className="vitals" dir="ltr"><span><b>{r.heart_rate}</b> bpm</span><span><b>{r.oxygen}</b>% SpO₂</span></div>}
      </div>
      <PatientCard p={p} onChanged={onChanged} />
    </>
  );
}

function PatientCard({ p, onChanged }: { p: CaregiverPatient; onChanged: () => void }) {
  const { t, lang } = useI18n();
  const [hist, setHist] = useState<HistoryItem[] | null>(null);
  const [leave, setLeave] = useState(false);
  useEffect(() => {
    setHist(null); setLeave(false);
    if (p.shares.history) api<HistoryItem[]>(`/caregiver/patients/${p.user_id}/history`).then(setHist).catch(() => setHist([]));
  }, [p.user_id, p.shares.history]);
  const shares = [p.shares.location && t("loc"), p.shares.medical_context && t("med"), p.shares.history && t("historyT")].filter(Boolean);
  const doLeave = async () => { try { await api(`/caregiver/patients/${p.user_id}/leave`, { method: "POST" }); onChanged(); } catch { /* banner */ } };
  return (
    <div className="card">
      <p className="hint">{[relLabel(p.relationship, t), `${t("sharesWithYou")} ${shares.join(", ") || "—"}`].filter(Boolean).join(" · ")}</p>
      {p.shares.history && (
        <section aria-labelledby="h-hist">
          <h2 id="h-hist">{t("historyT")}</h2>
          {hist && !hist.length && <p className="hint">{t("noHistory")}</p>}
          <ul className="list">
            {(hist ?? []).slice(0, 5).map((h) => (
              <li key={h.alert_id} className="item hist">
                <b>{h.outcome ? t(`out_${h.outcome}` as Key) : "—"}</b>
                <span dir="ltr">{h.readings.heart_rate} bpm · {h.readings.oxygen}%</span>
                <small>{timeAgo(h.time, lang)}</small>
              </li>
            ))}
          </ul>
        </section>
      )}
      {!leave ? <button type="button" className="btn ghost" onClick={() => setLeave(true)}>{t("leaveBtn", { p: p.name })}</button> : (
        <>
          <p className="notice red" role="alert">{t("leaveSure", { p: p.name })}</p>
          <button type="button" className="btn danger" onClick={doLeave}>{t("leaveBtn", { p: p.name })}</button>
        </>
      )}
    </div>
  );
}

function Invites({ invites, onDone }: { invites: Invitation[]; onDone: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const answer = async (id: number, yes: boolean) => {
    try { await api(`/caregiver/invitations/${id}/${yes ? "accept" : "decline"}`, { method: "POST" }); onDone(); }
    catch { toast(t("errGeneric"), "error"); }
  };
  return (
    <>
      <h1 className="status-title">{t("invitesT")}</h1>
      {!invites.length && <p className="status-sub">{t("noInvites")}</p>}
      {invites.map((i) => (
        <div key={i.link_id} className="card">
          <p><b>{t("inviteFrom", { p: i.patient.name })}</b></p>
          {i.relationship && <p className="hint">{t("invRel", { r: relLabel(i.relationship, t) })}</p>}
          <p className="hint">{t("invS", { p: i.patient.name })}</p>
          <div className="row">
            <button type="button" className="btn primary" onClick={() => answer(i.link_id, true)}>{t("acceptBtn")}</button>
            <button type="button" className="btn" onClick={() => answer(i.link_id, false)}>{t("declineBtn")}</button>
          </div>
        </div>
      ))}
    </>
  );
}

function NoteList({ notes, t, lang, onOpen }: { notes: Notification[]; t: (k: Key, v?: Record<string, string | number>) => string; lang: string; onOpen: (n: Notification) => void }) {
  return (
    <>
      <h1 className="status-title">{t("alertsT")}</h1>
      {!notes.length && <p className="status-sub">{t("noNotes")}</p>}
      <div className="list">
        {notes.map((n) => {
          const [title, body] = noteText(n, t);
          return (
            <button key={n.notification_id} type="button" className={`item ${n.seen_at ? "" : "unread"} ${n.priority}`} onClick={() => onOpen(n)}>
              <b>{title}</b><span>{body}</span><small>{timeAgo(n.created_at, lang)}</small>
            </button>
          );
        })}
      </div>
    </>
  );
}

function PopUp({ n, t, onOpen, onLater }: { n: Notification; t: (k: Key, v?: Record<string, string | number>) => string; onOpen: () => void; onLater: () => void }) {
  const em = n.priority === "emergency";
  const [title, body] = noteText(n, t);
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => { btn.current?.focus(); }, [n.notification_id]);
  return (
    <div className="overlay" role="alertdialog" aria-modal="true" aria-labelledby={`pop${n.notification_id}`}>
      <div className={`sheet ${em ? "em" : ""}`}>
        <div className="ico" aria-hidden="true">{em ? "🚨" : "🔔"}</div>
        <h2 id={`pop${n.notification_id}`}>{title}</h2>
        <p style={{ fontSize: "var(--fs-body)" }}>{body}</p>
        <button ref={btn} type="button" className={`btn big ${em ? "danger" : "primary"}`} onClick={onOpen}>{t("openAlert")}</button>
        {!em && <button type="button" className="btn ghost" onClick={onLater}>{t("later")}</button>}
      </div>
    </div>
  );
}

function AlertDetail({ d, busy, onConfirm, onClose }: { d: CaregiverAlert; busy: boolean; onConfirm: () => void; onClose: () => void }) {
  const { t } = useI18n();
  const [onWay, setOnWay] = useState(false);
  const goOnWay = async () => {
    setOnWay(true);
    try { await api(`/caregiver/alerts/${d.alert_id}/on-my-way`, { method: "POST" }); } catch { setOnWay(false); }
  };
  const ec = d.emergency_contact && (
    <div className="card"><h2>{t("ecCaregiver")}</h2>
      <p>{d.emergency_contact.name} · <a href={`tel:${d.emergency_contact.phone}`} dir="ltr">{d.emergency_contact.phone}</a></p></div>
  );
  const cd = useCountdown(d.seconds_left, `c${d.alert_id}`);
  const st = d.status, mine = !!st?.acknowledged_by_me, p = d.patient.name;
  const callBtn = <a className="btn block" href={`tel:${d.patient.phone}`}>📞 {t("cCallP", { p })}</a>;
  const why = (
    <div className="card"><h2>{t("wt")}</h2>
      <ul className="kv">{whyBullets(d, t).map((x, i) => <li key={i}>{x}</li>)}</ul>
      {d.medical_context && d.medical_context.length > 0 && <p className="status-sub">{t("med")}: {d.medical_context.map((m) => m.item).join(" · ")}</p>}
    </div>
  );
  const loc = (
    <div className="card"><h2>{t("loc")}</h2>
      {d.location ? <a href={d.location.map_url} target="_blank" rel="noopener noreferrer">{t("openMap")}</a> : <span className="status-sub">{t("noLoc")}</span>}
    </div>
  );
  const guide = (
    <div className="card"><h2>{t("what")}</h2>
      <p>{t(d.category === "Emergency" ? "gEm" : "gAtt", { p })}</p>
      <span className="pending">{t("gLabel")}</span>
    </div>
  );
  if (mine) {
    return (
      <>
        <StatusCircle tone="green" icon="✓" label={t("cCome")} sub={t("cComeS", { p })} />
        {st?.on_my_way_by_me || onWay
          ? <p className="notice info" role="status">🚗 {t("cOnWayDone")}</p>
          : <button type="button" className="btn big primary" onClick={goOnWay}>🚗 {t("cOnWay")}</button>}
        {callBtn}{ec}
        {d.state === "closed" && <button type="button" className="btn block" onClick={onClose}>{t("okb")}</button>}
      </>
    );
  }
  if (d.state !== "closed") {
    return (
      <>
        <h1 className="status-title" style={{ color: "var(--red)" }}>{d.state === "calling" ? t("cCalling", { p }) : t("cAl", { p })}</h1>
        {cd && <div className="timer" role="timer"><span>{t("cd")}</span><span>{cd.left}s</span></div>}
        {st && <button type="button" className={`btn big danger ${busy ? "busy" : ""}`} disabled={busy} onClick={onConfirm}>{t("cGo")}</button>}
        {callBtn}{guide}{why}{loc}{ec}
      </>
    );
  }
  const called = d.call_status === "sent" || d.call_status === "failed";
  const title = called ? t(d.call_status === "failed" ? "nFail" : "cCalled", { p })
    : d.outcome === "false_alarm" ? t("cCancel", { p }) : st?.value === "acknowledged" ? t("cOther") : t("cClosed");
  return (
    <>
      <h1 className="status-title">{title}</h1>
      {d.outcome === "false_alarm" && <p className="status-sub">{t("cCancelS")}</p>}
      {callBtn}{called && guide}{why}{called && loc}
      <button type="button" className="btn block" onClick={onClose}>{t("okb")}</button>
    </>
  );
}
