import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError, onOnlineChange } from "../lib/api";
import { usePoll } from "../lib/hooks";
import { loadJSON, load, save } from "../lib/storage";
import { speech } from "../lib/speech";
import type { PatientState } from "../lib/types";
import { isLang, useI18n } from "../i18n";
import { useToast } from "../components/ui";
import { patientView, spokenText, type View } from "./model";

export type VoicePhase = "idle" | "listening" | "confirm" | "sending";
type Prefs = { sound: boolean; volume: number };

type Ctx = {
  S: PatientState | null;
  view: View;
  busy: boolean;
  prefs: Prefs;
  setPrefs: (p: Partial<Prefs>) => void;
  act: (name: Action, arg?: string, extra?: Record<string, unknown>) => Promise<void>;
  dismiss: () => void;
  refresh: () => Promise<void>;
  voicePhase: VoicePhase;
  setVoicePhase: (p: VoicePhase) => void;
  setLanguage: (l: string) => Promise<void>;
  /** Phase F: emergency button pressed while offline (local simulated call, sent to the server when back online). */
  offlineSos: { phase: "countdown" | "called"; endsAt: number } | null;
  cancelOfflineSos: () => void;
};
export type Action = "answer" | "voiceAnswer" | "stopQ" | "approve" | "cancel" | "sos" | "manual" | "pause" | "speaking";
const PatientCtx = createContext<Ctx | null>(null);
export const usePatient = () => {
  const v = useContext(PatientCtx);
  if (!v) throw new Error("usePatient outside PatientProvider");
  return v;
};

export function PatientProvider({ children }: { children: ReactNode }) {
  const { t, names, lang, setLang } = useI18n();
  const toast = useToast();
  const [S, setS] = useState<PatientState | null>(null);
  const [busy, setBusy] = useState(false);
  const [voicePhase, setVoicePhase] = useState<VoicePhase>("idle");
  const [dismissed, setDismissed] = useState<Set<string>>(() => new Set(loadJSON<string[]>("maganty_dismissed", [])));
  const [prefs, setPrefsState] = useState<Prefs>(() => ({
    sound: load("maganty_sound") !== "off", volume: Math.min(1, Math.max(0, Number(load("maganty_volume") ?? 1))),
  }));
  const busyRef = useRef(false);
  const [offlineSos, setOfflineSos] = useState<Ctx["offlineSos"]>(null);
  const offlineRef = useRef(offlineSos);
  offlineRef.current = offlineSos;
  const langRef = useRef(lang);
  langRef.current = lang;

  const refresh = useCallback(async () => {
    if (busyRef.current) return;
    try {
      const s = await api<PatientState>("/alerts/state");
      setS(s);
      if (isLang(s.language) && s.language !== langRef.current) setLang(s.language);  // the saved language wins
    } catch { /* offline banner / logout handled by the api client */ }
  }, [setLang]);
  usePoll(refresh, 1000);

  const view = patientView(S, dismissed);

  // read each new screen aloud once (never while the microphone is on)
  const spoken = useRef("");
  useEffect(() => {
    const text = spokenText(view, S, t, names);
    const key = lang + "|" + text;
    if (!text) { spoken.current = ""; return; }
    if (key === spoken.current) return;
    spoken.current = key;
    if (prefs.sound && voicePhase === "idle") speech.output.speak(text, lang, prefs.volume);
  });

  const setPrefs = (p: Partial<Prefs>) => setPrefsState((cur) => {
    const next = { ...cur, ...p };
    save("maganty_sound", next.sound ? "on" : "off");
    save("maganty_volume", String(next.volume));
    if (!next.sound) speech.output.cancel();
    return next;
  });

  const dismiss = () => {
    const a = S?.alert;
    if (!a) return;
    const next = new Set(dismissed); next.add("p" + a.alert_id);
    save("maganty_dismissed", JSON.stringify([...next].slice(-50)));
    setDismissed(next);
  };

  const ensureReading = async <T,>(fn: () => Promise<T>): Promise<T> => {
    try { return await fn(); } catch (e) {
      if (!(e instanceof ApiError) || !/No reading/.test(e.message)) throw e;
      await api("/readings", { method: "POST", body: { heart_rate: 72, oxygen: 97 } });  // first use: a baseline reading
      return fn();
    }
  };

  const act = async (name: Action, arg?: string, extra?: Record<string, unknown>) => {
    if (busyRef.current && name !== "speaking") return;
    const a = S?.alert;
    if (name !== "speaking") { busyRef.current = true; setBusy(true); }
    try {
      let r: PatientState | null = null;
      if (name === "answer" && a?.question) r = await api<PatientState>(`/alerts/${a.alert_id}/answer`, { method: "POST", body: { qa_id: a.question.qa_id, answer: arg, source: "tap" } });
      else if (name === "voiceAnswer" && a?.question) r = await api<PatientState>(`/alerts/${a.alert_id}/answer`, { method: "POST", body: { qa_id: a.question.qa_id, answer: arg, source: "voice", ...extra } });
      else if (name === "speaking" && a) r = await api<PatientState>(`/alerts/${a.alert_id}/speaking`, { method: "POST", body: { active: arg === "true" } });
      else if (name === "stopQ" && a) r = await api<PatientState>(`/alerts/${a.alert_id}/stop`, { method: "POST" });
      else if (name === "approve" && a) r = await api<PatientState>(`/alerts/${a.alert_id}/approve`, { method: "POST", body: { approve: arg === "true" } });
      else if (name === "cancel" && a) r = await api<PatientState>(`/alerts/${a.alert_id}/cancel`, { method: "POST" });
      else if (name === "sos") r = await ensureReading(() => api<PatientState>("/alerts/sos", { method: "POST" }));
      else if (name === "manual") await ensureReading(() => api("/alerts/manual", { method: "POST" }));
      else if (name === "pause") await api("/me/monitoring", { method: "PUT", body: { paused: arg === "true" } });
      if (r && "alert" in r) setS(r);
    } catch (e) {
      if (name === "sos" && e instanceof ApiError && e.status === 0) {
        setOfflineSos({ phase: "countdown", endsAt: Date.now() + 10000 });  // no network: the phone takes over
      }
      if (e instanceof ApiError && e.status !== 0 && e.status !== 401 && name !== "speaking") toast(e.status === 409 ? e.message : t("errGeneric"), "error");
    } finally {
      if (name !== "speaking") { busyRef.current = false; setBusy(false); }
    }
    if (name !== "speaking") await refresh();
  };

  // offline emergency: after the 10 s the phone "calls" (simulated); once back online the server is told, so the
  // caregivers are alerted and the normal emergency flow (with its own cancel window) runs
  useEffect(() => {
    if (offlineSos?.phase !== "countdown") return;
    const id = window.setTimeout(() => setOfflineSos((s) => (s ? { ...s, phase: "called" } : s)), Math.max(0, offlineSos.endsAt - Date.now()));
    return () => window.clearTimeout(id);
  }, [offlineSos]);
  useEffect(() => onOnlineChange(async (on) => {
    if (!on || !offlineRef.current) return;
    setOfflineSos(null);
    try { await ensureReading(() => api("/alerts/sos", { method: "POST" })); toast(t("offlineSynced"), "warn"); await refresh(); }
    catch { /* still offline: the banner shows it */ }
  }), []);  // eslint-disable-line react-hooks/exhaustive-deps
  const cancelOfflineSos = () => setOfflineSos(null);

  // reminder times ("08:00") mean 08:00 on THIS phone: tell the server the device's offset (follows DST changes)
  useEffect(() => {
    api("/me/settings", { method: "PUT", body: { utc_offset_minutes: -new Date().getTimezoneOffset() } }).catch(() => {});
  }, []);

  const setLanguage = async (l: string) => {
    try { await api("/me/settings", { method: "PUT", body: { language: l } }); await refresh(); } catch { /* shown by banner */ }
  };

  return (
    <PatientCtx.Provider value={{ S, view, busy, prefs, setPrefs, act, dismiss, refresh, voicePhase, setVoicePhase, setLanguage,
      offlineSos, cancelOfflineSos }}>
      {children}
    </PatientCtx.Provider>
  );
}
