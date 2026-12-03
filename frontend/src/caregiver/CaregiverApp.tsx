import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useI18n, type Key } from "../i18n";
import { api } from "../lib/api";
import { useCountdown, usePoll } from "../lib/hooks";
import { loadJSON, save } from "../lib/storage";
import { useSession } from "../lib/session";
import { LangSelect, StatusCircle, timeAgo, useToast } from "../components/ui";
import type { CaregiverAlert, CaregiverPatient, HistoryItem, Invitation, Notification } from "../lib/types";
import { relLabel } from "../patient/Caregivers";

const Account = lazy(() => import("../pages/Account"));

// ------------------------------------------------------------------ text helpers
function noteText(n: Notification, t: (k: Key, v?: Record<string, string | number>) => string): [string, string] {
  const d = n.data || {}, p = d.patient || "";
  if (n.kind === "invitation") return [t("nInvite", { p }), t("nInviteB")];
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
    out.push(known ? t(k as Key) : `“${s.transcript || s.answer}”`);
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
  const { session, logout } = useSession();
  const [notes, setNotes] = useState<Notification[]>([]);
  const [unread, setUnread] = useState(0);
  const [patients, setPatients] = useState<CaregiverPatient[] | null>(null);
  const [openId, setOpenIdState] = useState<number | null>(() => loadJSON<number | null>("maganty_c_open", null));
  const [detail, setDetail] = useState<CaregiverAlert | null>(null);
  const [view, setView] = useState<"home" | "list" | "account" | "invites">("home");
  const [invites, setInvites] = useState<Invitation[]>([]);
  const [live, setLive] = useState<boolean | null>(null);
  const [laterIds, setLaterIds] = useState<Set<number>>(() => new Set(loadJSON<number[]>("maganty_later", [])));
  const [busy, setBusy] = useState(false);
  const acked = useRef(new Set<number>());

  const setOpenId = (id: number | null) => { setOpenIdState(id); save("maganty_c_open", id == null ? null : JSON.stringify(id)); };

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
      try { setDetail(await api<CaregiverAlert>(`/caregiver/alerts/${openId}`)); } catch { setOpenId(null); setDetail(null); }
    } else setDetail(null);
  }, [ack, openId]);
  usePoll(poll, 1500, [openId]);

  // tell the server whether this browser allows notifications (the patient sees "notifications are off")
  useEffect(() => {
    const perm = "Notification" in window ? Notification.permission : "unsupported";
    api("/notifications/presence", { method: "POST", body: { notifications: perm } }).catch(() => {});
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

  // pop-up: the newest unseen alert notification; emergencies cannot be put off ("Later" only for normal ones)
  const popup = notes.find((n) => !n.seen_at && n.alert_id && n.alert_id !== openId && (n.priority === "emergency" || !laterIds.has(n.notification_id))) || null;
  const ringing = useRef<number | null>(null);
  useEffect(() => {
    window.clearInterval(ringing.current ?? undefined);
    if (!popup) return;
    const ring = () => { beep(); try { navigator.vibrate?.(popup.priority === "emergency" ? [400, 150, 400, 150, 400] : 200); } catch { /* not allowed */ } };
    ring();
    if (popup.priority === "emergency") ringing.current = window.setInterval(ring, 2500);
    return () => window.clearInterval(ringing.current ?? undefined);
  }, [popup?.notification_id]);  // eslint-disable-line react-hooks/exhaustive-deps

  const open = (alertId: number | null) => { if (!alertId) return; setOpenId(alertId); setView("home"); };
  const openNote = (n: Notification) => {
    if (n.alert_id) return open(n.alert_id);
    api(`/notifications/${n.notification_id}/seen`, { method: "POST" }).catch(() => {});
    if (n.kind === "invitation") setView("invites");
  };
  const later = (n: Notification) => { const s = new Set(laterIds); s.add(n.notification_id); setLaterIds(s); save("maganty_later", JSON.stringify([...s].slice(-100))); };
  const confirm = async () => {
    if (!detail) return;
    setBusy(true);
    try { setDetail(await api<CaregiverAlert>(`/caregiver/alerts/${detail.alert_id}/confirm`, { method: "POST" })); } finally { setBusy(false); }
  };

  return (
    <div className="app">
      <header className="top">
        <div className="who"><b>{session?.name}</b>
          <span className={`live ${live ? "on" : ""}`}>{live == null ? "" : live ? `● ${t("live")}` : `● ${t("reconnecting")}`}</span></div>
        <div className="actions">
          <button type="button" className="btn icon bell" aria-label={`${t("notesT")}${unread ? ` (${unread})` : ""}`} aria-expanded={view === "list"}
            onClick={() => setView(view === "list" ? "home" : "list")}>🔔{unread ? <span className="n">{unread}</span> : null}</button>
          <button type="button" className="btn icon bell" aria-label={`${t("invitesT")}${invites.length ? ` (${invites.length})` : ""}`} aria-expanded={view === "invites"}
            onClick={() => setView(view === "invites" ? "home" : "invites")}>📨{invites.length ? <span className="n">{invites.length}</span> : null}</button>
          <button type="button" className="btn icon" aria-label={t("account")} title={t("account")} aria-expanded={view === "account"}
            onClick={() => setView(view === "account" ? "home" : "account")}>⚙</button>
          <LangSelect />
        </div>
      </header>
      <main className="main">
        {view === "account" ? (
          <>
            <button type="button" className="btn ghost" style={{ justifySelf: "start" }} onClick={() => setView("home")}>{t("back")}</button>
            <Suspense fallback={<p className="status-sub" role="status">{t("loading")}</p>}><Account /></Suspense>
          </>
        ) : view === "invites" ? (
          <Invites invites={invites} onBack={() => setView("home")} onDone={poll} />
        ) : view === "list" ? (
          <NoteList notes={notes} t={t} lang={lang} onOpen={openNote} onBack={() => setView("home")} />
        ) : detail ? (
          <AlertDetail d={detail} busy={busy} onConfirm={confirm} onClose={() => setOpenId(null)} />
        ) : (
          <PatientsHome patients={patients} invites={invites.length} onInvites={() => setView("invites")} onChanged={poll} />
        )}
        {view !== "account" && <button type="button" className="btn ghost" onClick={() => logout()}>{t("signOut")}</button>}
      </main>
      {popup && <PopUp n={popup} t={t} onOpen={() => open(popup.alert_id)} onLater={() => later(popup)} />}
    </div>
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
      {patients.length > 1 && (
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

function Invites({ invites, onBack, onDone }: { invites: Invitation[]; onBack: () => void; onDone: () => void }) {
  const { t, dir } = useI18n();
  const toast = useToast();
  const answer = async (id: number, yes: boolean) => {
    try { await api(`/caregiver/invitations/${id}/${yes ? "accept" : "decline"}`, { method: "POST" }); onDone(); }
    catch { toast(t("errGeneric"), "error"); }
  };
  return (
    <>
      <button type="button" className="btn ghost" style={{ justifySelf: "start" }} onClick={onBack}>{dir === "rtl" ? "→" : "←"} {t("back")}</button>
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

function NoteList({ notes, t, lang, onOpen, onBack }: { notes: Notification[]; t: (k: Key, v?: Record<string, string | number>) => string; lang: string; onOpen: (n: Notification) => void; onBack: () => void }) {
  const rtl = lang === "darija" || lang === "ar";
  return (
    <>
      <button type="button" className="btn ghost" style={{ justifySelf: "start" }} onClick={onBack}>{rtl ? "→" : "←"} {t("back")}</button>
      <h1 className="status-title">{t("notesT")}</h1>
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
        {callBtn}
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
        {callBtn}{guide}{why}{loc}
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
