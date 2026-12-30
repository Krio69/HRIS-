import { afterEach, expect, it } from "vitest";
import ConfirmDialog from "../components/ConfirmDialog.jsx";
import { button, change, cleanup, click, render, settle, stubApi } from "../testUtils.jsx";
import UsersPage from "./UsersPage.jsx";

const actor = {
  id: 1,
  is_platform_superuser: false,
  permissions: ["users.create", "users.deactivate", "organisation.manage_departments"],
};
const person = (id, name) => ({
  id, first_name: name, last_name: "", username: `${name}@example.test`, email: `${name}@example.test`,
  groups: [], permissions: [], is_active: true, email_verified: true, is_superuser: false,
});

afterEach(cleanup);

it("adds and selects a department, and deletes another account after confirmation", async () => {
  let users = [person(1, "Self"), person(2, "Other")];
  const departments = [];
  const mock = stubApi((path, options) => {
    if (options.method === "DELETE") {
      users = users.slice(0, 1);
      return {};
    }
    if (path.endsWith("/departments/")) {
      departments.push({ id: 9, name: JSON.parse(options.body).name });
      return departments[0];
    }
    if (path.endsWith("/directory/")) return { departments: [...departments], designations: [], supervisors: [] };
    if (path.endsWith("/users/")) return users;
    return undefined;
  });
  const view = await render(<><UsersPage user={actor} /><ConfirmDialog /></>);
  expect(view.textContent).toContain("No departments have been added yet.");
  expect(button(view, "+ Add designation")).toBeUndefined();

  await click(button(view, "+ Add department"));
  await change(view.querySelector("dialog input"), " Finance ");
  await click(button(view, "Add department"));
  await settle();
  expect([...view.querySelectorAll("select")].some((item) => item.selectedOptions[0].text === "Finance")).toBe(true);

  const deletes = [...view.querySelectorAll("button")].filter((item) => item.textContent === "Delete");
  expect(deletes).toHaveLength(1);
  await click(deletes[0]);
  await click(button(view, "Go back"));
  expect(mock.mock.calls.some(([, options]) => options.method === "DELETE")).toBe(false);
  await click(deletes[0]);
  await click(button(view, "Delete account"));
  await settle();
  expect(mock.mock.calls.find(([, options]) => options.method === "DELETE")[0]).toBe("/api/accounts/users/2/");
  expect(view.textContent).not.toContain("Other@example.test");
});
