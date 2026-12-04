// Small inline icon set (no extra dependency, works offline). Decorative: always hidden from screen readers.
const P = {
  crew: <><circle cx="9" cy="8" r="3.2" /><path d="M3 19c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5" /><path d="M16 5.2a3 3 0 0 1 0 5.6M18 14c2 .6 3.2 2.4 3.2 5" /></>,
  comms: <><circle cx="12" cy="12" r="1.8" /><path d="M7.8 7.8a6 6 0 0 0 0 8.4M16.2 7.8a6 6 0 0 1 0 8.4M4.9 4.9a10 10 0 0 0 0 14.2M19.1 4.9a10 10 0 0 1 0 14.2" /></>,
  supplies: <><path d="M3.5 7.5 12 3l8.5 4.5v9L12 21l-8.5-4.5z" /><path d="M3.5 7.5 12 12l8.5-4.5M12 12v9" /></>,
  scenario: <><path d="M9 3h6M10 3v6.2L4.6 18a2 2 0 0 0 1.7 3h11.4a2 2 0 0 0 1.7-3L14 9.2V3" /><path d="M7.5 15h9" /></>,
  accounts: <><circle cx="8" cy="12" r="3.5" /><path d="M11.5 12H21M17 12v3M20 12v2" /></>,
  me: <><path d="M12 21s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 8.2a4.3 4.3 0 0 1 7.5 2.6C19.5 16.4 12 21 12 21z" /><path d="M5 12.5h3l1.5-2.5 2.5 5 1.8-3H19" /></>,
  moon: <path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z" />,
};
export const Icon = ({ name }) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{P[name]}</svg>
);

export const Logo = () => (
  <svg viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <circle cx="20" cy="20" r="16.5" /><path d="M5 21h8l3-7 5 13 3.5-8H35" /><circle cx="31.5" cy="8.5" r="1.8" fill="currentColor" stroke="none" />
  </svg>
);

export const Orbits = () => (
  <svg className="orbits" viewBox="0 0 560 560" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
    <circle cx="280" cy="280" r="90" /><circle cx="280" cy="280" r="170" /><circle cx="280" cy="280" r="250" />
    <ellipse cx="280" cy="280" rx="250" ry="90" transform="rotate(-28 280 280)" />
    <circle cx="436" cy="190" r="7" fill="var(--accent)" stroke="none" /><circle cx="160" cy="440" r="4" fill="var(--muted)" stroke="none" />
  </svg>
);
