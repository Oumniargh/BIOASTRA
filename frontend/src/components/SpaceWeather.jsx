import * as api from "../lib/api.js";
import { interpret } from "../lib/spaceweather.js";
import { usePolling } from "../hooks/usePolling.js";
import { ago } from "../lib/format.js";

const mark = (n) => (n >= 3 ? "■" : n >= 1 ? "▲" : "●");
const word = (n) => (n >= 3 ? "Severe" : n >= 1 ? "Active" : "Quiet");
const SRC = { live: "Live", cached: "Last saved value (no connection)", offline: "Not available yet" };
const when = (p) => (p.fetched_at ? ago(p.fetched_at) : "");

export const useSpaceWeather = () => usePolling(() => api.getSpaceWeather(), 60000);

/** Small chip for the top bar. */
export function SpaceChip({ sw }) {
  const i = interpret(sw);
  if (!sw || i.r === null) return <span className="chip">Space weather unavailable</span>;
  const lvl = Math.max(i.s, i.r >= 3 ? i.r : 0);
  const text = i.s >= 1 ? `${mark(i.s)} Radiation storm S${i.s}` : i.r >= 3 ? `${mark(i.r)} Radio blackout R${i.r}` : "● Space weather calm";
  return <span className={`chip ${lvl >= 3 ? "blackout" : lvl >= 1 ? "delayed" : ""}`} aria-live="polite">{text}</span>;
}

/** Shown on an astronaut's page when NOAA reports a radiation storm. */
export function StormNote({ sw }) {
  const i = interpret(sw);
  if (!i.storm) return null;
  return <p className="notice" role="status"><b>NOAA reports a solar radiation storm (S{i.s}).</b> The radiation shelter action is the one to consider. It needs shelter liner kits in stock.</p>;
}

export function SpaceWeatherPanel({ sw }) {
  if (!sw) return null;
  const { scales, xray, dsn } = sw, s = scales.value, x = xray.value, d = dsn.value;
  const tile = (label, n, hint) => <li className={`sw ${n >= 3 ? "crit" : n >= 1 ? "warn" : ""}`}><span className="muted">{label}</span><b><span aria-hidden="true">{mark(n)}</span> {hint}{n >= 1 ? ` (${n})` : ""}</b><span className="small">{word(n)}</span></li>;
  return (
    <div className="panel sw-panel">
      <div className="row"><h3>Space weather</h3><span className="muted small">NOAA SWPC and NASA DSN. {SRC[scales.status]}{scales.status !== "offline" ? `, ${when(scales)}` : ""}</span></div>
      {s ? <ul className="plain sw-grid">
        {tile("Radio blackout", s.R, `R${s.R}`)}{tile("Radiation storm", s.S, `S${s.S}`)}{tile("Geomagnetic", s.G, `G${s.G}`)}
      </ul> : <p className="muted">NOAA scales are not available. Connect once and the last values are kept for offline use.</p>}
      <p className="small">{x ? <>Solar flare now: <b>{x.class}</b>, strongest in the last hour: <b>{x.peak_class}</b>. {SRC[xray.status]}.</> : "Solar flare level not available."}{" "}
        {d ? <>Earth to Mars signal: <b>{d.one_way_min} min</b> one way, from {d.target} on the Deep Space Network. {SRC[dsn.status]}.</> : "Live Mars delay not available, using the default."}</p>
      <p className="muted small">Radio blackout R3 or higher puts the link in blackout. Radiation storm S1 or higher shows a shelter note on each astronaut.</p>
    </div>
  );
}
