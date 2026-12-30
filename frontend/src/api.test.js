import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./api.js";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("api session requests", () => {
  it("sends the session cookie and CSRF token on state-changing requests", async () => {
    document.cookie = "csrftoken=test-token; path=/";
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ detail: "saved" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await api("/api/accounts/users/", { method: "POST", body: JSON.stringify({ first_name: "Sam" }) });

    const [, options] = fetchMock.mock.calls[0];
    expect(options.credentials).toBe("include");
    expect(options.headers.get("X-CSRFToken")).toBe("test-token");
    expect(options.headers.get("Content-Type")).toBe("application/json");
  });

  it("uses a safe service message for non-JSON server errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
      text: async () => "<html>Internal Server Error</html>",
    }));

    await expect(api("/api/auth/password-reset/request/"))
      .rejects.toThrow("The service is temporarily unavailable. Please try again later.");
  });

  it("shows a success toast only after a successful mutation response", async () => {
    const toastHandler = vi.fn();
    window.addEventListener("hris:toast", toastHandler);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ detail: "saved" }),
    }));

    await api("/api/planning/tasks/1/submit/", {
      method: "POST",
      body: "{}",
      successToast: "Daily work submitted successfully.",
    });

    expect(toastHandler).toHaveBeenCalledOnce();
    expect(toastHandler.mock.calls[0][0].detail).toMatchObject({
      message: "Daily work submitted successfully.",
      type: "success",
    });
    window.removeEventListener("hris:toast", toastHandler);
  });

  it("does not show a success toast when a mutation fails", async () => {
    const toastHandler = vi.fn();
    window.addEventListener("hris:toast", toastHandler);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 400,
      text: async () => JSON.stringify({ detail: "Invalid request." }),
    }));

    await expect(api("/api/planning/tasks/1/submit/", {
      method: "POST",
      body: "{}",
      successToast: "Daily work submitted successfully.",
    })).rejects.toThrow("Invalid request.");

    expect(toastHandler).not.toHaveBeenCalled();
    window.removeEventListener("hris:toast", toastHandler);
  });
});
