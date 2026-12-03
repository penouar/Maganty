import { useEffect, useRef, useState } from "react";
import { useI18n, type Key } from "../i18n";
import { save } from "../lib/storage";

const STEPS: [string, Key, Key][] = [
  ["🟢 🟠 🔴", "tut1", "tut1s"], ["✋", "tut2", "tut2s"], ["👍 👎", "tut3", "tut3s"], ["⏱️", "tut4", "tut4s"], ["🎤", "tut5", "tut5s"],
];

/** First-use tour (NFR4: under 2 minutes - five short screens). `required`: part of onboarding, no Skip. */
export function Tutorial({ onClose, required = false }: { onClose: () => void; required?: boolean }) {
  const { t } = useI18n();
  const [i, setI] = useState(0);
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => { btn.current?.focus(); }, [i]);
  const done = () => { save("maganty_tutorial_done", "1"); onClose(); };
  const [ico, title, body] = STEPS[i];
  const last = i === STEPS.length - 1;
  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-labelledby="tut-title">
      <div className="sheet">
        <p className="status-sub" style={{ margin: "0 auto" }}>{t("tutTitle")}</p>
        <div className="ico" aria-hidden="true">{ico}</div>
        <h2 id="tut-title">{t(title)}</h2>
        <p style={{ fontSize: "var(--fs-body)" }}>{t(body)}</p>
        <div className="dots" aria-hidden="true">{STEPS.map((_, k) => <i key={k} className={k === i ? "on" : ""} />)}</div>
        <button ref={btn} type="button" className="btn big primary" onClick={() => (last ? done() : setI(i + 1))}>
          {last ? t("startUsing") : t("next")}
        </button>
        {!last && !required && <button type="button" className="btn ghost" onClick={done}>{t("skip")}</button>}
      </div>
    </div>
  );
}
