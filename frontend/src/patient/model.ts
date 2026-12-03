import type { Key, Vars } from "../i18n";
import type { PatientAlert, PatientState } from "../lib/types";

export type View =
  | { kind: "loading" }
  | { kind: "idle" }
  | { kind: "asking"; a: PatientAlert }
  | { kind: "approve"; a: PatientAlert }
  | { kind: "waiting"; a: PatientAlert }
  | { kind: "cancel"; a: PatientAlert }
  | { kind: "calling"; a: PatientAlert }
  | { kind: "result"; a: PatientAlert; r: Result };
export type Result = "onway" | "come" | "called" | "callFail" | "noCall" | "stopped" | "cancelled" | "fine" | "doc" | "declined" | "msg";

/** Which screen the patient sees. The server is the source of truth; this only maps its state to a screen. */
export function patientView(S: PatientState | null, dismissed: Set<string>): View {
  if (!S) return { kind: "loading" };
  const a = S.alert;
  if (!a || (a.state === "closed" && dismissed.has("p" + a.alert_id))) return { kind: "idle" };
  if (a.state === "asking" && a.question) return { kind: "asking", a };
  if (a.state === "asking") return { kind: "loading" };
  if (a.state === "awaiting_approval") return { kind: "approve", a };
  if (a.state === "awaiting_caregiver") return { kind: "waiting", a };
  if (a.state === "cancel_window") return { kind: "cancel", a };
  if (a.state === "calling") return { kind: "calling", a };
  const acts = a.actions || [];
  const call = acts.find((x) => x.tool === "place_call");
  const cg = acts.find((x) => x.tool === "send_caregiver_alert");
  let r: Result = "msg";
  if (a.on_the_way?.length) r = "onway";
  else if (a.acknowledged_by?.length) r = "come";
  else if (a.outcome === "emergency") {
    // no call consent: caregivers were alerted in the app and nobody called 15 - say so plainly
    const alerted = acts.some((x) => x.tool === "send_caregiver_alert" && x.caregivers_notified > 0 && x.status !== "cancelled");
    r = call?.status === "sent" ? "called" : call?.status === "failed" ? "callFail" : !call && alerted && !acts.some((x) => x.status === "cancelled") ? "noCall" : "msg";
  }
  else if (a.outcome === "false_alarm") r = a.stop_reason === "patient_stopped" ? "stopped" : acts.some((x) => x.status === "cancelled") ? "cancelled" : "fine";
  else if (a.outcome === "need_doctor") r = "doc";
  else if (cg?.status === "declined") r = "declined";
  return { kind: "result", a, r };
}

type T = (k: Key, v?: Vars) => string;
export function resultText(v: Extract<View, { kind: "result" }>, t: T, names: (l: string[]) => string): [string, string] {
  const a = v.a;
  switch (v.r) {
    case "onway": return [t(a.on_the_way.length > 1 ? "onWayMany" : "onWay", { c: names(a.on_the_way) }), t("onWayS")];
    case "come": return [t(a.acknowledged_by.length > 1 ? "comeMany" : "come", { c: names(a.acknowledged_by) }), t("comeS")];
    case "called": return [t("called"), t("calledS")];
    case "callFail": return [t("callFail"), t("callFailS")];
    case "noCall": return [t("noCall"), t("noCallS")];
    case "stopped": return [t("stopped"), t("fineS")];
    case "cancelled": return [t("cancelled"), t("cancelledS")];
    case "fine": return [t("fine"), t("fineS")];
    case "doc": return [t("doc"), t("docS")];
    case "declined": return [t("declined"), t("declinedS")];
    default: return [a.message || t("idle"), ""];
  }
}

/** What is read aloud for a screen (one short sentence). */
export function spokenText(v: View, S: PatientState | null, t: T, names: (l: string[]) => string): string {
  if (!S) return "";
  switch (v.kind) {
    case "asking": return v.a.question?.text || "";
    case "approve": return t("ask", { c: names(S.caregivers) });
    case "waiting": return t("wait", { c: names(S.caregivers) });
    case "cancel": return t("emg");
    case "calling": return t("calling");
    case "result": return resultText(v, t, names)[0];
    default: return "";
  }
}
