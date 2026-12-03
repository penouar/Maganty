import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useI18n } from "../i18n";
import { api, ApiError } from "../lib/api";
import { useSession } from "../lib/session";
import { AuthShell } from "../components/forms";
import { relLabel } from "../patient/Caregivers";

type Info = { patient_name: string; relationship: string | null; expires_at: string | null };

/** /invite/<code>: who invites you; sign in or create a caregiver account, then accept (or decline). */
export default function Invite() {
  const { t } = useI18n();
  const { code = "" } = useParams();
  const { session, logout } = useSession();
  const nav = useNavigate();
  const [info, setInfo] = useState<Info | null>(null);
  const [bad, setBad] = useState(false);
  const [done, setDone] = useState<"accepted" | "declined" | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Info>(`/invites/${encodeURIComponent(code)}`, { auth: false }).then(setInfo).catch(() => setBad(true));
  }, [code]);

  const answer = async (yes: boolean) => {
    setBusy(true);
    try { await api(`/invites/${encodeURIComponent(code)}/${yes ? "accept" : "decline"}`, { method: "POST" }); setDone(yes ? "accepted" : "declined"); }
    catch (x) { if (x instanceof ApiError && x.status === 404) setBad(true); }
    finally { setBusy(false); }
  };

  const p = info?.patient_name ?? "";
  return (
    <AuthShell>
      <div className="card">
        {bad && !done ? (
          <>
            <p className="notice red" role="alert">{t("invBad")}</p>
            <Link className="btn block" to="/">{t("home")}</Link>
          </>
        ) : !info ? <p className="status-sub" role="status">{t("loading")}</p> : done ? (
          <>
            <p className="notice info" role="status">{done === "accepted" ? t("invAccepted", { p }) : t("invDeclined")}</p>
            <button type="button" className="btn big primary" onClick={() => nav("/caregiver", { replace: true })}>{t("okb")}</button>
          </>
        ) : (
          <>
            <h1 className="status-title">{t("invTitle", { p })}</h1>
            {info.relationship && <p className="lead">{t("invRel", { r: relLabel(info.relationship, t) })}</p>}
            <p>{t("invS", { p })}</p>
            {!session ? (
              <>
                <Link className="btn big primary" to={`/register?invite=${encodeURIComponent(code)}`}>{t("invCreate")}</Link>
                <Link className="btn block" to={`/login?next=${encodeURIComponent("/invite/" + code)}`}>{t("invSignIn")}</Link>
              </>
            ) : session.role === "caregiver" ? (
              <div className="row">
                <button type="button" className={`btn big primary ${busy ? "busy" : ""}`} disabled={busy} onClick={() => answer(true)}>{t("acceptBtn")}</button>
                <button type="button" className="btn" disabled={busy} onClick={() => answer(false)}>{t("declineBtn")}</button>
              </div>
            ) : (
              <>
                <p className="notice" role="note">{t("invWrongRole")}</p>
                <button type="button" className="btn block" onClick={() => logout()}>{t("signOut")}</button>
              </>
            )}
          </>
        )}
      </div>
      <p className="notice">{t("prototype")}</p>
    </AuthShell>
  );
}
