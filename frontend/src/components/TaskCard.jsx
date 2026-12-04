import { Link } from "react-router-dom";
import { nice } from "../lib/format.js";

export function TaskCard({ task, onNotDone, busy }) {
  const open = task.status === "open";
  const statusLabel = task.status === "done" ? "Done" : task.status === "not_done" ? "Not done" : null;
  const supplySummary = task.supplies.length
    ? `Usually uses: ${task.supplies.map((s) => `${s.needed} ${nice(s.item)}`).join(", ")}.`
    : "Uses no supplies.";

  return (
    <article className={`panel task ${task.status}`}>
      <div className="row">
        <b>{task.label}</b>
        {open ? (
          <span className="row task-actions">
            <Link className="btn primary" to={`/supplies/log?task=${encodeURIComponent(task.id)}`}>Done</Link>
            <button type="button" onClick={() => onNotDone(task.id)} disabled={busy}>Not done</button>
          </span>
        ) : <span className="muted">{statusLabel}</span>}
      </div>
      {task.why && <p className="muted">{task.why}</p>}
      <p>{task.how}</p>
      {task.note && <p><b>Note from {task.assigned_by}:</b> {task.note}</p>}
      <p className="muted small">{supplySummary} {task.is_recommendation ? "Suggested automatically from your readings." : `Sent by ${task.assigned_by}.`}</p>
    </article>
  );
}
