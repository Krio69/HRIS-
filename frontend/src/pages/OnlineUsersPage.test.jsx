import { afterEach, describe, expect, it } from "vitest";
import { button, change, cleanup, click, render, settle, stubApi } from "../testUtils.jsx";
import OnlineUsersPage from "./OnlineUsersPage.jsx";

const row = {
  id: 4,
  name: "Asha Person",
  username: "asha@example.test",
  employee_id: 9,
  department: "Finance",
  designation: "Analyst",
  employee_type: "intern",
  is_online: true,
  checked_in_at: "2026-12-29T09:00:30+05:45",
  checked_out_at: null,
  duration_seconds: null,
};

function response(results) {
  return {
    summary: { online: 1, checked_out_today: 2 },
    departments: [{ id: 3, name: "Finance" }],
    count: results.length,
    page: 1,
    page_size: 25,
    results,
  };
}

describe("OnlineUsersPage", () => {
  afterEach(cleanup);

  it("lists online employees and sends the chosen view and filters", async () => {
    const mock = stubApi((path) => response(path.includes("status=online") ? [row] : []));
    const view = await render(<OnlineUsersPage />);
    await settle();
    for (const text of ["Asha Person", "asha@example.test", "ID 9", "Finance", "Analyst", "9:00:30"]) {
      expect(view.querySelector("tbody").textContent).toContain(text);
    }

    await click(button(view, "Recently checked out"));
    await settle();
    expect(view.textContent).toContain("No check-outs match these filters.");

    const [department, type] = view.querySelectorAll("select");
    await change(department, "3");
    await change(type, "intern");
    await change(view.querySelector('input[type="date"]'), "2026-12-29");
    await change(view.querySelector('input[type="search"]'), "asha");
    await settle(350);
    const query = new URLSearchParams(mock.mock.calls.at(-1)[0].split("?")[1]);
    expect(Object.fromEntries(query)).toEqual({
      status: "checked_out",
      page: "1",
      search: "asha",
      department: "3",
      employee_type: "intern",
      date: "2026-12-29",
    });
  });

  it("shows an access error without employee data", async () => {
    stubApi(() => ({ httpStatus: 403, body: { detail: "You do not have permission to perform this action." } }));
    const view = await render(<OnlineUsersPage />);
    await settle();
    expect(view.querySelector('[role="alert"]').textContent).toContain("permission");
    expect(view.querySelector("table")).toBeNull();
  });
});
