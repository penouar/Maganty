import { useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n";

export type TrendDay = { day: string; hr_min: number; hr_avg: number; hr_max: number; spo2_min: number; count: number };

const H = 220, L = 40, R = 12, T = 16, B = 30;

/** One series: the daily heart-rate range (thin rounded bar, lowest to highest) with the daily average as a line,
 *  plus the personal baseline as a dashed reference. One axis, no legend (the title names it), a hover / focus
 *  tooltip per day, and the same numbers as a table. Charts read left-to-right even in RTL languages. */
export function TrendChart({ days, baseline }: { days: TrendDay[]; baseline: number | null }) {
  const { t, lang } = useI18n();
  const [hi, setHi] = useState<number | null>(null);
  // drawn at the real pixel width, so the 12px labels stay 12px on a phone
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(340);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(Math.max(280, Math.round(el.clientWidth))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const loc = lang === "darija" ? "ar-MA" : lang;
  if (!days.length) return <p className="hint">{t("noTrend")}</p>;
  const rawLo = Math.min(...days.map((d) => d.hr_min), baseline ?? 999) - 5;
  const rawTop = Math.max(...days.map((d) => d.hr_max), baseline ?? 0) + 5;
  const tickStep = Math.max(10, Math.ceil((rawTop - rawLo) / 3 / 10) * 10);
  const lo = Math.floor(rawLo / tickStep) * tickStep;
  const top = Math.ceil(rawTop / tickStep) * tickStep;
  const y = (v: number) => T + (H - T - B) * (1 - (v - lo) / (top - lo));
  const step = (W - L - R) / days.length;
  const x = (i: number) => L + step * (i + 0.5);
  const ticks = Array.from({ length: Math.round((top - lo) / tickStep) + 1 }, (_, k) => lo + k * tickStep);
  const label = (d: string) => new Date(d + "T12:00:00").toLocaleDateString(loc, step < 56 ? { weekday: "narrow" } : { weekday: "short", day: "numeric" });
  const tip = (d: TrendDay) => `${label(d.day)}: ${d.hr_min}–${d.hr_max} bpm, ${t("avg")} ${d.hr_avg}, ${t("o2min")} ${d.spo2_min}%`;
  const avgPath = days.map((d, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(d.hr_avg).toFixed(1)}`).join(" ");
  return (
    <div className="trend" dir="ltr" ref={box}>
      <div className="trend-tip" aria-live="polite">{hi != null ? tip(days[hi]) : baseline ? t("baselineL", { n: baseline }) : "\u00a0"}</div>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="group" aria-label={`${t("trendT")}. ${t("trendS")}`}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="grid" />
            <text x={L - 6} y={y(v) + 4} className="axis" textAnchor="end">{v}</text>
          </g>
        ))}
        {baseline && <line x1={L} x2={W - R} y1={y(baseline)} y2={y(baseline)} className="base" />}
        {days.map((d, i) => (
          <rect key={d.day} x={x(i) - 6} width={12} y={y(d.hr_max)} height={Math.max(4, y(d.hr_min) - y(d.hr_max))} rx={4} className="range" />
        ))}
        <path d={avgPath} className="avg" />
        {days.map((d, i) => <circle key={d.day} cx={x(i)} cy={y(d.hr_avg)} r={hi === i ? 6 : 4} className="dot" />)}
        {days.map((d, i) => <text key={d.day} x={x(i)} y={H - 8} className="axis" textAnchor="middle">{label(d.day)}</text>)}
        {hi != null && <line x1={x(hi)} x2={x(hi)} y1={T} y2={H - B} className="cross" />}
        {days.map((d, i) => (
          <rect key={d.day} x={x(i) - step / 2} width={step} y={0} height={H - B} className="hit" role="button" tabIndex={0} aria-label={tip(d)}
            onMouseEnter={() => setHi(i)} onMouseLeave={() => setHi(null)} onFocus={() => setHi(i)} onBlur={() => setHi(null)} />
        ))}
      </svg>
      <details>
        <summary>{t("showTable")}</summary>
        <table className="table">
          <thead><tr><th>{t("day")}</th><th>{t("hrRange")}</th><th>{t("avg")}</th><th>{t("o2min")}</th></tr></thead>
          <tbody>{days.map((d) => <tr key={d.day}><td>{label(d.day)}</td><td>{d.hr_min}–{d.hr_max}</td><td>{d.hr_avg}</td><td>{d.spo2_min}%</td></tr>)}</tbody>
        </table>
      </details>
    </div>
  );
}
