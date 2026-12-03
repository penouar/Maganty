import { useCallback, useEffect, useState, type FormEvent } from "react";
import QRCode from "qrcode";
import { useI18n, type Key } from "../i18n";
import { api, ApiError } from "../lib/api";
import type { CaregiverLinkView, DoctorLinkView, Reachability } from "../lib/types";
import { timeAgo, useToast } from "../components/ui";
import { Field } from "../components/forms";

export const RELATIONSHIPS = ["child", "spouse", "parent", "sibling", "grandchild", "friend", "neighbour", "other"] as const;

export function relLabel(r: string | null, t: (k: Key) => string): string {
  return r ? t(`rel_${r}` as Key) : "";
}

/** One line about whether a caregiver can be reached - only what was observed, never assumed. */
export function ReachLine({ r }: { r: Reachability }) {
  const { t, lang } = useI18n();
  const txt = r.live ? t("reach_live") : r.last_seen && r.reachable ? t("reach_recent", { t: timeAgo(r.last_seen, lang) })
    : r.last_seen ? t("reach_recent", { t: timeAgo(r.last_seen, lang) }) : t("reach_unknown");
  return (
    <span className={`reach ${r.reachable ? "ok" : "warn"}`}>
      <span aria-hidden="true">{r.live ? "●" : r.reachable ? "○" : "⚠"}</span> {txt}
      {r.notifications === "denied" && <> · {t("notifOff")}</>}
    </span>
  );
}

function RelSelect({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  const { t } = useI18n();
  return (
    <div className="field">
      <label htmlFor={id}>{t("relationship")}</label>
      <select id={id} className="input" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{t("rel_none")}</option>
        {RELATIONSHIPS.map((r) => <option key={r} value={r}>{t(`rel_${r}` as Key)}</option>)}
      </select>
    </div>
  );
}

/** Patient: caregivers (invite by search or code/link/QR, order, sharing, remove) and, on the full page, doctors. */
export function CaregiversManager({ embedded = false, onChange }: { embedded?: boolean; onChange?: (list: CaregiverLinkView[]) => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [list, setList] = useState<CaregiverLinkView[] | null>(null);
  const reload = useCallback(async () => {
    try { const l = await api<CaregiverLinkView[]>("/me/caregivers"); setList(l); onChange?.(l); } catch { /* banner */ }
  }, [onChange]);
  useEffect(() => { reload(); }, [reload]);

  const accepted = list?.filter((x) => x.status === "accepted") ?? [];
  const move = async (i: number, dir: -1 | 1) => {
    if (!list) return;
    const ids = list.map((x) => x.link_id);
    [ids[i], ids[i + dir]] = [ids[i + dir], ids[i]];
    try { const l = await api<CaregiverLinkView[]>("/me/caregivers/order", { method: "PUT", body: { link_ids: ids } }); setList(l); onChange?.(l); }
    catch { toast(t("errGeneric"), "error"); }
  };

  return (
    <div className="stack">
      {!embedded && <p className="lead">{t("cgIntro")}</p>}
      {list && accepted.length === 0 && <p className="notice" role="note">⚠ {t("noAccepted")}</p>}
      {list && list.length > 0 && (
        <ul className="list" aria-label={t("cgTitle")}>
          {list.map((x, i) => <LinkCard key={x.link_id} x={x} first={i === 0} last={i === list.length - 1}
            onMove={(d) => move(i, d)} onChanged={reload} />)}
        </ul>
      )}
      <InviteBySearch onDone={reload} />
      <InviteByCode onDone={reload} />
      {!embedded && <Doctors />}
    </div>
  );
}

function LinkCard({ x, first, last, onMove, onChanged }: { x: CaregiverLinkView; first: boolean; last: boolean; onMove: (d: -1 | 1) => void; onChanged: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [confirm, setConfirm] = useState(false);
  const name = x.caregiver?.name ?? t("codeLabel") + " " + (x.invite?.code ?? "");
  const update = async (body: Record<string, unknown>) => {
    try { await api(`/me/caregivers/${x.link_id}`, { method: "PUT", body }); onChanged(); } catch { toast(t("errGeneric"), "error"); }
  };
  const remove = async () => {
    try { await api(`/me/caregivers/${x.link_id}`, { method: "DELETE" }); onChanged(); } catch { toast(t("errGeneric"), "error"); }
  };
  return (
    <li className="card cg">
      <div className="row-between">
        <div className="cg-who">
          <b>{name}</b>
          <span className="hint">{[relLabel(x.relationship, t), x.caregiver?.phone].filter(Boolean).join(" · ")}</span>
        </div>
        <span className={`chip st-${x.status}`}>{t(`st_${x.status}` as Key)}</span>
      </div>
      {x.reachability && <ReachLine r={x.reachability} />}
      {x.invite && <InviteShare invite={x.invite} />}
      {x.status === "accepted" && (
        <details>
          <summary>{t("settings")}</summary>
          <RelSelect id={`rel-${x.link_id}`} value={x.relationship ?? ""} onChange={(v) => update({ relationship: v || null })} />
          <label className="switch">{t("shareLoc")}<input type="checkbox" checked={x.share_location} onChange={(e) => update({ share_location: e.target.checked })} /></label>
          <label className="switch">{t("shareMed")}<input type="checkbox" checked={x.share_medical_context} onChange={(e) => update({ share_medical_context: e.target.checked })} /></label>
          <label className="switch">{t("shareHist")}<input type="checkbox" checked={x.share_history} onChange={(e) => update({ share_history: e.target.checked })} /></label>
        </details>
      )}
      <div className="row">
        <button type="button" className="btn" disabled={first} onClick={() => onMove(-1)} aria-label={`${t("moveUp")} ${name}`}>↑</button>
        <button type="button" className="btn" disabled={last} onClick={() => onMove(1)} aria-label={`${t("moveDown")} ${name}`}>↓</button>
        {!confirm
          ? <button type="button" className="btn" onClick={() => setConfirm(true)}>{x.status === "pending" ? t("cancelInvite") : t("remove")}</button>
          : <button type="button" className="btn danger" onClick={remove}>{t("confirmRemove")}</button>}
      </div>
      {confirm && <p className="notice red" role="alert">{t("removeSure", { n: name })}</p>}
    </li>
  );
}

function InviteBySearch({ onDone }: { onDone: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [contact, setContact] = useState("");
  const [rel, setRel] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (contact.trim().length < 3) { setErr(t("errRequired")); return; }
    setBusy(true); setErr(null);
    try {
      await api("/me/caregivers/invite", { method: "POST", body: { contact: contact.trim(), relationship: rel || null } });
      setContact(""); toast(t("inviteSent"), "ok"); onDone();
    } catch (x) {
      setErr(x instanceof ApiError && x.status === 404 ? t("errNoCgAccount") : x instanceof ApiError && x.status === 409
        ? (/at most/.test(x.message) ? t("errMaxCg") : t("errAlreadyCg")) : x instanceof ApiError && x.status === 429 ? t("errTooMany") : t("errGeneric"));
    } finally { setBusy(false); }
  };
  return (
    <form className="card" onSubmit={submit} noValidate aria-labelledby="inv-h">
      <h2 id="inv-h">{t("inviteTitle")}</h2>
      <Field id="inv-contact" label={t("inviteContact")} hint={t("inviteContactHint")} dir="ltr" value={contact} onChange={setContact} error={err} />
      <RelSelect id="inv-rel" value={rel} onChange={setRel} />
      <button type="submit" className={`btn primary ${busy ? "busy" : ""}`} disabled={busy}>{t("sendInvite")}</button>
    </form>
  );
}

function InviteByCode({ onDone }: { onDone: () => void }) {
  const { t } = useI18n();
  const [rel, setRel] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const create = async () => {
    setErr(null);
    try { await api("/me/caregivers/code", { method: "POST", body: { relationship: rel || null } }); onDone(); }
    catch (x) { setErr(x instanceof ApiError && x.status === 409 ? t("errMaxCg") : t("errGeneric")); }
  };
  return (
    <div className="card" aria-labelledby="code-h">
      <h2 id="code-h">{t("codeTitle")}</h2>
      <RelSelect id="code-rel" value={rel} onChange={setRel} />
      {err && <p className="notice red" role="alert">{err}</p>}
      <button type="button" className="btn" onClick={create}>{t("codeBtn")}</button>
    </div>
  );
}

function InviteShare({ invite }: { invite: NonNullable<CaregiverLinkView["invite"]> }) {
  const { t, lang } = useI18n();
  const toast = useToast();
  const [qr, setQr] = useState<string | null>(null);
  // the link always points at THIS site (works on any host / port)
  const url = `${window.location.origin}/invite/${invite.code.replace("-", "")}`;
  useEffect(() => { QRCode.toDataURL(url, { margin: 1, width: 220 }).then(setQr).catch(() => setQr(null)); }, [url]);
  const exp = invite.expires_at ? new Date(invite.expires_at).toLocaleDateString(lang === "darija" ? "ar-MA" : lang) : "";
  const copy = async () => { try { await navigator.clipboard.writeText(url); toast(t("copied"), "ok"); } catch { /* not allowed */ } };
  const share = async () => { try { await navigator.share({ title: "Maganty", text: t("codeLabel") + " " + invite.code, url }); } catch { /* cancelled */ } };
  return (
    <div className="invite-share">
      <p className="hint">{t("codeS", { d: exp })}</p>
      <p className="code" dir="ltr" aria-label={`${t("codeLabel")} ${invite.code.split("").join(" ")}`}>{invite.code}</p>
      {qr && <img className="qr" src={qr} alt={t("codeLabel")} width={180} height={180} />}
      <p className="hint url" dir="ltr">{url}</p>
      <div className="row">
        <button type="button" className="btn" onClick={copy}>{t("copy")}</button>
        {"share" in navigator && <button type="button" className="btn" onClick={share}>{t("share")}</button>}
      </div>
    </div>
  );
}

function Doctors() {
  const { t } = useI18n();
  const toast = useToast();
  const [list, setList] = useState<DoctorLinkView[]>([]);
  const reload = useCallback(async () => { try { setList(await api<DoctorLinkView[]>("/me/doctors")); } catch { /* banner */ } }, []);
  useEffect(() => { reload(); }, [reload]);
  const act = async (path: string, method = "POST") => { try { await api(path, { method }); reload(); } catch { toast(t("errGeneric"), "error"); } };
  if (!list.length) return null;
  return (
    <section className="card" aria-labelledby="doc-h" id="doctors">
      <h2 id="doc-h">{t("docTitle")}</h2>
      {list.map((d) => (
        <div key={d.link_id} className="stack">
          <p><b>{d.doctor.name}</b> <span className="hint" dir="ltr">{d.doctor.email}</span></p>
          {d.status === "pending" ? (
            <>
              <p>{t("docRequest", { n: d.doctor.name })}</p>
              <div className="row">
                <button type="button" className="btn primary" onClick={() => act(`/me/doctors/${d.link_id}/approve`)}>{t("approve")}</button>
                <button type="button" className="btn" onClick={() => act(`/me/doctors/${d.link_id}/decline`)}>{t("declineBtn")}</button>
              </div>
            </>
          ) : (
            <div className="row-between">
              <span className="hint">{t("docAccepted")}</span>
              <button type="button" className="btn" onClick={() => act(`/me/doctors/${d.link_id}`, "DELETE")}>{t("remove")}</button>
            </div>
          )}
        </div>
      ))}
    </section>
  );
}
