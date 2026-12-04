import { STATUS } from "../lib/format.js";

/** Status always shows an icon shape and a text label, never colour alone. */
export const StatusBadge = ({ status }) => (
  <span className={`status ${status}`}><i aria-hidden="true" />{STATUS[status].label}</span>
);
export const Spinner = () => <p className="muted" role="status">Loading…</p>;
export const EmptyState = ({ title, children }) => <div className="panel"><b>{title}</b><p className="muted">{children}</p></div>;
export const ErrorState = ({ message, onRetry }) => (
  <div className="panel errbox" role="alert"><b>Something went wrong</b><p>{message}</p>{onRetry && <button onClick={onRetry}>Try again</button>}</div>
);
export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map(([k, l]) => <button key={k} role="tab" aria-selected={value === k} className={value === k ? "on" : ""} onClick={() => onChange(k)}>{l}</button>)}
    </div>
  );
}
export function Sparkline({ data = [], label }) {
  if (data.length < 2) return null;
  const min = Math.min(...data), max = Math.max(...data), r = max - min || 1;
  const xy = data.map((v, i) => [(i / (data.length - 1)) * 100, 26 - ((v - min) / r) * 22]), pts = xy.map(([x, y]) => `${x},${y}`).join(" "), [lx, ly] = xy[xy.length - 1];
  return (
    <svg className="spark" viewBox="0 0 100 30" role="img" aria-label={label} preserveAspectRatio="none">
      <polygon points={`0,30 ${pts} 100,30`} fill="currentColor" fillOpacity="0.14" />
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
      <circle cx={lx} cy={ly} r="2.6" fill="currentColor" />
    </svg>
  );
}
