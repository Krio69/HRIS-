import { afterEach, describe, expect, it, vi } from "vitest";

async function load(url) {
  vi.resetModules();
  vi.stubEnv("BACKEND_URL", url);
  return (await import("../vercel.mjs")).config;
}

describe("vercel.mjs", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("sends only /api to the backend and keeps missing assets out of the app fallback", async () => {
    const [api, app] = (await load("https://backend.example.test/")).rewrites;
    expect(api).toEqual({ source: "/api/(.*)", destination: "https://backend.example.test/api/$1" });
    const fallback = new RegExp(`^${app.source}$`);
    expect(fallback.test("/verify-email")).toBe(true);
    expect(fallback.test("/assets/old.js")).toBe(false);
  });

  it("uses the live backend when BACKEND_URL is not set", async () => {
    const [api] = (await load("")).rewrites;
    expect(api.destination).toBe("https://hris-sandy.vercel.app/api/$1");
  });

  it.each(["http://backend.example.test", "backend.example.test", "https://backend.example.test/api"])(
    "stops the build for the backend address %j",
    async (url) => {
      await expect(load(url)).rejects.toThrow("BACKEND_URL");
    },
  );
});
