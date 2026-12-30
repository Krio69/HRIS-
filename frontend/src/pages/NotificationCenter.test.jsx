import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import NotificationCenter from "./NotificationCenter.jsx";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const notification = {
  id: 7,
  event: "review_requested",
  message: "A task is ready for review.",
  task_id: 12,
  target_url: "/team-work",
  created_at: "2026-12-21T08:00:00Z",
  read_at: null,
};

function jsonResponse(payload) {
  return {
    ok: true,
    status: 200,
    text: async () => JSON.stringify(payload),
  };
}

describe("NotificationCenter", () => {
  let root;
  let container;

  afterEach(async () => {
    if (root) {
      await act(async () => root.unmount());
      root = null;
    }
    container?.remove();
    container = null;
    vi.unstubAllGlobals();
  });

  it("loads real notifications, marks one read, and navigates to its target", async () => {
    const fetchMock = vi.fn((path, options = {}) => {
      if (path === "/api/notifications/") return Promise.resolve(jsonResponse([notification]));
      if (path === "/api/notifications/preferences/") {
        return Promise.resolve(jsonResponse({
          task_reviews: true,
          leave_updates: true,
          daily_work_updates: true,
          attendance_reminders: true,
        }));
      }
      if (path === "/api/notifications/7/read/" && options.method === "POST") {
        return Promise.resolve(jsonResponse({ ...notification, read_at: "2026-12-21T08:05:00Z" }));
      }
      throw new Error(`Unexpected request: ${path}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const navigate = vi.fn();
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);

    await act(async () => {
      root.render(<NotificationCenter onNavigate={navigate} />);
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    const trigger = container.querySelector('[aria-label="Notifications, 1 unread"]');
    expect(trigger).not.toBeNull();
    await act(async () => trigger.click());

    const item = container.querySelector(".notification-content");
    expect(item.textContent).toContain("Review requested");
    expect(item.textContent).toContain("A task is ready for review.");
    await act(async () => {
      item.click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/notifications/7/read/",
      expect.objectContaining({ method: "POST" }),
    );
    expect(navigate).toHaveBeenCalledWith("/team-work");
    expect(container.querySelector('[aria-label="Notifications, 0 unread"]')).not.toBeNull();
  });
});
