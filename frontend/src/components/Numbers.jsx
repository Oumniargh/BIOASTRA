import { VITALS, rangeState } from "../lib/format.js";
import { Sparkline } from "./ui.jsx";

/** What each number means, in words an astronaut does not need a medical degree for. */
const INFO = {
  hr: "How fast your heart beats at rest.",
  hrv: "How much the time between heartbeats varies. Lower can mean stress or tiredness.",
  spo2: "How much oxygen your blood is carrying.",
  temp: "Your body temperature.",
  sys: "Blood pressure while your heart pushes. The top number.",
  dia: "Blood pressure while your heart rests. The bottom number.",
  sleep: "Hours you slept in the last 24 hours.",
  dose: "Radiation your body took in today.",
};
const STATE = { low: ["▼", "Lower than usual"], ok: ["●", "In your usual range"], high: ["▲", "Higher than usual"], none: ["○", "No reading"] };
const TREND = ["hr", "hrv", "sleep"];                       // the series the backend sends
const num = (x) => Number(Number(x).toFixed(2));

/** Everything one dial needs, from a value and the astronaut's own [low, high] range. Pure, so it is easy to test. */
export function assess(key, value, range, unit = "") {
  if (value == null || !Array.isArray(range) || range.length < 2) return { key, state: "none" };
  const [lo, hi] = range, span = hi - lo || 1, state = rangeState(value, range);
  const pos = Math.max(2, Math.min(98, ((value - (lo - span)) / (span * 3)) * 100));   // middle third of the dial = usual range
  const gap = state === "high" ? num(value - hi) : state === "low" ? num(lo - value) : 0;
  const u = unit ? ` ${unit}` : "";
  const detail = state === "ok" ? "Right where it normally is for you."
    : state === "high" ? `${gap}${u} above the top of your usual range.` : `${gap}${u} below the bottom of your usual range.`;
  return { key, state, pos, gap, detail, lo, hi, offScale: value < lo - span || value > hi + span };
}

/** One count for the summary: how many are usual, and which are not. */
export function summarize(items) {
  const known = items.filter((i) => i.state !== "none"), off = known.filter((i) => i.state !== "ok");
  return { total: known.length, usual: known.length - off.length, off };
}

/* ---------- circle geometry ---------- */
const point = (r, deg, c = 60) => [c + r * Math.cos((deg * Math.PI) / 180), c + r * Math.sin((deg * Math.PI) / 180)];
/** SVG path for an arc of a circle centred at (60,60) from angle a0 to a1 (degrees, clockwise, 0 = 3 o'clock). */
export function arc(r, a0, a1) {
  const [x0, y0] = point(r, a0), [x1, y1] = point(r, a1);
  return `M${x0.toFixed(2)} ${y0.toFixed(2)} A${r} ${r} 0 ${a1 - a0 > 180 ? 1 : 0} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
}
const START = 135, SWEEP = 270;                              // a 270 degree dial that opens at the bottom
const angleAt = (fraction) => START + SWEEP * fraction;

/** Circular dial: grey ring = the whole scale, green arc = this astronaut's usual range, dot = now. */
function Dial({ label, value, unit, a }) {
  const f = a.pos / 100, [mx, my] = point(44, angleAt(f)), off = a.state !== "ok";
  return (
    <svg className={`dial ${a.state}`} viewBox="0 0 120 120" role="img"
      aria-label={`${label} ${value} ${unit}. Your usual range is ${a.lo} to ${a.hi}. ${STATE[a.state][1]}.`}>
      <path className="dTrack" d={arc(44, angleAt(0), angleAt(1))} />
      <path className="dZone" d={arc(44, angleAt(1 / 3), angleAt(2 / 3))} />
      <path className="dProgress" d={arc(54, angleAt(0), angleAt(f))} />
      <circle className={`dDot ${off ? "off" : ""}`} cx={mx} cy={my} r="8" />
      <text className="dValue" x="60" y="64" textAnchor="middle">{value}</text>
      <text className="dUnit" x="60" y="80" textAnchor="middle">{unit}</text>
      <text className="dRange" x="60" y="109" textAnchor="middle">Usual {a.lo} to {a.hi}</text>
    </svg>
  );
}

/** Donut with one segment per number: green = usual, amber = outside the usual range. */
function Donut({ items, usual, total }) {
  const n = items.length, seg = 360 / n, gap = n > 1 ? 6 : 0;
  return (
    <svg className="donut" viewBox="0 0 120 120" role="img" aria-label={`${usual} of ${total} numbers are in your usual range`}>
      {items.map((a, i) => <path key={a.key} className={`dSeg ${a.state === "ok" ? "ok" : a.state === "none" ? "none" : "off"}`}
        d={arc(46, -90 + i * seg + gap / 2, -90 + (i + 1) * seg - gap / 2)} />)}
      <text className="dBig" x="60" y="65" textAnchor="middle">{usual}/{total}</text>
      <text className="dSmall" x="60" y="82" textAnchor="middle">in usual range</text>
    </svg>
  );
}

function trendOf(series, key) {
  if (!TREND.includes(key) || !Array.isArray(series)) return [];
  const past = series.filter((p) => p.h === undefined || p.h <= 0).map((p) => p[key]).filter((v) => typeof v === "number");
  return past.slice(-36);
}

function NumberCard({ label, unit, value, info, a, trend }) {
  const [icon, word] = STATE[a.state];
  if (a.state === "none") return <div className="panel numCard"><b className="numLabel">{label}</b><p className="muted">No reading yet.</p></div>;
  return (
    <div className={`panel numCard ${a.state}`}>
      <div className="row numTop"><b className="numLabel">{label}</b><span className={`numState ${a.state}`}><span aria-hidden="true">{icon}</span> {word}</span></div>
      <Dial label={label} value={value} unit={unit} a={a} />
      <p className="numDetail">{a.detail}</p>
      {trend.length > 1 && <div className="numTrend"><Sparkline data={trend} label={`${label}, last 72 hours`} /><span className="small muted">Last 72 h</span></div>}
      <p className="small muted numInfo">{info}</p>
    </div>
  );
}

export default function Numbers({ vitals, baseline, series }) {
  const items = VITALS.map(([k, , u]) => assess(k, vitals[k], baseline?.[k], u)), s = summarize(items);
  const names = Object.fromEntries(VITALS.map(([k, l]) => [k, l]));
  return (
    <div className="numbers">
      <div className="panel numSummary">
        <Donut items={items} usual={s.usual} total={s.total} />
        <div className="numSummaryBody">
          <p className="numSummaryText">
            {s.off.length === 0 ? <b>All {s.total} of your numbers are in your usual range.</b> : <><b>{s.usual} of {s.total} numbers are in your usual range.</b>{" "}
              {s.off.length} {s.off.length === 1 ? "is" : "are"} outside it.</>}
          </p>
          <ul className="plain nchips">{items.map((a) => <li key={a.key} className={`nchip ${a.state}`}><span aria-hidden="true">{STATE[a.state][0]}</span> {names[a.key]}
            {a.state !== "ok" && a.state !== "none" && <span className="sr-only"> ({a.state === "high" ? "higher" : "lower"} than usual)</span>}</li>)}</ul>
          <p className="small muted">Each dial is one number. The green arc is your own usual range and the dot shows where you are now. The thin line around the dial fills up to the dot.</p>
        </div>
      </div>
      <div className="numGrid">
        {VITALS.map(([k, l, u], i) => <NumberCard key={k} label={l} unit={u} value={vitals[k]} info={INFO[k]} a={items[i]} trend={trendOf(series, k)} />)}
      </div>
    </div>
  );
}
