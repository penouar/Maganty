import { useCallback, useEffect, useState } from "react";
import { useI18n, type Key } from "../i18n";
import { api } from "../lib/api";
import type { ActionView } from "../lib/types";
import { timeAgo, useToast } from "../components/ui";
import { TrendChart, type TrendDay } from "../components/TrendChart";

type Item = {
  alert_id: number; time: string; closed_at: string | null; outcome: string | null; trigger_source: string; state: string;
  uncertain: boolean; escalated: boolean; readings: { heart_rate: number; oxygen: number }; reasons: string[]; message: string | null;
  questions: { key: string; question: string; answer: string | null }[]; actions: ActionView[];
  feedback: { verdict: "right" | "wrong"; comment: string | null } | null;
};

/** History tab: heart-rate trend, then every alert with "why did the app decide this?" and "this was wrong". */
export default function History() {
  const { t } = useI18n();
  const [trend, setTrend] = useState<{ days: TrendDay[]; baseline: { heart_rate: number } | null } | null>(null);
  const [items, setItems] = useState<Item[] | null>(null);
  const reload = useCallback(async () => {
    try {
      const [tr, h] = await Promise.all([api<typeof trend>("/readings/trend?days=7"), api<Item[]>("/alerts/history")]);
      setTrend(tr); setItems(h);
    } catch { /* banner */ }
  }, []);
  useEffect(() => { reload(); }, [reload]);
  return (
    <>
      <h1 className="status-title">{t("historyT")}</h1>
      <section className="card" aria-labelledby="trend-h">
        <h2 id="trend-h">{t("trendT")}</h2>
        <p className="hint">{t("trendS")}</p>
        {trend ? <TrendChart days={trend.days} baseline={trend.baseline?.heart_rate ?? null} /> : <p className="hint">{t("loading")}</p>}
      </section>
      {items && !items.length && <p className="hint">{t("noAlertsYet")}</p>}
      <ul className="list">{(items ?? []).map((a) => <AlertItem key={a.alert_id} a={a} onChanged={reload} />)}</ul>
    </>
  );
}

function AlertItem({ a, onChanged }: { a: Item; onChanged: () => void }) {
  const { t, lang } = useI18n();
  const toast = useToast();
  const [wrong, setWrong] = useState(false);
  const [comment, setComment] = useState("");
  const send = async (verdict: "right" | "wrong", c?: string) => {
    try {
      await api(`/alerts/${a.alert_id}/feedback`, { method: "POST", body: { verdict, comment: c || null } });
      toast(t("fbThanks"), "ok"); setWrong(false); onChanged();
    } catch { toast(t("errGeneric"), "error"); }
  };
  const tone = a.outcome === "emergency" ? "red" : a.outcome === "false_alarm" ? "green" : "orange";
  const sent = a.actions.flatMap((x) => x.recipients.map((r) => `${r.name} (${t(`rs_${r.status}` as Key)})`));
  return (
    <li className={`card hist-item ${tone}`}>
      <div className="row-between">
        <b>{a.outcome ? t(`out_${a.outcome}` as Key) : a.message}</b>
        <small className="hint">{timeAgo(a.time, lang)}</small>
      </div>
      <span className="hint">{t(`src_${a.trigger_source}` as Key)} · <span dir="ltr">{a.readings.heart_rate} bpm · {a.readings.oxygen}%</span></span>
      <details>
        <summary>{t("whyT")}</summary>
        <ul className="why">{a.reasons.map((r) => <li key={r}>{t(`r_${r}` as Key)}</li>)}</ul>
        {a.questions.some((q) => q.answer) && (
          <>
            <p className="lbl">{t("yourAnswers")}</p>
            <ul className="why">{a.questions.filter((q) => q.answer).map((q, i) => <li key={i}>{q.question} — <b>{q.answer}</b></li>)}</ul>
          </>
        )}
        {a.message && <p>{a.message}</p>}
        {sent.length > 0 && <p className="hint">{t("sentTo")}: {sent.join(", ")}</p>}
      </details>
      {a.state === "closed" && (a.feedback ? (
        <p className="hint">✓ {a.feedback.verdict === "wrong" ? t("wasWrong") : t("wasRight")}</p>
      ) : wrong ? (
        <div className="stack">
          <label className="lbl" htmlFor={`fb-${a.alert_id}`}>{t("fbComment")}</label>
          <textarea id={`fb-${a.alert_id}`} className="input" rows={2} maxLength={500} value={comment} onChange={(e) => setComment(e.target.value)} />
          <button type="button" className="btn primary" onClick={() => send("wrong", comment)}>{t("fbSend")}</button>
        </div>
      ) : (
        <div className="row">
          <button type="button" className="btn" onClick={() => send("right")}>👍 {t("wasRight")}</button>
          <button type="button" className="btn" onClick={() => setWrong(true)}>👎 {t("wasWrong")}</button>
        </div>
      ))}
    </li>
  );
}
