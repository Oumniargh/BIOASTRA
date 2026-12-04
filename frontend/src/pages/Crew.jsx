import { useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../lib/api.js";
import { byUrgency } from "../lib/format.js";
import { useAuth } from "../lib/auth.jsx";
import { usePolling } from "../hooks/usePolling.js";
import { EmptyState, ErrorState, Sparkline, Spinner, StatusBadge } from "../components/ui.jsx";

export default function Crew() {
  const { data, error, loading, reload } = usePolling(api.getCrew, 10000);
  const { user } = useAuth(), [q, setQ] = useState(""), [f, setF] = useState("all");
  if (loading && !data) return <Spinner />;
  if (error && !data) return <ErrorState message={`${error} The crew list could not be loaded.`} onRetry={reload} />;
  const n = (s) => data.filter((c) => c.status === s).length;
  const list = data.filter((c) => (f === "all" || c.status === f) && `${c.name} ${c.id} ${c.role}`.toLowerCase().includes(q.toLowerCase())).sort(byUrgency);
  return (
    <section>
      <h2>Crew health</h2>
      <p className="muted">Most urgent first. Updates every 10 seconds.</p>
      <p className="sr-only" aria-live="polite">{n("critical")} critical, {n("advisory")} advisory, {n("nominal")} nominal.</p>
      <div className="tiles" role="group" aria-label="Filter by status">
        {[["all", "All crew", data.length], ["critical", "Critical", n("critical")], ["advisory", "Advisory", n("advisory")], ["nominal", "Nominal", n("nominal")]].map(([k, l, c]) =>
          <button key={k} className={`tile ${k}`} aria-pressed={f === k} onClick={() => setF(k)}><b>{c}</b><span>{k !== "all" && <i aria-hidden="true" />}{l}</span></button>)}
      </div>
      <label className="searchRow">Search<input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, ID or role" /></label>
      {list.length === 0 ? <EmptyState title="No astronauts match">Clear the search or choose another status.</EmptyState> :
        <table className="grid-table roster"><thead><tr><th>Astronaut</th><th>Status</th><th>Drift</th><th>Heart rate</th><th>HRV</th><th>Sleep</th><th>HRV, last hours</th></tr></thead>
          <tbody>{list.map((a) => (
            <tr key={a.id} className={a.status}>
              <td data-l="Astronaut"><div className="who"><span className="avatar" aria-hidden="true">{a.id.slice(-2)}</span><div><Link to={`/crew/${a.id}`}><b>{a.name}</b></Link><div className="sub"><span>{a.id}</span><span>{a.role}</span></div>{a.attending && <div className="sub handledBy">{a.attending.name === user.name ? "You are handling" : `Handled by ${a.attending.name}`}, {a.attending.open_actions} open</div>}</div></div></td>
              <td data-l="Status"><StatusBadge status={a.status} /></td>
              <td data-l="Drift" className="metric"><b>{a.drift.toFixed(1)}</b></td><td data-l="Heart rate" className="metric"><b>{a.vitals.hr}</b><small>bpm</small></td><td data-l="HRV" className="metric"><b>{a.vitals.hrv}</b><small>ms</small></td><td data-l="Sleep" className="metric"><b>{a.vitals.sleep}</b><small>h</small></td>
              <td data-l="Trend"><Sparkline data={a.trend} label={`HRV trend for ${a.name}`} /></td></tr>))}</tbody></table>}
    </section>
  );
}
