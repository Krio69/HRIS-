import { afterEach, describe, expect, it } from "vitest";
import { profileResponse } from "../testProfile.js";
import { button, change, cleanup, click, render, settle, stubApi } from "../testUtils.jsx";
import EmployeeProfilesPage from "./EmployeeProfilesPage.jsx";

const profile = {
  ...profileResponse,
  id: 7,
  name: "Asha Person",
  is_self: false,
  status: "submitted",
  status_label: "Submitted for Review",
  submitted_at: "2026-12-30T05:00:00Z",
  employment_options: {
    departments: [{ id: 1, name: "Audit" }], designations: [], employee_types: [["intern", "Intern"]],
    employment_statuses: [["probation", "Probation"], ["permanent", "Permanent"]],
  },
};
const row = { id: 7, name: "Asha Person", email: "asha@example.test", is_active: true, employee_id: "NRS-1", department: "Audit", designation: "", status: "submitted", status_label: "Submitted for Review", percent: 100 };
const all = { review: true, manageEmployment: true, superuser: false };

function serve(detail = profile) {
  return stubApi((path) => {
    if (path.includes("?")) return { results: [row], statuses: [["submitted", "Submitted for Review"]] };
    if (path.endsWith("/history/")) return [{ id: 1, created_at: "2026-12-30T05:00:00Z", actor: "Asha Person", action: "Submitted for review", changed_fields: ["PAN"] }];
    if (path.endsWith("/review/")) return { ...detail, status: "changes_requested", status_label: "Changes Requested", hr_note: "Fix" };
    return detail;
  });
}

async function openProfile(permissions = all) {
  const view = await render(<EmployeeProfilesPage permissions={permissions} />);
  await settle(300);
  await click(view.querySelector('[aria-label="Open Asha Person"]'));
  return view;
}

describe("EmployeeProfilesPage", () => {
  afterEach(cleanup);

  it("shows emergency details first, with numbers that can be called", async () => {
    serve({ ...profile, values: { ...profile.values, emergency_contacts: [{ name: "Sita", relation: "Mother", phone: "98-0000 0001" }, { name: "Ram", relation: "Father", phone: "9800000002" }], blood_group: "" } });
    const card = (await openProfile()).querySelector('[aria-label="In an emergency"]');
    expect(card.textContent).toContain("Sita (Mother)");
    expect(card.textContent).toContain("Ram (Father)");
    expect(card.querySelector('a[href="tel:9800000001"]').textContent).toBe("98-0000 0001");
    expect(card.textContent).toContain("Blood groupNot provided");
  });

  it("requires a message before asking for corrections", async () => {
    const mock = serve();
    const view = await openProfile();
    const before = mock.mock.calls.length;
    await click(button(view, "Request Corrections"));
    expect(mock.mock.calls.length).toBe(before);
    await change(view.querySelector("textarea"), "Fix the ward");
    await click(button(view, "Request Corrections"));
    expect(JSON.parse(mock.mock.calls.at(-1)[1].body)).toEqual({
      decision: "request_changes", note: "Fix the ward", submitted_at: profile.submitted_at,
    });
    expect(view.textContent).toContain("Changes Requested");
    expect(button(view, "Approve")).toBeUndefined();
  });

  it("updates employment information and shows history", async () => {
    const mock = serve();
    const view = await openProfile();
    await click(button(view, "Employee Overview"));
    await click(button(view, "Edit employment"));
    await change(view.querySelector('[name="employment_status"]'), "permanent");
    await click(button(view, "Save employment information"));
    expect(JSON.parse(mock.mock.calls.at(-1)[1].body)).toMatchObject({
      employee_id: "NRS-1", employment_status: "permanent", designation: null,
    });
    await click(button(view, "Change history"));
    expect(view.textContent).toContain("Submitted for review");
  });

  it.each([
    ["a view-only role", { review: false, manageEmployment: false }, profile],
    ["the reviewer's own profile", all, { ...profile, is_self: true }],
  ])("hides HR actions for %s", async (_name, permissions, detail) => {
    serve(detail);
    const view = await openProfile(permissions);
    expect(button(view, "Approve")).toBeUndefined();
    await click(button(view, "Employee Overview"));
    expect(button(view, "Edit employment")).toBeUndefined();
  });
});
