import { useState } from "react";
import * as api from "../lib/api.js";
import { byUrgency } from "../lib/format.js";
import { useAuth } from "../lib/auth.jsx";
import { usePolling } from "../hooks/usePolling.js";
import { CabinPanel, CrewCard, MissionPanel } from "../components/Dashboard.jsx";
import { EmptyState, ErrorState, Spinner } from "../components/ui.jsx";

/** Staff home: mission and cabin overview on top, then every crew member, most urgent first. */
export default function Crew() {
  const { data, error, loading, reload } = usePolling(api.getCrew, 10000);
  const link = usePolling(api.getLink, 5000), mission = usePolling(api.getMission, 60000), cabin = usePolling(api.getCabin, 30000);
  const { user } = useAuth(), [q, setQ] = useState(""), [f, setF] = useState("all");
  if (loading && !data) return <Spinner />;
  if (error && !data) return <ErrorState message={`${error} The crew list could not be loaded.`} onRetry={reload} />;
  const n = (s) => data.filter((c) => c.status === s).length;
  const list = data.filter((c) => (f === "all" || c.status === f) && `${c.name} ${c.id} ${c.role}`.toLowerCase().includes(q.toLowerCase())).sort(byUrgency);
  return (
    <section>
      <h2>Mission dashboard</h2>
      <p className="muted">The ship and the crew at a glance. Updates every 10 seconds.</p>
      <div className="dash">
        <MissionPanel link={link.data} mission={mission.data} />
        {cabin.data ? <CabinPanel cabin={cabin.data} /> : cabin.error ? <div className="panel"><b>Cabin readings are not available right now.</b><p className="muted small">{cabin.error}</p></div> : <div className="panel"><Spinner /></div>}
      </div>

      <h3 className="sectionH">Crew health</h3>
      <p className="muted">Most urgent first.</p>
      <p className="sr-only" aria-live="polite">{n("critical")} critical, {n("advisory")} advisory, {n("nominal")} nominal.</p>
      <div className="tiles" role="group" aria-label="Filter by status">
        {[["all", "All crew", data.length], ["critical", "Critical", n("critical")], ["advisory", "Advisory", n("advisory")], ["nominal", "Nominal", n("nominal")]].map(([k, l, c]) =>
          <button key={k} className={`tile ${k}`} aria-pressed={f === k} onClick={() => setF(k)}><b>{c}</b><span>{k !== "all" && <i aria-hidden="true" />}{l}</span></button>)}
      </div>
      <label className="searchRow">Search<input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, ID or role" /></label>
      {list.length === 0 ? <EmptyState title="No astronauts match">Clear the search or choose another status.</EmptyState> :
        <div className="crewGrid">{list.map((a) => <CrewCard key={a.id} a={a} userName={user.name} />)}</div>}
    </section>
  );
}
