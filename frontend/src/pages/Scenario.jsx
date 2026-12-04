import { useEffect, useState } from "react";
import * as api from "../lib/api.js";
import { useAsync } from "../hooks/useAsync.js";
import { usePolling } from "../hooks/usePolling.js";
import { LinkChip } from "../components/Cards.jsx";

export default function Scenario() {
  const crew = useAsync(api.getCrew, []), link = usePolling(api.getLink, 2000);
  const [id, setId] = useState("AST-04"), [blackout, setB] = useState(true), [factor, setF] = useState(10), [running, setRun] = useState(false), [sc, setSc] = useState(null), [err, setErr] = useState("");
  useEffect(() => { if (!running) return undefined;
    const t = setInterval(async () => { try { const s = await api.getScenario(); setSc(s); if (s.finished) setRun(false); } catch (e) { setErr(e.message); } }, 600);
    return () => clearInterval(t); }, [running]);
  const start = async () => { setErr(""); try { await api.setTimeScale(factor); await api.inject({ astronaut_id: id, pattern: "hr_up_hrv_down_sleep_loss", during_blackout: blackout }); setRun(true); setSc(await api.getScenario()); } catch (e) { setErr(e.message); } };
  const reset = async () => { await api.resetScenario(); setRun(false); setSc(null); crew.reload(); };
  const pick = async (f) => { setF(f); if (running) await api.setTimeScale(f); };
  return (
    <section className="scenario"><h2>Emergency simulation</h2>
      <p className="notice">Demo and testing tool. It gives one astronaut a worsening health pattern so you can watch the whole response: detection, the surgeon's recommendation, the Critical message to Earth, and its acknowledgement. Crew and surgeons never see this page.</p>
      <div className="panel ctl">
        <label>Astronaut<select value={id} onChange={(e) => setId(e.target.value)} disabled={running}>{(crew.data || []).map((c) => <option key={c.id} value={c.id}>{c.name} ({c.id})</option>)}</select></label>
        <label className="check"><input type="checkbox" checked={blackout} onChange={(e) => setB(e.target.checked)} disabled={running} /> Inject during a communications blackout</label>
        <div role="group" aria-label="Time speed"><span className="muted">Time speed </span>
          {[1, 10, 60, 600].map((f) => <button key={f} className={factor === f ? "on" : ""} aria-pressed={factor === f} onClick={() => pick(f)}>{f}x</button>)}</div>
        <div className="row"><span><button className="primary" onClick={start} disabled={running}>Inject drift</button> <button onClick={reset}>Reset demo</button></span><LinkChip link={link.data} /></div>
        {err && <p className="errText" role="alert">{err}</p>}
      </div>
      <ol className="plain steps" aria-live="polite">{(sc?.steps || []).map((s, i) => <li key={s.label} className={s.done ? "done" : ""}><span aria-hidden="true">{s.done ? "✔" : i + 1}</span> {s.label}<span className="muted">{s.done ? " Done" : " Waiting"}</span></li>)}</ol>
      {!sc && <p className="muted">Choose an astronaut and press Inject drift to start. Use Reset demo to go back to the starting state.</p>}
      {sc?.finished && <p className="notice">The critical alert reached Earth and was acknowledged.</p>}
    </section>
  );
}
