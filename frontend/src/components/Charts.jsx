import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const tip = { background: "var(--raised)", border: "1px solid var(--line)", borderRadius: 12, color: "var(--ink)" };
const axis = { stroke: "var(--grid)", tick: { fill: "var(--muted)", fontSize: 12 }, tickLine: false };

/** Last 72 h (solid), 48 h forecast (dashed), shaded band = this astronaut's normal range. */
export function BaselineChart({ data, vital }) {
  return (
    <div className="chart"><ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={data}>
        <CartesianGrid stroke="var(--grid)" strokeOpacity={0.5} vertical={false} /><XAxis dataKey="h" {...axis} tickFormatter={(h) => `${h}h`} /><YAxis {...axis} domain={["auto", "auto"]} width={38} />
        <Tooltip contentStyle={tip} />
        <Area dataKey={`${vital}_band`} stroke="none" fill="var(--accent)" fillOpacity={0.2} name="Normal range" isAnimationActive={false} />
        <Line dataKey={vital} stroke="var(--measure)" strokeWidth={2.5} dot={false} name="Measured" isAnimationActive={false} />
        <Line dataKey={`${vital}_f`} stroke="var(--warn)" strokeWidth={2.5} strokeDasharray="6 5" dot={false} name="Forecast" isAnimationActive={false} />
        <ReferenceLine x={0} stroke="var(--muted)" strokeDasharray="2 3" label={{ value: "now", fill: "var(--muted)", position: "top" }} />
      </ComposedChart>
    </ResponsiveContainer></div>
  );
}
export function ForecastChart({ points }) {
  const data = points.map((p) => ({ ...p, band: [p.lo, p.hi] }));
  return (
    <div className="chart"><ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={data}>
        <CartesianGrid stroke="var(--grid)" strokeOpacity={0.5} vertical={false} /><XAxis dataKey="h" {...axis} tickFormatter={(h) => `+${h}h`} /><YAxis {...axis} domain={[0, 100]} width={38} unit="%" />
        <Tooltip contentStyle={tip} />
        <Area dataKey="band" stroke="none" fill="var(--warn)" fillOpacity={0.2} name="Uncertainty" isAnimationActive={false} />
        <Line dataKey="risk" stroke="var(--warn)" strokeWidth={2.5} dot={false} name="Risk %" isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer></div>
  );
}

/** Last 24 hours of one cabin reading. Shaded band = the normal range for this cabin. */
export function CabinChart({ data, metric, range, label }) {
  const rows = data.map((p) => ({ ...p, band: range }));
  return (
    <div className="chart cabinChart" role="img" aria-label={`${label}, last 24 hours`}><ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={rows}>
        <CartesianGrid stroke="var(--grid)" strokeOpacity={0.5} vertical={false} /><XAxis dataKey="h" {...axis} tickFormatter={(h) => (h === 0 ? "now" : `${h}h`)} interval={3} /><YAxis {...axis} domain={["auto", "auto"]} width={46} />
        <Tooltip contentStyle={tip} />
        <Area dataKey="band" stroke="none" fill="var(--accent)" fillOpacity={0.18} name="Normal range" isAnimationActive={false} />
        <Line dataKey={metric} stroke="var(--measure)" strokeWidth={2.5} dot={false} name={label} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer></div>
  );
}
