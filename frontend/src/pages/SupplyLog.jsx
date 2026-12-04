import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import * as api from "../lib/api.js";
import { useAuth } from "../lib/auth.jsx";
import { nice } from "../lib/format.js";
import { useAsync } from "../hooks/useAsync.js";
import { ErrorState, Spinner } from "../components/ui.jsx";

export default function SupplyLog() {
  const { user } = useAuth(), nav = useNavigate(), taskId = useSearchParams()[0].get("task");
  const inv = useAsync(api.getInventory, []), tasks = useAsync(() => api.getTasks(user.astronaut_id), []);
  const [qty, setQty] = useState(null), [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  const task = tasks.data?.find((t) => t.id === taskId);
  useEffect(() => { if (inv.data && tasks.data && qty === null)
    setQty(Object.fromEntries(inv.data.map((i) => [i.item, Math.min((i.stock ?? i.remaining), task?.supplies.find((s) => s.item === i.item)?.needed || 0)]))); }, [inv.data, tasks.data]); // eslint-disable-line
  if ((inv.loading && !inv.data) || qty === null) return inv.error ? <ErrorState message={inv.error} onRetry={inv.reload} /> : <Spinner />;
  const step = (item, n, max) => setQty({ ...qty, [item]: Math.max(0, Math.min(max, qty[item] + n)) });
  const used = Object.entries(qty).filter(([, q]) => q > 0).map(([item, q]) => ({ item, qty: q }));
  const save = async () => { setBusy(true); setErr("");
    try { if (task) await api.completeTask(task.id, used); else await api.logUse(user.astronaut_id, used);
      nav("/me", { state: { notice: used.length ? `Saved. Removed from ship stock: ${used.map((u) => `${u.qty} ${nice(u.item)}`).join(", ")}.` : "Saved. No supplies used." } });
    } catch (e) { setErr(e.message); } finally { setBusy(false); } };
  return (
    <section><Link to="/me" className="back">‹ Back to my day</Link>
      <h2>What did you use?</h2>
      <p className="muted">{task ? `For: ${task.label}. ` : ""}Set how much you used. We take it out of the ship's stock so the crew knows what is left.</p>
      <table className="grid-table"><thead><tr><th>Supply</th><th>Left in stock</th><th>You used</th></tr></thead>
        <tbody>{inv.data.map((i) => <tr key={i.item}><td data-l="Supply">{nice(i.item)}</td><td data-l="Left in stock">{(i.stock ?? i.remaining)}</td>
          <td data-l="You used"><span className="stepper"><button aria-label={`Use fewer ${nice(i.item)}`} onClick={() => step(i.item, -1, (i.stock ?? i.remaining))} disabled={qty[i.item] === 0}>−</button>
            <b>{qty[i.item]}</b><button aria-label={`Use more ${nice(i.item)}`} onClick={() => step(i.item, 1, (i.stock ?? i.remaining))} disabled={qty[i.item] >= (i.stock ?? i.remaining)}>+</button></span></td></tr>)}</tbody></table>
      {err && <p className="errText" role="alert">{err}</p>}
      <p><button className="primary" onClick={save} disabled={busy}>{task ? "Confirm and mark done" : "Save"}</button>{" "}
        {used.length === 0 && <span className="muted">Nothing is selected, so no supplies will be removed.</span>}</p>
    </section>
  );
}