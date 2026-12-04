import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import * as api from "../lib/api.js";
import { useAuth } from "../lib/auth.jsx";
import { PLAIN, VITALS, nice, rangeState } from "../lib/format.js";
import { useAsync } from "../hooks/useAsync.js";
import { usePolling } from "../hooks/usePolling.js";
import { ErrorState, Spinner, StatusBadge } from "../components/ui.jsx";

const SYMPTOMS = ["Headache", "Nausea", "Dizzy", "Poor sleep", "Muscle pain", "Short of breath"];
const WORD = { low: "Lower than usual", ok: "Usual", high: "Higher than usual" };

export default function MyHealth() {
  const { user } = useAuth(), nav = useNavigate(), loc = useLocation(), id = user.astronaut_id;
  const a = useAsync(() => api.getAstronaut(id), [id]);
  const t = usePolling(() => api.getTasks(id), 8000, [id]);
  const [feel, setFeel] = useState(""), [sym, setSym] = useState([]), [note, setNote] = useState(""), [sent, setSent] = useState(false);
  if (a.loading && !a.data) return <Spinner />;
  if (a.error && !a.data) return <ErrorState message={a.error} onRetry={a.reload} />;
  const d = a.data, [word, line] = PLAIN[d.status], tasks = t.data || [], open = tasks.filter((x) => x.status === "open");
  const toggle = (s) => setSym(sym.includes(s) ? sym.filter((x) => x !== s) : [...sym, s]);
  const send = async (e) => { e.preventDefault(); await api.submitCheckin(id, { feeling: feel, symptoms: sym, note }); setSent(true); };
  return (
    <section className="me">
      {loc.state?.notice && <p className="notice" role="status">{loc.state.notice}</p>}
      <h2>Hello, {d.name}</h2>
      <div className={`panel today ${d.status}`}>
        <div className="row"><h3>Your health today: {word}</h3><StatusBadge status={d.status} /></div>
        <p>{line}</p>
        {d.drivers.length > 0 && <ul>{d.drivers.map((x) => <li key={x.name}>{x.name} is {x.delta_pct < 0 ? "lower" : "higher"} than your usual ({Math.abs(x.delta_pct)}%).</li>)}</ul>}
      </div>

      <h3>Your tasks ({open.length} to do)</h3>
      {tasks.length === 0 && <p className="muted">Nothing to do right now. Check back later.</p>}
      {tasks.map((x) => (
        <div key={x.id} className={`panel task ${x.status}`}>
          <div className="row"><b>{x.label}</b>{x.status === "done" ? <span className="muted">Done</span> : <button className="primary" onClick={() => nav(`/supplies/log?task=${x.id}`)}>Done</button>}</div>
          <p>{x.how}</p>
          {x.note && <p><b>Note from {x.assigned_by}:</b> {x.note}</p>}
          <p className="muted small">{x.supplies.length ? `Usually uses: ${x.supplies.map((s) => `${s.needed} ${nice(s.item)}`).join(", ")}.` : "Uses no supplies."} Sent by {x.assigned_by}.</p>
        </div>))}

      <h3>Your numbers</h3>
      <table className="grid-table"><thead><tr><th>Measure</th><th>Now</th><th>Your usual range</th><th>How it looks</th></tr></thead>
        <tbody>{VITALS.map(([k, l, u]) => { const s = rangeState(d.vitals[k], d.baseline[k]);
          return <tr key={k} className={s === "ok" ? "" : "flag"}><td data-l="Measure">{l}</td><td data-l="Now">{d.vitals[k]} {u}</td><td data-l="Usual range">{d.baseline[k][0]} to {d.baseline[k][1]}</td><td data-l="How it looks">{s === "ok" ? "" : s === "high" ? "▲ " : "▼ "}{WORD[s]}</td></tr>; })}</tbody></table>

      <h3>Daily check-in</h3>
      {sent ? <p className="notice" role="status">Sent to the medical team. Thank you.</p> :
        <form className="panel" onSubmit={send}>
          <fieldset><legend>How do you feel?</legend>{["Good", "Tired", "Unwell"].map((f) => <label key={f} className="opt"><input type="radio" name="feel" required checked={feel === f} onChange={() => setFeel(f)} /> {f}</label>)}</fieldset>
          <fieldset><legend>Anything bothering you?</legend>{SYMPTOMS.map((s) => <label key={s} className="opt"><input type="checkbox" checked={sym.includes(s)} onChange={() => toggle(s)} /> {s}</label>)}</fieldset>
          <label>Anything else to tell the medical team?<textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} /></label>
          <button className="primary">Send check-in</button></form>}
    </section>
  );
}
