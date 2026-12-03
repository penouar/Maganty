import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { usePoll } from "../lib/hooks";
import { useSession } from "../lib/session";
import { useToast } from "../components/ui";

type Log = { type: string; to: string; body: string; title?: string; priority?: string; status?: string; error?: string };
const PRESETS: [string, number, number, "fall" | null][] = [
  ["72 bpm (normal)", 72, 97, null], ["135 bpm (fast)", 135, 97, null], ["36 bpm (slow)", 36, 96, null],
  ["SpO₂ 88%", 82, 88, null], ["Fall", 90, 97, "fall"],
];

/** Developer tools (DEV_TOOLS=true, never in production). English only on purpose. Acts as the signed-in patient. */
export default function DevPage() {
  const { session, config } = useSession();
  const toast = useToast();
  const [hr, setHr] = useState("130"), [ox, setOx] = useState("97"), [ff, setFf] = useState(true);
  const [log, setLog] = useState<Log[]>([]);
  const [armed, setArmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const isPatient = session?.role === "patient";

  usePoll(async () => { if (isPatient && config?.dev_tools) setLog(await api<Log[]>("/dev/outbox")); }, 2000, [isPatient, config?.dev_tools]);

  if (!config?.dev_tools) return <main className="main"><h1 className="status-title">Not found</h1><Link className="btn" to="/">Home</Link></main>;

  const run = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(true);
    try { await fn(); toast(label, "ok"); } catch (e) { toast(e instanceof ApiError ? e.message : "failed", "error"); } finally { setBusy(false); }
  };
  const send = (h: number, o: number, event: "fall" | null) => run(`Sent ${h} bpm, ${o}%${event ? " + fall" : ""}`, async () => {
    const r = await api<{ triggered: boolean; abnormal_reason: string | null; paused: boolean }>("/dev/reading",
      { method: "POST", body: { heart_rate: h, oxygen: o, fast_forward: ff, ...(event ? { event } : {}) } });
    if (r.paused) toast("Monitoring is paused: no check-in.", "warn");
    else if (r.triggered) toast("Check-in started on the patient app.", "warn");
  });
  const submit = (e: FormEvent) => { e.preventDefault(); const h = Number(hr), o = Number(ox); if (h >= 20 && h <= 250 && o >= 50 && o <= 100) send(h, o, null); else toast("HR 20-250, SpO2 50-100", "error"); };

  return (
    <div className="app dev">
      <header className="top"><div className="who"><b>Developer tools</b><span>{config.app_env} · model: {config.model_provider}</span></div>
        <Link className="btn" to="/">Open the app</Link></header>
      <main className="main wide">
        {!isPatient && <p className="notice red" role="alert">Sign in as a patient in this browser first: the tools act as that patient's watch.</p>}
        <section className="card" aria-labelledby="w">
          <h2 id="w">Watch: send one reading</h2>
          <div className="row">{PRESETS.map(([l, h, o, ev]) => <button key={l} type="button" className="btn" disabled={!isPatient || busy} onClick={() => send(h, o, ev)}>{l}</button>)}</div>
          <form className="row" onSubmit={submit}>
            <div className="field"><label htmlFor="hr">Heart rate (bpm)</label><input id="hr" className="input" inputMode="numeric" value={hr} onChange={(e) => setHr(e.target.value)} /></div>
            <div className="field"><label htmlFor="ox">SpO₂ (%)</label><input id="ox" className="input" inputMode="numeric" value={ox} onChange={(e) => setOx(e.target.value)} /></div>
            <button type="submit" className="btn primary" disabled={!isPatient || busy}>Send</button>
          </form>
          <label className="switch">Fast-forward (pretend an abnormal heart rate already lasted 30 s)<input type="checkbox" checked={ff} onChange={(e) => setFf(e.target.checked)} /></label>
          <p className="notice info">To stream readings like a real watch, use ⌚ in the patient app.</p>
        </section>
        <section className="card" aria-labelledby="a">
          <h2 id="a">Answer for me (the current question)</h2>
          <p>The mock model's questions differ per patient, so these answer by meaning, whatever the question is.</p>
          <div className="row">
            {([["Reassuring", "reassuring"], ["Concerning", "concerning"], ["Not sure", "unsure"], ["I need help", "emergency"]] as const).map(([l, intent]) => (
              <button key={intent} type="button" className="btn" disabled={!isPatient || busy}
                onClick={() => run(`Answered: ${l}`, () => api("/dev/autoanswer", { method: "POST", body: { intent } }))}>{l}</button>
            ))}
          </div>
        </section>
        <AiStatus />
        <section className="card" aria-labelledby="s">
          <h2 id="s">Skip waiting (moves the simulated clock)</h2>
          <div className="row">
            {[["+15 s (no answer)", 15], ["+11 s (cancel window)", 11], ["+2 min (no caregiver)", 121], ["+5 min (cool-down)", 301]].map(([l, s]) => (
              <button key={l} type="button" className="btn" disabled={!isPatient || busy} onClick={() => run(`Skipped ${l}`, () => api(`/dev/skip?seconds=${s}`, { method: "POST" }))}>{l}</button>
            ))}
          </div>
        </section>
        <section className="card" aria-labelledby="r">
          <h2 id="r">Reset</h2>
          <p>Deletes every alert, reading and notification; keeps accounts and restores the demo patient's setup.</p>
          <button type="button" className={`btn ${armed ? "danger" : ""}`} disabled={!session || busy}
            onClick={() => { if (!armed) { setArmed(true); window.setTimeout(() => setArmed(false), 4000); return; } setArmed(false); run("Fresh demo ready", () => api("/dev/reset", { method: "POST" })); }}>
            {armed ? "Erase everything? Click again" : "Reset demo data"}
          </button>
        </section>
        <section className="card" aria-labelledby="l">
          <h2 id="l">What the system sent (in-app notifications + simulated calls)</h2>
          <div className="log" aria-live="polite">
            {log.length === 0 && <div>Nothing sent yet.</div>}
            {log.slice().reverse().map((m, i) => (
              <div key={i}><b>{m.type === "call" ? "📞 Call (simulated)" : m.priority === "emergency" ? "🚨 In-app" : "🔔 In-app"} → {m.to}</b>
                {m.status ? ` · ${m.status}` : ""}{m.error ? ` · ${m.error}` : ""}<br />{m.body}</div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}

type Call = { model_call_id: number; alert_id: number | null; step: number; model: string; valid: boolean; error: string | null;
  latency_ms: number | null; request: Record<string, unknown> | null; response: Record<string, unknown> | null; at: string | null };
type Status = { provider: string; active_model: string; model_name: string; api_key_present: boolean; real_model_enabled: boolean;
  bank: { questions: number; topics: Record<string, number>; languages: string[] }; scoring: Record<string, number>;
  scoring_status: string; how_to_switch: string[]; recent_calls: Call[] };

/** AI status (developer / admin): which model runs, the question bank, the latest calls with their exact inputs. */
function AiStatus() {
  const [st, setSt] = useState<Status | null>(null);
  usePoll(async () => setSt(await api<Status>("/dev/ai-status")), 4000, []);
  if (!st) return null;
  return (
    <section className="card" aria-labelledby="ai">
      <h2 id="ai">AI status</h2>
      <p><b>Provider:</b> {st.provider} · <b>running:</b> {st.active_model}
        {st.real_model_enabled ? ` (${st.model_name})` : " · the real model is OFF"} · API key {st.api_key_present ? "present" : "absent"}</p>
      <p><b>Question bank:</b> {st.bank.questions} questions, {Object.keys(st.bank.topics).length} topics, languages {st.bank.languages.join(", ")}</p>
      <p><b>Scoring</b> ({st.scoring_status}): {Object.entries(st.scoring).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>
      <details><summary>How to switch to the real model</summary><ul>{st.how_to_switch.map((x) => <li key={x}>{x}</li>)}</ul></details>
      <h3>Latest decisions and questions</h3>
      <div className="log">
        {st.recent_calls.length === 0 && <div>No model calls yet.</div>}
        {st.recent_calls.map((c) => (
          <details key={c.model_call_id}>
            <summary>#{c.alert_id} step {c.step} · {c.model} · {String(c.response?.kind ?? "")} {String(c.response?.key ?? c.response?.outcome ?? "")}
              {c.response?.reason ? ` - ${String(c.response.reason)}` : ""} · {c.latency_ms ?? 0} ms{c.valid ? "" : " · INVALID"}</summary>
            <pre className="json">{JSON.stringify(c.request, null, 2)}</pre>
          </details>
        ))}
      </div>
    </section>
  );
}
