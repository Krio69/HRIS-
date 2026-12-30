import { describe, expect, it } from "vitest";
import { sortNavigation } from "./navigation.js";

const pages = (...ids) => ids.map((id) => ({ id, label: id }));
const sortedIds = (items, isAdmin) => sortNavigation(items, isAdmin).map((item) => item.id);

describe("sortNavigation", () => {
  it("uses the requested employee order and removes repeats", () => {
    const items = pages(
      "my-month", "my-week", "presence", "company-calendar", "leave", "daily-work",
      "my-attendance", "my-performance", "team-work", "leave", "dashboard", "my-details",
    );
    expect(sortedIds(items, false)).toEqual([
      "dashboard", "my-details", "presence", "my-month", "my-week", "daily-work", "leave",
      "my-attendance", "company-calendar", "my-performance", "team-work",
    ]);
  });

  it("puts the dashboard and management pages first for administrators", () => {
    const items = pages(
      "presence", "online-users", "leave", "daily-attendance", "dashboard", "audit-log",
      "my-details", "users", "roles", "new-page",
    );
    expect(sortedIds(items, true)).toEqual([
      "dashboard", "online-users", "users", "daily-attendance", "leave", "roles",
      "audit-log", "my-details", "presence", "new-page",
    ]);
  });
});
