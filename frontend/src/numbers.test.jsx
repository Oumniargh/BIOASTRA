import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import App from "./App.jsx";
import { AuthProvider } from "./lib/auth.jsx";
import * as M from "./lib/mock.js";
import { arc, assess, summarize } from "./components/Numbers.jsx";

beforeEach(() => { M.reset(); vi.restoreAllMocks(); });

test("assess places the marker and says how far outside the usual range a value is", () => {
  const high = assess("hr", 74, [58, 68], "bpm"), low = assess("hrv", 31, [48, 64], "ms"), ok = assess("spo2", 97, [96, 99], "%");
  expect(high).toMatchObject({ state: "high", gap: 6 }); expect(high.detail).toBe("6 bpm above the top of your usual range.");
  expect(low).toMatchObject({ state: "low", gap: 17 }); expect(low.detail).toBe("17 ms below the bottom of your usual range.");
  expect(ok.state).toBe("ok"); expect(ok.pos).toBeGreaterThan(33.3); expect(ok.pos).toBeLessThan(66.7);
  expect(assess("x", 1000, [10, 20]).pos).toBe(98);           // far off the scale: marker stays on the bar
  expect(assess("x", null, [10, 20]).state).toBe("none");
});
test("summary counts what is usual and lists what is not", () => {
  const s = summarize([assess("a", 5, [1, 10]), assess("b", 50, [1, 10]), assess("c", 0, [1, 10]), assess("d", null, [1, 10])]);
  expect(s).toMatchObject({ total: 3, usual: 1 }); expect(s.off.map((i) => i.key)).toEqual(["b", "c"]);
});
test("arc() draws a circle segment, flagging arcs longer than half a circle", () => {
  expect(arc(44, 0, 90)).toBe("M104.00 60.00 A44 44 0 0 1 60.00 104.00");
  expect(arc(44, 135, 405)).toMatch(/ A44 44 0 1 1 /);
});
test("My day shows a card per number instead of a table", async () => {
  sessionStorage.clear(); sessionStorage.setItem("ba_user", JSON.stringify({ username: "ast02", name: "Dr. Karim H.", role: "astronaut", astronaut_id: "AST-02" }));
  render(<MemoryRouter initialEntries={["/me"]}><AuthProvider><App /></AuthProvider></MemoryRouter>);
  expect(await screen.findByText(/numbers are in your usual range/)).toHaveTextContent(/of 8 numbers are in your usual range/);
  expect(document.querySelectorAll(".numCard").length).toBe(8);
  expect(document.querySelector("table")).toBeNull();
  const hr = screen.getByText("Heart rate", { selector: ".numLabel" }).closest(".numCard");
  expect(hr).toHaveTextContent("Higher than usual"); expect(hr).toHaveTextContent(/above the top of your usual range/);
  expect(within(hr).getByRole("img", { name: /usual range is 58 to 68/ })).toBeInTheDocument();
  expect(hr.querySelector("svg.dial")).not.toBeNull();       // a circular dial, not a bar
  expect(document.querySelectorAll("svg.dial").length).toBe(8);
  expect(document.querySelector("svg.donut")).toHaveAccessibleName(/of 8 numbers are in your usual range/);
  expect(document.querySelectorAll(".dSeg").length).toBe(8);
  expect(hr.querySelector("svg.spark")).not.toBeNull();       // heart rate has a 72 h trend
});
