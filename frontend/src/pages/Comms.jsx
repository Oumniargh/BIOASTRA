import { useEffect, useRef, useState } from "react";
import * as api from "../lib/api.js";
import { usePolling } from "../hooks/usePolling.js";
import { ErrorState, Spinner } from "../components/ui.jsx";
import { SpaceWeatherPanel, useSpaceWeather } from "../components/SpaceWeather.jsx";
import { LinkChip } from "../components/Cards.jsx";

/* ---------- small helpers ---------- */
const mins = (m) => {
  m = Math.max(0, Math.round(m || 0));
  if (m < 1) return "under 1 min";
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60), r = m % 60;
  return r ? `${h} h ${r} min` : `${h} h`;
};
const waited = (iso) => { if (!iso) return ""; const m = (Date.now() - new Date(iso)) / 60000; return m < 1 ? "just now" : mins(m); };
const clock = (iso) => (iso ? new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "");
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const isCritical = (p) => p.priority === "critical";

/** Backends and the mock use different words for a packet's state. Map them all to four stages. */
const DONE = new Set(["acked", "acknowledged", "delivered", "confirmed"]);
const RETRY = new Set(["resent", "retry", "retrying"]);
const SENT = new Set(["sent", "in_flight", "in-flight"]);
export const stageOf = (p) => { const s = String(p.status || "").toLowerCase(); return DONE.has(s) ? "confirmed" : RETRY.has(s) ? "retrying" : SENT.has(s) ? "sent" : "waiting"; };
const STAGE_TEXT = {
  waiting: "Waiting for the link", retrying: "Retrying after a failed attempt",
  sent: "Sent, waiting for Earth to confirm", confirmed: "Confirmed by Earth",
};

const sender = (id, names) => (id === "CABIN" ? "Cabin sensors" : names[id] ? `${names[id]} (${id})` : id);

/** One plain sentence that answers "what is the situation right now?" */
export function summarize(L, queue) {
  const n = queue.length, crit = queue.filter(isCritical).length, oneWay = L.one_way_min ?? 0;
  const owed = n === 0 ? "Nothing is waiting to be sent." : `${plural(n, "packet is", "packets are")} waiting${crit ? `, ${crit} of them critical` : ""}.`;
  if (L.state === "blackout") return `The link to Earth is blacked out for about ${mins(L.blackout_ends_in_min)}. Nothing can be sent until it reopens. ${owed}${crit ? " Critical packets will go first." : ""}`;
  if (L.state === "delayed") return `The link is open but slow. A message takes ${mins(oneWay)} to reach Earth, and its confirmation takes ${mins(oneWay * 2)} to come back. ${owed}`;
  return `The link is up. ${owed}`;
}

/* ---------- pieces ---------- */
function Stat({ label, value, sub, tone }) {
  return <li className={`cstat ${tone || ""}`}><span className="muted">{label}</span><b>{value}</b><span className="small">{sub}</span></li>;
}

/** Next 3 hours. Blackout is hatched (a pattern, not just a colour) and labelled in words. */
function Timeline({ L }) {
  const SPAN = 180, blackout = L.state === "blackout", ends = blackout ? Math.max(0, L.blackout_ends_in_min ?? 0) : 0;
  const pct = Math.min(100, (ends / SPAN) * 100), beyond = ends > SPAN;
  const label = !blackout ? (L.state === "delayed" ? `Link open for the next 3 hours, with a ${mins(L.one_way_min)} delay each way.` : "Link open for the next 3 hours.")
    : beyond ? "Blackout lasts longer than the next 3 hours." : `Blackout for the next ${mins(ends)}, then the link reopens.`;
  return (
    <div className="tl">
      <p className="tlText"><b>{label}</b></p>
      <div className="tlBar" role="img" aria-label={label}>
        {ends > 0 && <i className="tlBlack" style={{ width: `${pct}%` }} />}
        <i className="tlOpen" />
      </div>
      <div className="tlTicks" aria-hidden="true"><span>Now</span><span>+1 h</span><span>+2 h</span><span>+3 h</span></div>
      <div className="tlKey small"><span><i className="swatch black" aria-hidden="true" /> Blackout: nothing can be sent</span><span><i className="swatch open" aria-hidden="true" /> Link open: packets send</span></div>
    </div>
  );
}

/** Where every packet is in its journey, left to right. */
function Journey({ queue, delivered }) {
  const c = { waiting: 0, retrying: 0, sent: 0 };
  queue.forEach((p) => { const s = stageOf(p); if (s in c) c[s] += 1; else c.waiting += 1; });
  const steps = [
    ["Waiting", c.waiting, "Stored on board until the link opens"],
    ["Retrying", c.retrying, "A send failed and will be tried again"],
    ["Sent", c.sent, "On its way, Earth has not confirmed yet"],
    ["Confirmed", delivered.length, "Earth acknowledged it. Done"],
  ];
  return (
    <ol className="journey plain" aria-label="Packet journey">
      {steps.map(([label, n, hint], i) => (
        <li key={label} className={n ? "has" : ""}>
          <span className="jn">{n}</span><b>{label}</b><span className="small muted">{hint}</span>
          {i < steps.length - 1 && <span className="jarrow" aria-hidden="true">›</span>}
        </li>))}
    </ol>
  );
}

function Segmented({ value, onChange, options, label }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map(([k, l, n]) => <button key={k} aria-pressed={value === k} className={value === k ? "on" : ""} onClick={() => onChange(k)}>{l} <span className="segN">{n}</span></button>)}
    </div>
  );
}

function QueueList({ queue, names, fresh }) {
  const [f, setF] = useState("all");
  const crit = queue.filter(isCritical).length;
  const rows = queue.map((p, i) => ({ p, pos: i + 1 })).filter(({ p }) => f === "all" || (f === "critical" ? isCritical(p) : !isCritical(p)));
  return (
    <div>
      <div className="row secHead">
        <div><h3>Send queue <span className="muted">({plural(queue.length, "packet", "packets")} waiting)</span></h3>
          <p className="muted small">Listed in the order they will be sent. Critical packets always go to the front, then routine ones by age.</p></div>
        <Segmented label="Filter queue" value={f} onChange={setF} options={[["all", "All", queue.length], ["critical", "Critical", crit], ["routine", "Routine", queue.length - crit]]} />
      </div>
      {queue.length === 0 ? <p className="panel muted">The queue is empty. Everything has been sent.</p> :
        rows.length === 0 ? <p className="panel muted">No {f} packets in the queue.</p> :
        <ol className="plain qlist">
          {rows.map(({ p, pos }) => {
            const st = stageOf(p);
            return (
              <li key={p.id} className={`qrow ${p.priority} ${fresh[p.id] ? "fresh" : ""}`}>
                <span className="qpos" aria-label={`Position ${pos}`}>{pos}</span>
                <div className="qmain">
                  <div className="qline">
                    <span className="tag">{isCritical(p) ? "■ Critical" : "● Routine"}</span><b>{p.id}</b>
                    {pos === 1 && <span className="tag first">Sends first</span>}
                  </div>
                  <span className="small muted">From {sender(p.sender, names)}. Created {waited(p.created_at)}{waited(p.created_at) === "just now" ? "" : " ago"}.</span>
                </div>
                <div className="qstate"><b className={`st ${st}`}>{STAGE_TEXT[st]}</b><span className="small muted">{plural(p.attempts ?? 0, "attempt", "attempts")} so far</span></div>
              </li>);
          })}
        </ol>}
    </div>
  );
}

function DeliveredTable({ delivered, names }) {
  const [all, setAll] = useState(false), LIMIT = 6, rows = all ? delivered : delivered.slice(0, LIMIT);
  return (
    <div>
      <div className="row secHead"><div><h3>Delivered <span className="muted">({delivered.length})</span></h3>
        <p className="muted small">Packets Earth has confirmed. Newest first.</p></div></div>
      {delivered.length === 0 ? <p className="panel muted">Nothing has been confirmed by Earth yet.</p> : <>
        <table className="grid-table dlist"><thead><tr><th>Packet</th><th>Priority</th><th>From</th><th>Created</th><th>Attempts</th></tr></thead>
          <tbody>{rows.map((p) => (
            <tr key={p.id}><td data-l="Packet"><b>{p.id}</b></td><td data-l="Priority">{isCritical(p) ? "■ Critical" : "● Routine"}</td>
              <td data-l="From">{sender(p.sender, names)}</td><td data-l="Created">{clock(p.created_at)} <span className="muted small">({waited(p.created_at)}{waited(p.created_at) === "just now" ? "" : " ago"})</span></td>
              <td data-l="Attempts">{p.attempts}</td></tr>))}</tbody></table>
        {delivered.length > LIMIT && <button onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${delivered.length}`}</button>}</>}
    </div>
  );
}

const TERMS = [
  ["Light-time delay", "Radio travels at the speed of light. To Mars that is up to about 22 minutes one way, so a confirmation can take up to about 44 minutes to come back."],
  ["Blackout", "When the Sun or a planet blocks the line of sight to Earth, no data can be sent at all. Packets stay on board and wait."],
  ["Store and forward", "Every packet is saved on board first. It is sent when the link allows and is only deleted after Earth confirms it, so nothing is lost."],
  ["Priority", "A Critical packet jumps ahead of every routine packet the moment the link reopens. Routine packets follow in the order they were made."],
  ["Confirmation (ACK)", "Earth sends back a short receipt for each packet. Until it arrives the packet is kept and may be retried."],
  ["Duplicates", "A retry can make Earth receive the same packet twice. The second copy is recognised by its ID and dropped."],
];

/* ---------- page ---------- */
export default function Comms() {
  const sw = useSpaceWeather(), link = usePolling(api.getLink, 3000), q = usePolling(api.getQueue, 3000), crew = usePolling(api.getCrew, 60000);
  const seen = useRef(null), [fresh, setFresh] = useState({}), [msg, setMsg] = useState("");
  useEffect(() => {
    if (!q.data) return;
    const ids = q.data.queue.map((p) => p.id);
    if (seen.current) {
      const news = q.data.queue.filter((p) => !seen.current.includes(p.id) && isCritical(p));
      if (news.length) {
        const n = q.data.queue.filter((p) => !isCritical(p)).length;
        setFresh(Object.fromEntries(news.map((p) => [p.id, true])));
        setMsg(`New critical packet ${news[0].id} was placed ahead of ${plural(n, "routine packet", "routine packets")}.`);
        setTimeout(() => setFresh({}), 4000);
      }
    }
    seen.current = ids;
  }, [q.data]);
  if ((q.loading && !q.data) || (link.loading && !link.data)) return <Spinner />;
  if (q.error && !q.data) return <ErrorState message={q.error} onRetry={q.reload} />;

  const L = link.data || { state: "unknown" }, { queue, delivered, dropped_duplicates: dups = 0 } = q.data;
  const names = Object.fromEntries((crew.data || []).map((c) => [c.id, c.name]));
  const crit = queue.filter(isCritical).length, oneWay = L.one_way_min ?? 0;
  const gate = L.state === "blackout" ? (L.blackout_ends_in_min ?? 0) : 0, firstConfirm = gate + oneWay * 2;
  const linkWord = { blackout: "Blackout", delayed: "Delayed", up: "Up" }[L.state] || "Unknown";

  return (
    <section className="comms">
      <h2>Communications</h2>
      <p className="muted">The link to Earth and the packets waiting to cross it. Refreshes every 3 seconds.</p>

      <div className={`panel linkHero ${L.state}`}>
        <div className="row"><LinkChip link={link.data} /><span className="muted small">{L.delay_source ? `Delay measured by ${L.delay_source}` : "Default Mars delay"}</span></div>
        <p className="heroLine">{summarize(L, queue)}</p>
        <ul className="plain cstats">
          <Stat label="Link" value={linkWord} tone={L.state} sub={L.state === "blackout" ? `Reopens in ${mins(gate)}` : "Open now"} />
          <Stat label="Signal delay" value={mins(oneWay)} sub={`one way, ${mins(oneWay * 2)} round trip`} />
          <Stat label="Waiting to send" value={queue.length} tone={crit ? "critical" : ""} sub={queue.length ? `${crit} critical, ${queue.length - crit} routine` : "All clear"} />
          <Stat label="Earliest confirmation" value={mins(firstConfirm)} sub={crit ? "for the first critical packet" : "if a packet were sent now"} />
        </ul>
        <Timeline L={L} />
      </div>

      {L.blackout_source && <p className="notice">{L.blackout_source}.</p>}
      <div role="status" aria-live="polite" className={msg ? "notice good" : ""}>{msg}</div>

      <h3>Where packets are</h3>
      <Journey queue={queue} delivered={delivered} />

      <QueueList queue={queue} names={names} fresh={fresh} />
      <DeliveredTable delivered={delivered} names={names} />

      <div className="panel dupBox">
        <div className="dupN" aria-hidden="true">{dups}</div>
        <div><h3>Duplicates dropped</h3>
          <p className="muted small">{dups === 0 ? "No duplicate copies have arrived." : `${plural(dups, "duplicate copy was", "duplicate copies were")} recognised by packet ID and discarded, so no reading is counted twice.`}</p></div>
      </div>

      <h3>Conditions affecting the link</h3>
      <SpaceWeatherPanel sw={sw.data} />

      <details className="panel help">
        <summary>How this works</summary>
        <dl>{TERMS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
      </details>
    </section>
  );
}
