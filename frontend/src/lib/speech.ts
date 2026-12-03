/** Speech in / out behind two small interfaces (swap the Web Speech API for another provider later).
 * Audio is never stored or sent to Maganty. Note: Chrome's Web Speech API sends audio to Google to transcribe it. */
import { LOCALES, type Lang } from "../i18n";

export interface SpeechOutput {
  readonly supported: boolean;
  speak(text: string, lang: Lang, volume: number): boolean;
  cancel(): void;
}

export type RecognizerEvents = {
  lang: Lang;
  onPartial?: (text: string) => void;
  onFinal: (text: string, confidence: number | null) => void;
  onError?: (code: "denied" | "unsupported" | "start" | string) => void;
  onEnd?: () => void;
};

export interface SpeechInput {
  readonly supported: boolean;
  start(e: RecognizerEvents): void;
  stop(): void;
}

type Rec = {
  lang: string; interimResults: boolean; maxAlternatives: number; continuous: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string; confidence: number }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void; stop(): void;
};
type RecCtor = new () => Rec;
const recCtor = (): RecCtor | undefined =>
  (window as unknown as { SpeechRecognition?: RecCtor; webkitSpeechRecognition?: RecCtor }).SpeechRecognition ??
  (window as unknown as { webkitSpeechRecognition?: RecCtor }).webkitSpeechRecognition;

export const webSpeechOut: SpeechOutput = {
  get supported() { return typeof window !== "undefined" && "speechSynthesis" in window; },
  speak(text, lang, volume) {
    if (!this.supported || !text) return false;
    const voices = speechSynthesis.getVoices();
    let voice: SpeechSynthesisVoice | undefined;
    for (const want of LOCALES[lang]) {
      voice = voices.find((v) => (v.lang || "").toLowerCase().startsWith(want.toLowerCase()));
      if (voice) break;
    }
    const u = new SpeechSynthesisUtterance(text);
    u.lang = voice ? voice.lang : LOCALES[lang][0];
    if (voice) u.voice = voice;
    u.volume = volume;
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
    return true;
  },
  cancel() { if (this.supported) speechSynthesis.cancel(); },
};

let current: Rec | null = null;
export const webSpeechIn: SpeechInput = {
  get supported() { return typeof window !== "undefined" && !!recCtor(); },
  start(e) {
    const R = recCtor();
    if (!R) { e.onError?.("unsupported"); return; }
    const langs = LOCALES[e.lang];
    const run = (i: number) => {
      const r = new R();
      let done = false;
      current = r;
      r.lang = langs[i]; r.interimResults = true; r.maxAlternatives = 1; r.continuous = false;
      r.onresult = (ev) => {
        let text = "", conf: number | null = null, fin = false;
        for (const res of Array.from(ev.results)) {
          text += res[0].transcript;
          if (res.isFinal) { fin = true; conf = res[0].confidence; }
        }
        if (fin) { done = true; e.onFinal(text.trim(), conf ? conf : null); } else e.onPartial?.(text);
      };
      r.onerror = (ev) => {
        if (ev.error === "language-not-supported" && i + 1 < langs.length) { done = true; run(i + 1); return; }
        if (ev.error === "no-speech" || ev.error === "aborted") return;
        done = true;
        e.onError?.(ev.error === "not-allowed" || ev.error === "service-not-allowed" ? "denied" : ev.error);
      };
      r.onend = () => { if (current === r) current = null; if (!done) e.onEnd?.(); };
      try { r.start(); } catch { e.onError?.("start"); }
    };
    run(0);
  },
  stop() { try { current?.stop(); } catch { /* already stopped */ } },
};

/** Swap point: assign another implementation here (or from window.MAGANTY_SPEECH in tests). */
export const speech: { input: SpeechInput; output: SpeechOutput } = { input: webSpeechIn, output: webSpeechOut };
