import { useState } from "react";
import { ago, nice, rangeState } from "../lib/format.js";

const RS = { low: ["▼", "Below your range"], ok: ["●", "In range"], high: ["▲", "Above your range"] };
export function VitalCard({ label, unit, value, range }) {
  const st = rangeState(value, range), [icon, text] = RS[st];
  // Gauge: the middle third is this astronaut's usual range; the marker shows where the value sits relative to it.
  const span = range[1] - range[0] || 1, lo = range[0] - span, pos = Math.max(0, Math.min(100, ((value - lo) / (span * 3)) * 100));
  return (
    <div className={`panel stat ${st}`}>
      <span className="muted">{label}</span><b>{value} <small>{unit}</small></b>
      <div className="gauge" aria-hidden="true"><i className="zone" style={{ left: "33.33%", width: "33.33%" }} /><i className="mark" style={{ left: `${pos}%` }} /></div>
      <span className="small"><span aria-hidden="true">{icon}</span> {text} ({range[0]}–{range[1]})</span>
    </div>
  );
}
export function SupplyBar({ item, remaining, total, linked = true }) {
  const pct = total ? Math.round((remaining / total) * 100) : 0, low = pct <= 25;
  return (
    <div className="panel supply">
      <div className="row"><b>{nice(item)}</b><span>{remaining} of {total}{low && <strong className="warnText"> ▲ Low</strong>}</span></div>
      <div className="bar" role="img" aria-label={`${pct}% remaining`}><i className={low ? "low" : ""} style={{ width: `${pct}%` }} /></div>
      {!linked && <p className="muted small">Not used by any protocol.</p>}
    </div>
  );
}
export function CountermeasureCard({ c, canApply, onApply, task, used = [] }) {
  const [ask, setAsk] = useState(false), [note, setNote] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const state = !task ? "none" : task.status === "open" ? "waiting" : "done";
  const go = async () => { setBusy(true); setErr(""); try { await onApply(c.protocol, note.trim()); setNote(""); setAsk(false); } catch (e) { setErr(e.message); } finally { setBusy(false); } };
  const tag = state === "done" ? `Done ${ago(task.done_at)}` : state === "waiting" ? "Sent, waiting for astronaut" : c.available ? "Available" : "Blocked";
  return (
    <div className={`panel cm ${c.available || task ? "" : "off"}`}>
      <div className="row"><b>{c.label}</b><span className={`tag flow ${state}`}>{tag}</span></div>
      <p>{c.fits_reason}</p>
      <ul>{c.supplies.length ? c.supplies.map((s) => <li key={s.item}>{nice(s.item)}: needs {s.needed}, {s.remaining} left</li>) : <li>No supplies needed</li>}</ul>
      {state === "waiting" && <p className="muted small">Sent by {task.assigned_by} {ago(task.created_at)}.{task.note ? ` Your note: "${task.note}"` : ""}</p>}
      {state === "done" && <p className="muted small">The astronaut logged: {used.length ? used.map((u) => `${u.qty} ${nice(u.item)}`).join(", ") : "no supplies used"}. Ship stock is updated.</p>}
      {!c.available && state !== "waiting" && <p className="errText">{c.blocked_reason} {c.alternative && `Try "${c.alternative}" instead.`}</p>}
      {err && <p className="errText" role="alert">{err}</p>}
      {c.available && canApply && state !== "waiting" && (ask
        ? <div><label>Note for the astronaut (optional)<textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="For example: do this before your next sleep period." /></label>
            <div className="row"><span>Send this protocol to the astronaut?</span><span><button className="primary" disabled={busy} onClick={go}>Send</button> <button onClick={() => setAsk(false)}>Cancel</button></span></div></div>
        : <button onClick={() => setAsk(true)}>{state === "done" ? "Send again" : "Send to astronaut"}</button>)}
    </div>
  );
}
export const PacketRow = ({ p, fresh }) => (
  <li className={`pkt ${p.priority} ${fresh ? "fresh" : ""}`}>
    <span className="tag">{p.priority === "critical" ? "■ Critical" : "● Routine"}</span>
    <b>{p.id}</b><span>from {p.sender}</span><span className="muted">{p.status}, {p.attempts} {p.attempts === 1 ? "attempt" : "attempts"}</span>
  </li>
);
export function LinkChip({ link }) {
  if (!link) return <span className="chip">Link status unknown</span>;
  const t = link.state === "blackout" ? `▲ Blackout, ends in ${link.blackout_ends_in_min} min` : link.state === "delayed" ? `● Delayed ${link.one_way_min} min` : "● Link up";
  return <span className={`chip ${link.state}`}>{t}</span>;
}
