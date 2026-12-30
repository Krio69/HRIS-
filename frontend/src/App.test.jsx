import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App.jsx";
import { cleanup, render, settle, stubApi } from "./testUtils.jsx";

const user = { username: "person@example.test", permissions: [], roles: [], must_change_password: true, email_verified: true };

async function open(type) {
  vi.spyOn(performance, "getEntriesByType").mockReturnValue([{ type }]);
  const calls = [];
  stubApi((path) => { calls.push(path); return path.includes("/me/") ? { user } : {}; });
  const view = await render(<App />);
  await settle();
  return { view, calls };
}

describe("App sign-in session", () => {
  beforeEach(() => sessionStorage.clear());
  afterEach(async () => { await cleanup(); vi.restoreAllMocks(); });

  it.each(["navigate", "back_forward"])("ends the old session when HRIS is opened by %s", async (type) => {
    sessionStorage.setItem("hris-signed-in", "1");
    const { view, calls } = await open(type);
    expect(calls).toContain("/api/auth/logout/");
    expect(calls).not.toContain("/api/auth/me/");
    expect(view.querySelector("input[type=password]")).not.toBeNull();
    expect(sessionStorage.getItem("hris-signed-in")).toBeNull();
  });

  it("keeps the person signed in after a refresh", async () => {
    sessionStorage.setItem("hris-signed-in", "1");
    const { view, calls } = await open("reload");
    expect(calls).toContain("/api/auth/me/");
    expect(calls).not.toContain("/api/auth/logout/");
    expect(view.textContent).toContain("Choose a new password");
  });

  it("does not restore a session on refresh if this tab never signed in", async () => {
    const { calls } = await open("reload");
    expect(calls).toContain("/api/auth/logout/");
  });
});
