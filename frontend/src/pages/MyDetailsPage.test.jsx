import { afterEach, describe, expect, it, vi } from "vitest";
import { profileResponse as profile, startsWith } from "../testProfile.js";
import { button, change, cleanup, click, render, stubApi } from "../testUtils.jsx";
import MyDetailsPage from "./MyDetailsPage.jsx";

const missing = {
  percent: 50, completed: 1, required: 2,
  missing: [{ section: "contact", section_title: "Contact", field: "contact_number", label: "Mobile no." }],
};
const unsaved = { ...profile, saved: false, status: "not_started", completion: missing };
const bodyOf = (call) => JSON.parse(call[1].body);

describe("MyDetailsPage", () => {
  afterEach(cleanup);

  it("opens the form first, saves a draft, then shows the two sections", async () => {
    const mock = stubApi((path, { method }) => (method === "PUT" ? { ...profile, completion: missing } : unsaved));
    const onSaved = vi.fn();
    const view = await render(<MyDetailsPage onSaved={onSaved} />);
    expect(view.querySelector("form")).not.toBeNull();
    expect(button(view, "Back to My Details")).toBeUndefined();

    await change(view.querySelector("#profile-first_name"), "Nima");
    await click(button(view, "Save Draft"));
    expect(bodyOf(mock.mock.calls.at(-1)).first_name).toBe("Nima");
    expect(onSaved).toHaveBeenCalledWith({ first_name: "Asha", last_name: "Person" });
    expect(view.querySelector("form")).toBeNull();

    await click(startsWith(view, "Personal Details"));
    expect(view.textContent).toContain("BBS");
    expect(view.textContent).not.toContain("123456789");
    await click(startsWith(view, "Employee Overview"));
    for (const text of ["NRS-1", "Audit", "Probation", "asha@example.test", "123456789"]) {
      expect(view.textContent).toContain(text);
    }

    await click(startsWith(view, "Employee Overview"));
    await click(button(view, "Continue Completing Profile"));
    expect(view.querySelector("#profile-contact_number")).not.toBeNull();
  });

  it("does not submit while required fields are missing", async () => {
    const mock = stubApi((path, { method }) => (method === "PUT" ? { ...profile, completion: missing } : unsaved));
    const view = await render(<MyDetailsPage />);
    await click(button(view, "Submit for Review"));
    expect(mock.mock.calls.some(([path]) => path.endsWith("/submit/"))).toBe(false);
    expect(view.textContent).toContain("Still required here: Mobile no.");
    expect(view.querySelector("#profile-contact_number")).not.toBeNull();
  });

  it("submits a complete profile", async () => {
    const submitted = { ...profile, status: "submitted", status_label: "Submitted for Review" };
    stubApi((path, { method }) => (path.endsWith("/submit/") ? submitted : method === "PUT" ? profile : unsaved));
    const view = await render(<MyDetailsPage />);
    await click(button(view, "Submit for Review"));
    expect(view.querySelector("form")).toBeNull();
    expect(view.textContent).toContain("Submitted for Review");
  });

  it("shows HR's message, and marks the field when an update is refused", async () => {
    stubApi((path, { method }) => (method === "PUT"
      ? { httpStatus: 400, body: { contact_number: ["Enter a valid contact number."] } }
      : { ...profile, status: "changes_requested", status_label: "Changes Requested", hr_note: "Check your number" }));
    const view = await render(<MyDetailsPage />);
    expect(view.querySelector("form")).toBeNull();
    expect(view.textContent).toContain("Check your number");
    await click(button(view, "Update Information"));
    await click(button(view, "Save Draft"));
    expect(view.querySelector("#profile-contact_number-error").textContent).toBe("Enter a valid contact number.");
    expect(view.querySelector('[role="alert"]').textContent).toContain("Nothing was saved");
  });

  it("adds and removes repeated entries", async () => {
    const mock = stubApi((path, { method }) => (method === "PUT" ? profile : unsaved));
    const view = await render(<MyDetailsPage />);
    await click(startsWith(view, "3. Education"));
    await click(button(view, "+ Add another education"));
    await change(view.querySelector("#education-1-degree_name"), "MBA");
    await click(view.querySelector('[aria-label="Remove entry 1"]'));
    await click(button(view, "Save Draft"));
    expect(bodyOf(mock.mock.calls.at(-1)).education).toEqual([{ degree_name: "MBA" }]);
  });
});
