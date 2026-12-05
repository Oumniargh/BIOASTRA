import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import App from "./App.jsx";
import { AuthProvider } from "./lib/auth.jsx";
import * as M from "./lib/mock.js";
import { stageOf, summarize } from "./pages/Comms.jsx";

const show = () => { sessionStorage.clear(); sessionStorage.setItem("ba_user", JSON.stringify({ username: "a", name: "Admin", role: "admin" }));
  return render(<MemoryRouter initialEntries={["/comms"]}><AuthProvider><App /></AuthProvider></MemoryRouter>); };
beforeEach(() => { M.reset(); vi.restoreAllMocks(); });

test("packet states from the mock and the backend map to four stages", () => {
  expect(stageOf({ status: "queued" })).toBe("waiting");
  expect(stageOf({ status: "resent" })).toBe("retrying");
  expect(stageOf({ status: "sent" })).toBe("sent");
  for (const s of ["acked", "delivered", "ACKNOWLEDGED"]) expect(stageOf({ status: s })).toBe("confirmed");
});
test("the summary sentence says what is happening in plain words", () => {
  const q = [{ priority: "critical" }, { priority: "routine" }, { priority: "routine" }];
  expect(summarize({ state: "blackout", blackout_ends_in_min: 95, one_way_min: 22 }, q)).toMatch(/blacked out for about 1 h 35 min.*3 packets are waiting, 1 of them critical.*Critical packets will go first/);
  expect(summarize({ state: "delayed", one_way_min: 10 }, [])).toMatch(/10 min to reach Earth.*20 min.*Nothing is waiting/);
  expect(summarize({ state: "up" }, [{ priority: "routine" }])).toMatch(/link is up.*1 packet is waiting\./i);
});
test("page lists the queue in send order, critical first, with names and a plain explanation", async () => {
  show();
  expect(await screen.findByRole("heading", { name: "Communications" })).toBeInTheDocument();
  const list = (await screen.findByText(/Send queue/)).closest("div").parentElement.parentElement.querySelector("ol.qlist");
  const rows = within(list).getAllByRole("listitem");
  expect(rows[0]).toHaveTextContent(/Critical/); expect(rows[0]).toHaveTextContent(/Sends first/); expect(rows[0]).toHaveTextContent(/Dr\. Karim H\. \(AST-02\)/);
  expect(rows[1]).toHaveTextContent(/Routine/);
  expect(screen.getAllByText(/Cabin sensors/, { selector: "span" }).length).toBe(2);
  expect(screen.getAllByText(/Retrying after a failed attempt/).length).toBe(1);
});
test("the filter narrows the queue but keeps the real send position", async () => {
  show(); await screen.findByText(/Send queue/);
  await userEvent.click(screen.getByRole("button", { name: /^Routine/ }));
  const first = document.querySelector("ol.qlist li");
  expect(first).toHaveTextContent(/Routine/); expect(first.querySelector(".qpos")).toHaveTextContent("2");
});
