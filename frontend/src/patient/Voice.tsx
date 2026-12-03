import { useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n";
import { speech } from "../lib/speech";
import { useToast } from "../components/ui";
import { usePatient } from "./PatientContext";

const CONFIRM_SECONDS = 4;  // tap-to-correct window; the server keeps the 15 s countdown paused (max 30 s per check-in)

/** Speak an answer: listening -> "I heard: ..." with Send / Try again -> auto-send after 4 s. Tapping always works. */
export function VoiceBlock() {
  const { S, act, voicePhase, setVoicePhase, prefs } = usePatient();
  const { t, lang } = useI18n();
  const toast = useToast();
  const [text, setText] = useState("");
  const [left, setLeft] = useState(CONFIRM_SECONDS);
  const textRef = useRef(""), confRef = useRef<number | null>(null), timer = useRef<number | undefined>(undefined);
  const phaseRef = useRef(voicePhase);
  phaseRef.current = voicePhase;
  const qa = S?.alert?.question?.qa_id;
  const qaRef = useRef(qa);

  const clear = () => { window.clearInterval(timer.current); timer.current = undefined; };
  const stopAll = (tellServer: boolean) => {
    clear(); speech.input.stop();
    if (tellServer && phaseRef.current !== "idle") act("speaking", "false");
    setVoicePhase("idle");
  };

  // a new question (or the check-in ended): drop the voice flow
  useEffect(() => {
    if (qa !== qaRef.current) { qaRef.current = qa; if (phaseRef.current !== "idle") stopAll(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qa]);
  useEffect(() => { if (voicePhase === "idle") clear(); }, [voicePhase]);
  useEffect(() => () => { clear(); speech.input.stop(); }, []);

  const send = async () => {
    if (phaseRef.current !== "confirm") return;
    clear();
    setVoicePhase("sending");
    await act("voiceAnswer", textRef.current, { confidence: confRef.current });
    setVoicePhase("idle");
  };

  const notCaught = (key: "notCaught" | "voiceDenied") => { stopAll(true); toast(t(key), "warn"); };

  const listen = () => {
    clear(); speech.output.cancel();
    setText(""); textRef.current = "";
    setVoicePhase("listening");
    act("speaking", "true");
    speech.input.start({
      lang,
      onPartial: (p) => { if (phaseRef.current === "listening") setText(p); },
      onFinal: (final, conf) => {
        if (phaseRef.current !== "listening") return;
        if (!final) return notCaught("notCaught");
        textRef.current = final; confRef.current = conf; setText(final);
        setVoicePhase("confirm");
        setLeft(CONFIRM_SECONDS);
        const until = Date.now() + CONFIRM_SECONDS * 1000;
        timer.current = window.setInterval(() => {
          const l = Math.max(0, Math.ceil((until - Date.now()) / 1000));
          setLeft(l);
          if (l === 0) send();
        }, 250);
      },
      onError: (code) => { if (phaseRef.current === "listening") notCaught(code === "denied" ? "voiceDenied" : "notCaught"); },
      onEnd: () => { if (phaseRef.current === "listening") notCaught("notCaught"); },
    });
  };

  const warnTts = prefs.sound && !speech.output.supported ? <p className="notice" role="note">🔇 {t("noTts")}</p> : null;
  if (!speech.input.supported) return <>{warnTts}<p className="notice" role="note">🎤✕ {t("noVoice")}</p></>;
  if (voicePhase === "listening") {
    return (
      <div className="voice" aria-live="polite">
        <div className="lbl"><span className="rec-dot" aria-hidden="true" />{t("listening")}</div>
        <div className="heard" dir="auto">{text || "…"}</div>
        <button type="button" className="btn" onClick={() => speech.input.stop()}>{t("stopListening")}</button>
      </div>
    );
  }
  if (voicePhase === "confirm" || voicePhase === "sending") {
    return (
      <div className="voice" aria-live="assertive">
        <div className="lbl">{t("heard")}</div>
        <div className="heard" dir="auto">“{text}”</div>
        <div className="choices two">
          <button type="button" className={`btn primary ${voicePhase === "sending" ? "busy" : ""}`} disabled={voicePhase === "sending"} onClick={send}>✓ {t("sendV")}</button>
          <button type="button" className="btn" disabled={voicePhase === "sending"} onClick={listen}>↺ {t("retry")}</button>
        </div>
        <div className="timer"><span>{t("autoSend")}</span><span>{left}s</span></div>
      </div>
    );
  }
  return <>{warnTts}<button type="button" className="btn block accent" onClick={listen}>🎤 {t("speak")}</button></>;
}
