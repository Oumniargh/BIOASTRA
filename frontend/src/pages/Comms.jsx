import { useEffect, useRef, useState } from "react";
import * as api from "../lib/api.js";
import { usePolling } from "../hooks/usePolling.js";
import { ErrorState, Spinner } from "../components/ui.jsx";
import { SpaceWeatherPanel, useSpaceWeather } from "../components/SpaceWeather.jsx";
import { LinkChip, PacketRow } from "../components/Cards.jsx";

export default function Comms() {
  const sw = useSpaceWeather(), link = usePolling(api.getLink, 3000), q = usePolling(api.getQueue, 3000);
  const seen = useRef(null), [fresh, setFresh] = useState({}), [msg, setMsg] = useState("");
  useEffect(() => {
    if (!q.data) return;
    const ids = q.data.queue.map((p) => p.id);
    if (seen.current) {
      const news = q.data.queue.filter((p) => !seen.current.includes(p.id) && p.priority === "critical");
      if (news.length) { const n = q.data.queue.filter((p) => p.priority === "routine").length;
        setFresh(Object.fromEntries(news.map((p) => [p.id, true]))); setMsg(`Critical packet ${news[0].id} jumped ahead of ${n} routine packets.`);
        setTimeout(() => setFresh({}), 4000); }
    }
    seen.current = ids;
  }, [q.data]);
  if ((q.loading && !q.data) || (link.loading && !link.data)) return <Spinner />;
  if (q.error && !q.data) return <ErrorState message={q.error} onRetry={q.reload} />;
  const L = link.data, pct = L?.state === "blackout" ? Math.min(100, (L.blackout_ends_in_min / 180) * 100) : 0;
  return (
    <section><h2>Communications</h2>
      <div className="panel"><div className="row"><LinkChip link={L} /><span className="muted">One-way light time {L?.one_way_min} min, round trip {(L?.one_way_min || 0) * 2} min{L?.delay_source ? ` (${L.delay_source})` : ""}</span></div>
        <div className="timeline" role="img" aria-label={L?.state === "blackout" ? `Blackout for the next ${L.blackout_ends_in_min} minutes` : "No blackout in the next 3 hours"}>
          <i style={{ width: `${pct}%` }} /></div>
        <p className="muted small">Next 3 hours. The filled part is blackout; packets wait in the queue until it ends.</p></div>
      <SpaceWeatherPanel sw={sw.data} />
      {L?.blackout_source && <p className="notice">{L.blackout_source}.</p>}
      <div role="status" aria-live="polite" className={msg ? "notice" : ""}>{msg}</div>
      <h3>Queue ({q.data.queue.length} waiting)</h3>
      <ol className="plain pkts">{q.data.queue.map((p) => <PacketRow key={p.id} p={p} fresh={fresh[p.id]} />)}</ol>
      {q.data.queue.length === 0 && <p className="muted">Queue is empty. Everything has been sent.</p>}
      <h3>Delivered</h3>
      <ol className="plain pkts">{q.data.delivered.map((p) => <PacketRow key={p.id} p={p} />)}</ol>
      <p className="muted">Duplicates dropped: <b>{q.data.dropped_duplicates}</b></p>
    </section>
  );
}
