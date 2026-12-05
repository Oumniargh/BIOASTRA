import { useState } from "react";
import { Link } from "react-router-dom";
import { rangeState, STATUS } from "../lib/format.js";
import { CabinChart } from "./Charts.jsx";
import { LinkChip } from "./Cards.jsx";
import { Sparkline, StatusBadge } from "./ui.jsx";

const C = 299792.458; // km per second
const STATE = { low: ["\u25BC", "Low"], ok: ["\u25CF", "Normal"], high: ["\u25B2", "High"] };
export const known = (v) => (v === null || v === undefined || v === "" ? "Not recorded" : v);

/** Left block of the dashboard: how far the ship is, how long a message takes, which mission day it is. */
export function MissionPanel({ link, mission }) {
  const oneWayS = link ? link.one_way_s ?? link.one_way_min * 60 : null;
  const km = oneWayS ? oneWayS * C : null;
  return (
    <div className="missionCol" aria-label="Mission">
      <div className="panel bigStat"><span className="muted">Distance from Earth</span>
        <b>{km ? <>{Math.round(km / 1e6)} <small>million km</small></> : "\u2014"}</b>
        <span className="small muted">{link?.delay_source ? `From live signal delay, ${link.delay_source}` : "From the default Mars signal delay"}</span></div>
      <div className="panel bigStat"><span className="muted">Signal delay</span>
        <b>{link ? <>{link.one_way_min} <small>min one way, {link.one_way_min * 2} round trip</small></> : "\u2014"}</b>
        <span><LinkChip link={link} /></span></div>
      <div className="panel bigStat"><span className="muted">Mission day</span>
        <b>{mission ? <>Day {mission.day}</> : "\u2014"}</b>
        <span className="small muted">Counted from the start of the telemetry log</span></div>
    </div>
  );
}

const CABIN = [["pressure_kpa", "Pressure", "kPa", 2], ["co2_ppm", "CO\u2082", "ppm", 0], ["temp_c", "Temperature", "\u00B0C", 1], ["radiation_usv_hr", "Radiation", "\u00B5Sv/h", 1]];
const LIGHT = { DAY_BLUE_ENRICHED: "Day, blue-enriched", NIGHT_RED_DIM: "Night, red dim" };

/** Right block: cabin environment. Click a reading to chart its last 24 hours. */
export function CabinPanel({ cabin }) {
  const [pick, setPick] = useState("co2_ppm");
  if (!cabin) return null;
  const sel = CABIN.find((c) => c[0] === pick);
  return (
    <div className="panel cabinPanel" aria-label="Cabin environment">
      <div className="row"><h3>Cabin environment</h3><span className="muted small">Last 24 hours. Shaded: normal range.</span></div>
      <CabinChart data={cabin.series} metric={pick} range={cabin.ranges[pick]} label={sel[1]} />
      <div className="cabinTiles">
        {CABIN.map(([k, label, unit, dp]) => {
          const v = cabin.now[k], st = rangeState(v, cabin.ranges[k]), [icon, word] = STATE[st];
          return <button key={k} className={`cabinTile ${st}`} aria-pressed={pick === k} onClick={() => setPick(k)}>
            <span className="muted">{label}</span><b>{v.toFixed(dp)} <small>{unit}</small></b><span className="small"><span aria-hidden="true">{icon}</span> {word}</span></button>;
        })}
        <div className="cabinTile static"><span className="muted">Lighting</span><b className="light">{LIGHT[cabin.now.lighting] || cabin.now.lighting}</b><span className="small muted">Cabin schedule</span></div>
      </div>
    </div>
  );
}

const MINI = [["hr", "Heart rate", "bpm"], ["hrv", "HRV", "ms"], ["temp", "Core temp", "\u00B0C"], ["sleep", "Sleep", "h"]];

/** One crew member: who, status, four key vitals each marked Normal / High / Low against their own range. */
export function CrewCard({ a, userName }) {
  return (
    <article className={`crewCard ${a.status}`} aria-label={`${a.name}, ${STATUS[a.status].label}`}>
      <header>
        <span className="avatar" aria-hidden="true">{a.id.slice(-2)}</span>
        <div className="who2"><span className="role">{a.role}</span><Link to={`/crew/${a.id}`}><b>{a.name}</b></Link><span className="sub">{a.id}</span></div>
        <StatusBadge status={a.status} />
      </header>
      <div className="minis">
        {MINI.map(([k, label, unit]) => {
          const range = a.baseline?.[k], st = range ? rangeState(a.vitals[k], range) : null, [icon, word] = st ? STATE[st] : ["", ""];
          return <div key={k} className={`mini ${st || ""}`}><span className="muted">{label}</span><b>{a.vitals[k]} <small>{unit}</small></b>{st && <span className="small"><span aria-hidden="true">{icon}</span> {word}</span>}</div>;
        })}
      </div>
      <div className="cardFoot"><span className="small muted">Drift score <b>{a.drift.toFixed(1)}</b></span><Sparkline data={a.trend} label={`HRV trend for ${a.name}`} /></div>
      {a.unacked_critical > 0 && <p className="small errText"><span aria-hidden="true">■</span> {a.unacked_critical} critical {a.unacked_critical === 1 ? "alert" : "alerts"} not acknowledged</p>}
      {a.attending && <p className="sub handledBy">{a.attending.name === userName ? "You are handling" : `Handled by ${a.attending.name}`}, {a.attending.open_actions} open</p>}
      <Link className="btn openFile" to={`/crew/${a.id}`}>Open file</Link>
    </article>
  );
}
