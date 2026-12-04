import { expect, test, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { flareClass, getSpaceWeather, interpret, parseDsn, parseScales, parseXray, resetSpaceWeatherCache } from "./lib/spaceweather.js";
import * as api from "./lib/api.js";
import * as M from "./lib/mock.js";
import { SpaceWeatherPanel } from "./components/SpaceWeather.jsx";

const SCALES = { 0: { DateStamp: "2026-12-04", TimeStamp: "08:12:00", R: { Scale: "0", Text: "none" }, S: { Scale: "0", Text: "none" }, G: { Scale: "0", Text: "none" } } };
const XRAY = [
  { time_tag: "2026-12-04T00:47:00Z", flux: 5e-7, energy: "0.1-0.8nm" }, { time_tag: "2026-12-04T00:48:00Z", flux: 5.5e-7, energy: "0.1-0.8nm" },
  { time_tag: "2026-12-04T00:48:00Z", flux: 1e-9, energy: "0.05-0.4nm" }, { time_tag: "2026-12-04T00:10:00Z", flux: 2.3e-5, energy: "0.1-0.8nm" }];
const DSN = `<dsn><station name="gdscc"><dish name="DSS14"><target name="DSN" id="99" rtlt="-1"/><target name="MRO" id="74" rtlt="1320"/><target name="VGR1" id="31" rtlt="140000"/></dish></station></dsn>`;
const ok = (b, text) => Promise.resolve({ ok: true, json: () => Promise.resolve(b), text: () => Promise.resolve(text) });
beforeEach(() => { resetSpaceWeatherCache(); localStorage.clear(); M.reset(); });

test("parsers read the real feed shapes", () => {
  expect(parseScales(SCALES)).toMatchObject({ R: 0, S: 0, G: 0 });
  expect(flareClass(2.3e-5)).toBe("M2.3"); expect(flareClass(1e-4)).toBe("X1.0");
  const x = parseXray(XRAY); expect(x.class).toBe("B5.5"); expect(x.peak_class).toBe("M2.3"); // 0.05-0.4 nm ignored
  expect(parseDsn(DSN)).toEqual({ target: "MRO", rtlt_s: 1320, one_way_min: 11 }); // placeholder -1 and Voyager skipped
  expect(() => parseScales({})).toThrow();
});
test("R3 means blackout, S1 means storm", () => {
  expect(interpret({ scales: { value: { R: 3, S: 0, G: 0 } } })).toMatchObject({ blackout: true, storm: false });
  expect(interpret({ scales: { value: { R: 0, S: 2, G: 0 } } })).toMatchObject({ blackout: false, storm: true });
  expect(interpret({ scales: { value: null } })).toMatchObject({ blackout: false, storm: false });
});
test("live data, then cached when the network drops, offline when never loaded", async () => {
  expect((await getSpaceWeather(true)).scales.status).toBe("offline");
  vi.stubGlobal("fetch", (u) => ok(u.includes("scales") ? SCALES : u.includes("xrays") ? XRAY : null, DSN));
  const live = await getSpaceWeather(true); expect(live.scales.status).toBe("live"); expect(live.dsn.value.target).toBe("MRO");
  vi.stubGlobal("fetch", () => Promise.reject(new Error("down")));
  const cached = await getSpaceWeather(true); expect(cached.scales.status).toBe("cached"); expect(cached.scales.value.R).toBe(0);
});
test("a strong flare puts the link in blackout and the DSN sets the delay", async () => {
  vi.stubGlobal("fetch", (u) => ok(u.includes("scales") ? { 0: { ...SCALES[0], R: { Scale: "3" } } } : u.includes("xrays") ? XRAY : null, DSN));
  await getSpaceWeather(true); M.reset();
  const L = await api.getLink();
  expect(L.state).toBe("blackout"); expect(L.one_way_min).toBe(11); expect(L.blackout_source).toMatch(/R3/);
});
test("panel shows levels with text, not colour alone", async () => {
  vi.stubGlobal("fetch", (u) => ok(u.includes("scales") ? { 0: { ...SCALES[0], S: { Scale: "2" } } } : u.includes("xrays") ? XRAY : null, DSN));
  const sw = await getSpaceWeather(true);
  render(<MemoryRouter><SpaceWeatherPanel sw={sw} /></MemoryRouter>);
  expect(screen.getByText(/S2/)).toBeInTheDocument(); expect(screen.getByText(/Earth to Mars signal/)).toHaveTextContent("11 min");
});
