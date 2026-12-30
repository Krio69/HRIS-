import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "../api.js";
import ForgotPasswordPage from "./ForgotPasswordPage.jsx";

vi.mock("../api.js", () => ({ api: vi.fn(), getCsrfToken: vi.fn() }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let root, box;
const find = (selector) => box.querySelector(selector);
const button = (text) => [...box.querySelectorAll("button")].find((item) => item.textContent.includes(text));
const type = (selector, value) => act(async () => {
  const input = find(selector);
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
});
const submit = () => act(async () => {
  find("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
});
const codeBox = "input[autocomplete='one-time-code']";

beforeEach(async () => {
  box = document.body.appendChild(document.createElement("div"));
  root = createRoot(box);
  await act(async () => root.render(<ForgotPasswordPage />));
  await type("input[type=email]", "person@example.test");
});
afterEach(async () => {
  await act(async () => root.unmount());
  box.remove();
  vi.resetAllMocks();
});

it("shows the code box on the same page and resets the requested account", async () => {
  api.mockResolvedValueOnce({ detail: "Instructions may be sent." }).mockRejectedValueOnce(new Error("Invalid code."));
  await submit();
  expect(document.activeElement).toBe(find(codeBox));
  expect(find("input[type=email]").value).toBe("person@example.test");
  await type(codeBox, "12a3456");
  await type("#reset-new-password", "New-pass-123");
  await type("#reset-confirm-password", "New-pass-123");
  await submit();
  expect(api.mock.calls[1][0]).toBe("/api/auth/password-reset/confirm/");
  expect(JSON.parse(api.mock.calls[1][1].body)).toEqual({
    email: "person@example.test", otp: "123456", new_password: "New-pass-123",
  });
  expect(find("[role=alert]").textContent).toBe("Invalid code.");
});

it("can request a new code, and shows no code box when the request fails", async () => {
  api.mockResolvedValueOnce({ detail: "Instructions may be sent." }).mockRejectedValueOnce(new Error("Too many requests."));
  await submit();
  await act(async () => button("Request a new code").click());
  expect(find("input[type=email]").value).toBe("person@example.test");
  await submit();
  expect(find("[role=alert]").textContent).toBe("Too many requests.");
  expect(find(codeBox)).toBeNull();
});
