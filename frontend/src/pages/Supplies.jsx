import { Link } from "react-router-dom";
import * as api from "../lib/api.js";
import { useAuth } from "../lib/auth.jsx";
import { ago, nice } from "../lib/format.js";
import { usePolling } from "../hooks/usePolling.js";
import { EmptyState, ErrorState, Spinner } from "../components/ui.jsx";

export default function Supplies() {
  const { can } = useAuth(), inv = usePolling(api.getInventory, 8000), use = usePolling(api.getUsage, 8000);
  if (inv.loading && !inv.data) return <Spinner />;
  if (inv.error && !inv.data) return <ErrorState message={inv.error} onRetry={inv.reload} />;
  return (
    <section>
      <div className="row"><h2>Ship supplies</h2>{can("log") && <Link className="btn primary" to="/supplies/log">Log what I used</Link>}</div>
      <p className="muted">Supplies at 25% or less are marked low.</p>
      <table className="grid-table"><thead><tr><th>Supply</th><th>In stock</th><th>Level</th><th>Note</th></tr></thead>
        <tbody>{inv.data.map((s) => { const p = Math.round((s.remaining / s.total) * 100), low = p <= 25;
          return <tr key={s.item} className={low ? "flag" : ""}><td data-l="Supply">{nice(s.item)}</td><td data-l="In stock">{s.remaining} of {s.total}</td>
            <td data-l="Level"><span className="bar" role="img" aria-label={`${p}% left`}><i className={low ? "low" : ""} style={{ width: `${p}%` }} /></span></td>
            <td data-l="Note">{low ? (s.remaining === 0 ? "▲ Empty" : "▲ Low") : ""} {!s.linked && "Not used by any protocol"}</td></tr>; })}</tbody></table>
      <h3>Recent use</h3>
      {!use.data || use.data.length === 0 ? <EmptyState title="Nothing logged yet">Supplies appear here when crew mark a task done.</EmptyState> :
        <table className="grid-table"><thead><tr><th>When</th><th>Who</th><th>Supply</th><th>Amount</th></tr></thead>
          <tbody>{use.data.slice(0, 15).map((u) => <tr key={u.id}><td data-l="When">{ago(u.at)}</td><td data-l="Who">{u.name}</td><td data-l="Supply">{nice(u.item)}</td><td data-l="Amount">{u.qty}</td></tr>)}</tbody></table>}
    </section>
  );
}
