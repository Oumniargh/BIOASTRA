// Live space weather from NOAA SWPC and NASA DSN. Every piece is cached in localStorage so the app still
// shows the last good value when the network is down (status "cached"), or "offline" if it never had one.
const SWPC = "https://services.swpc.noaa.gov";
const URLS = {
  scales: `${SWPC}/products/noaa-scales.json`,
  xray: `${SWPC}/json/goes/primary/xrays-6-hour.json`,
  dsn: ["https://eyes.nasa.gov/dsn/data/dsn.xml", "/dsn/data/dsn.xml"], // second entry = dev-server proxy, used if the direct call is blocked
};
const MARS = new Set(["MRO", "MVN", "MAVEN", "MSL", "M20", "ODY", "TGO", "MEX", "EMM", "HOPE", "MOM", "TIANWEN1", "ZHURONG", "MSAM"]);
const KEY = "ba_sw", TTL = 60_000;

/** NOAA scales.json -> { R, S, G } as numbers 0-5. */
export function parseScales(j) {
  const c = j?.["0"];
  if (!c || c.R == null || c.S == null || c.G == null) throw new Error("Unexpected NOAA scales format.");
  return { R: Number(c.R.Scale), S: Number(c.S.Scale), G: Number(c.G.Scale), at: [c.DateStamp, c.TimeStamp].filter(Boolean).join(" ") };
}
/** "M2.3", "X1.0" ... from a flux in W/m2. */
export function flareClass(f) {
  if (!(f > 0)) return null;
  for (const [t, l] of [[1e-4, "X"], [1e-5, "M"], [1e-6, "C"], [1e-7, "B"]]) if (f >= t) return `${l}${(f / t).toFixed(1)}`;
  return `A${(f / 1e-8).toFixed(1)}`;
}
/** GOES x-ray records -> latest 0.1-0.8 nm flux and the peak of the last hour. The 0.05-0.4 nm band is skipped. */
export function parseXray(rows) {
  const r = (rows || []).filter((x) => x.energy === "0.1-0.8nm" && x.flux > 0).sort((a, b) => a.time_tag.localeCompare(b.time_tag));
  if (!r.length) throw new Error("No x-ray data.");
  const last = r[r.length - 1], since = Date.parse(last.time_tag) - 3600_000;
  const peak = Math.max(...r.filter((x) => Date.parse(x.time_tag) >= since).map((x) => x.flux));
  return { flux: last.flux, class: flareClass(last.flux), peak_class: flareClass(peak), at: last.time_tag };
}
/** DSN Now XML -> nearest Mars spacecraft with a real light time. rtlt is round trip, in seconds. */
export function parseDsn(xml) {
  const doc = new DOMParser().parseFromString(xml, "application/xml");
  const t = [...doc.querySelectorAll("target")].map((n) => ({ name: (n.getAttribute("name") || "").toUpperCase(), rtlt: Number(n.getAttribute("rtlt")) }))
    .filter((x) => x.rtlt > 0 && MARS.has(x.name)).sort((a, b) => a.rtlt - b.rtlt);
  if (!t.length) throw new Error("No Mars spacecraft in DSN feed.");
  return { target: t[0].name, rtlt_s: t[0].rtlt, one_way_min: Math.max(1, Math.round(t[0].rtlt / 120)) };
}

const store = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
const save = (o) => { try { localStorage.setItem(KEY, JSON.stringify(o)); } catch { /* cache is optional */ } };
async function get(url, kind) {
  const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), 6000);
  try { const r = await fetch(url, { signal: ctl.signal }); if (!r.ok) throw new Error(`HTTP ${r.status}`); return kind === "json" ? r.json() : r.text(); } finally { clearTimeout(t); }
}
async function piece(name, load) {
  try { const value = await load(), fetched_at = Date.now(); save({ ...store(), [name]: { value, fetched_at } }); return { value, status: "live", fetched_at }; } // re-read the cache so parallel pieces don't overwrite each other
  catch { const c = store()[name]; return c ? { value: c.value, status: "cached", fetched_at: c.fetched_at } : { value: null, status: "offline", fetched_at: null }; }
}
const first = async (urls, kind, parse) => { let err; for (const u of urls) { try { return parse(await get(u, kind)); } catch (e) { err = e; } } throw err; };

let memo = null;
/** { scales, xray, dsn } each { value|null, status: live|cached|offline, fetched_at }. Shared for 60 s. */
export function getSpaceWeather(force = false) {
  if (!force && memo && Date.now() - memo.at < TTL) return memo.p;
  const p = Promise.all([
    piece("scales", () => first([URLS.scales], "json", parseScales)),
    piece("xray", () => first([URLS.xray], "json", parseXray)),
    piece("dsn", () => first(URLS.dsn, "text", parseDsn)),
  ]).then(([scales, xray, dsn]) => ({ scales, xray, dsn }));
  memo = { at: Date.now(), p }; return p;
}
export const resetSpaceWeatherCache = () => { memo = null; try { localStorage.removeItem(KEY); } catch { /* ignore */ } };

/** What the live data means for the app. Radio blackout from R3+ (strong), radiation storm from S1+. */
export function interpret(sw) {
  const s = sw?.scales?.value;
  return { blackout: !!s && s.R >= 3, storm: !!s && s.S >= 1, r: s?.R ?? null, s: s?.S ?? null, g: s?.G ?? null };
}
