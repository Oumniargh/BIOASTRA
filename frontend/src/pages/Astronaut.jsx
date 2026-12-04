import { HandledBanner, WriteRecommendation, WrittenList } from "../components/Recommend.jsx";
import { StormNote, useSpaceWeather } from "../components/SpaceWeather.jsx";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import * as api from "../lib/api.js";
import { useAuth } from "../lib/auth.jsx";
import { VITALS, ago } from "../lib/format.js";
import { useAsync } from "../hooks/useAsync.js";
import { usePolling } from "../hooks/usePolling.js";
import { EmptyState, ErrorState, Spinner, StatusBadge, Tabs } from "../components/ui.jsx";
import { BaselineChart, ForecastChart } from "../components/Charts.jsx";
import { CountermeasureCard, VitalCard } from "../components/Cards.jsx";

/** What to do about this status: protocols that fit the health pattern and the supplies on board, and where each one stands. */
function Actions({ id, canApply }) {
  const sw = useSpaceWeather();
  const cm = usePolling(() => api.getCountermeasures(id), 8000, [id]), tk = usePolling(() => api.getTasks(id), 8000, [id]), use = usePolling(api.getUsage, 8000);
  const send = async (protocol, note) => { await api.applyCountermeasure(id, protocol, note); await Promise.all([cm.reload(), tk.reload()]); };
  const latest = (p) => { const l = (tk.data || []).filter((t) => t.protocol === p); return l.find((t) => t.status === "open") || [...l].reverse().find((t) => t.status === "done"); };
  return (
    <section className="actions" aria-labelledby="acts-h">
      <h3 id="acts-h">Recommended actions</h3>
      <StormNote sw={sw.data} />
      <HandledBanner tasks={tk.data} />
      <p className="muted">Based on this astronaut's status and the supplies on board. {canApply ? "Send one and it appears on the astronaut's My day page. When they mark it Done and log what they used, the ship's stock updates here." : "Only medical staff can send these."}</p>
      {cm.loading && !cm.data ? <Spinner /> : cm.error && !cm.data ? <ErrorState message={cm.error} onRetry={cm.reload} /> :
        cm.data.length === 0 ? <EmptyState title="No action needed">This astronaut is nominal. Recommendations appear here if the status changes.</EmptyState> :
        [...cm.data].sort((x, y) => Number(!(y.available || latest(y.protocol))) * -1 + Number(!(x.available || latest(x.protocol)))).map((c) => {
          const t = latest(c.protocol);
          return <CountermeasureCard key={c.protocol} c={c} canApply={canApply} onApply={send} task={t} used={t ? (use.data || []).filter((u) => u.task_id === t.id) : []} />; })}
      {canApply && <WriteRecommendation id={id} onSent={tk.reload} />}
      <WrittenList tasks={tk.data} usage={use.data} />
    </section>
  );
}

export default function Astronaut() {
  const { id } = useParams(), { can } = useAuth();
  const [tab, setTab] = useState("overview"), [vital, setVital] = useState("hrv"), [notes, setNotes] = useState(""), [saved, setSaved] = useState("");
  const a = useAsync(() => api.getAstronaut(id), [id]);
  const fc = useAsync(() => api.getForecast(id), [id]);
  useEffect(() => { if (a.data) setNotes(a.data.file.notes); }, [a.data]);
  if (a.loading && !a.data) return <Spinner />;
  if (a.error && !a.data) return <ErrorState message={a.error} onRetry={a.reload} />;
  const d = a.data;
  const ack = async (alertId) => { await api.ackAlert(alertId); a.reload(); };
  const save = async () => { await api.saveNotes(id, notes); setSaved("Saved"); };
  return (
    <section>
      <Link to="/" className="back">‹ Crew</Link>
      <div className="hero">
        <div><h2>{d.name}</h2><div className="meta"><span>{d.id}</span><span>{d.role}</span><span>Age {d.file.age}</span><span>Blood {d.file.blood}</span><span>Updated {ago(d.updated_at)}</span></div>
          <p className="allergy"><span aria-hidden="true">▲</span> Allergies: {d.file.allergies}</p></div><StatusBadge status={d.status} />
      </div>
      {d.checkin && <p className="panel">Latest check-in ({ago(d.checkin.at)}): <b>{d.checkin.feeling}</b>{d.checkin.symptoms?.length ? `, ${d.checkin.symptoms.join(", ")}` : ""}{d.checkin.note ? `. "${d.checkin.note}"` : ""}</p>}
      <div className={`panel banner ${d.status}`}>
        <h3>Why this status</h3>
        {d.drivers.length === 0 ? <p className="muted">All vitals are within this astronaut's personal baseline.</p> :
          <ol className="drivers">{[...d.drivers].sort((x, y) => Math.abs(y.delta_pct) - Math.abs(x.delta_pct)).map((x) =>
            <li key={x.name}><b>{x.name}</b>: {x.delta_pct > 0 ? "+" : ""}{x.delta_pct}% vs own baseline. {x.note}.</li>)}</ol>}
      </div>
      <Actions id={id} canApply={can("apply")} />
      <Tabs value={tab} onChange={setTab} tabs={[["overview", "Vitals"], ["trends", "Trends"], ["forecast", "48 h forecast"], ["file", "File and alerts"]]} />

      {tab === "overview" && <div className="vitals">{VITALS.map(([k, l, u]) => <VitalCard key={k} label={l} unit={u} value={d.vitals[k]} range={d.baseline[k]} />)}</div>}

      {tab === "trends" && <div className="panel">
        <label>Vital<select value={vital} onChange={(e) => setVital(e.target.value)}>
          <option value="hrv">HRV</option><option value="hr">Heart rate</option><option value="sleep">Sleep</option></select></label>
        <p className="muted">Solid line: last 72 hours. Dashed: 48-hour forecast. Shaded: this astronaut's normal range.</p>
        <BaselineChart data={d.series} vital={vital} /></div>}

      {tab === "forecast" && (fc.loading && !fc.data ? <Spinner /> : fc.error ? <ErrorState message={fc.error} onRetry={fc.reload} /> :
        <div className="panel"><h3>Peak risk {fc.data.peak_risk}% in {fc.data.peak_in_hours} h</h3><p>{fc.data.explanation}</p><ForecastChart points={fc.data.points} /></div>)}

      {tab === "file" && <>
        <div className="panel"><h3>Medical file</h3>
          <dl><dt>Age</dt><dd>{d.file.age}</dd><dt>Blood type</dt><dd>{d.file.blood}</dd><dt>Allergies</dt><dd>{d.file.allergies}</dd></dl>
          <label>Notes<textarea rows={3} value={notes} readOnly={!can("notes")} onChange={(e) => { setNotes(e.target.value); setSaved(""); }} /></label>
          {can("notes") && <button onClick={save}>Save notes</button>} {saved && <span role="status"> {saved}</span>}</div>
        <div className="panel"><h3>Alert history</h3>
          {d.alerts.length === 0 ? <p className="muted">No alerts for this astronaut.</p> : <ul className="plain">{d.alerts.map((al) => (
            <li key={al.id} className="row"><span><b>{al.level === "critical" ? "■ Critical" : "▲ Advisory"}</b> {al.id}, {ago(al.created_at)}</span>
              {al.acked_by ? <span className="muted">Acknowledged by {al.acked_by}</span> : can("ack") ? <button onClick={() => ack(al.id)}>Acknowledge</button> : <span className="muted">Not acknowledged</span>}</li>))}</ul>}</div></>}
    </section>
  );
}
