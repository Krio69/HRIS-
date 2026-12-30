import { afterEach, describe, expect, it } from "vitest";
import { button, cleanup, click, render, stubApi } from "../testUtils.jsx";
import PresenceCard from "./PresenceCard.jsx";

const openSession = {
  id: 1,
  is_online: true,
  checked_in_at: "2026-12-29T09:00:30+05:45",
  checked_out_at: null,
  duration_seconds: null,
};
const closedSession = {
  ...openSession,
  is_online: false,
  checked_out_at: "2026-12-29T17:05:39+05:45",
  duration_seconds: 29109,
};
const offline = { status: "offline", session: null, history: [] };
const online = { status: "online", session: openSession, history: [openSession] };
const finished = { status: "offline", session: closedSession, history: [closedSession] };

describe("PresenceCard", () => {
  afterEach(cleanup);

  it("checks in and out with Nepal times and the session duration", async () => {
    stubApi((path) => ({
      "/api/presence/me/": offline,
      "/api/presence/check-in/": online,
      "/api/presence/check-out/": finished,
    })[path]);
    const view = await render(<PresenceCard />);
    expect(view.textContent).toContain("Offline");
    expect(button(view, "I'm Checking Out")).toBeUndefined();

    await click(button(view, "I'm Online"));
    expect(view.textContent).toContain("Online");
    expect(view.textContent).toContain("9:00:30");
    expect(view.textContent).toContain("29 Dec 2026");
    expect(button(view, "I'm Online")).toBeUndefined();

    await click(button(view, "I'm Checking Out"));
    expect(view.textContent).toContain("Offline");
    expect(view.textContent).toContain("5:05:39");
    expect(view.textContent).toContain("8h 05m 09s");
  });

  it("shows the server status when a check-in is rejected", async () => {
    let current = offline;
    stubApi((path) => {
      if (path === "/api/presence/me/") return current;
      current = online;
      return { httpStatus: 409, body: { detail: "You are already online." } };
    });
    const view = await render(<PresenceCard />);
    await click(button(view, "I'm Online"));
    expect(view.querySelector('[role="alert"]').textContent).toBe("You are already online.");
    expect(button(view, "I'm Checking Out")).toBeDefined();
  });

  it("offers a retry when the status cannot be loaded", async () => {
    let failing = true;
    stubApi(() => (failing ? { httpStatus: 500, body: {} } : offline));
    const view = await render(<PresenceCard />);
    expect(view.querySelector('[role="alert"]')).not.toBeNull();
    failing = false;
    await click(button(view, "Try again"));
    expect(button(view, "I'm Online")).toBeDefined();
  });
});
