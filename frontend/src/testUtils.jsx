import { act } from "react";
import { createRoot } from "react-dom/client";
import { vi } from "vitest";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let mounted = null;

export async function settle(milliseconds = 0) {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, milliseconds));
  });
}

export async function render(element) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  mounted = { root, container };
  await act(async () => root.render(element));
  await settle();
  return container;
}

export async function cleanup() {
  if (mounted) {
    await act(async () => mounted.root.unmount());
    mounted.container.remove();
    mounted = null;
  }
  vi.unstubAllGlobals();
}

/** Serve requests with handler(path, options) returning a body or { httpStatus, body }. */
export function stubApi(handler) {
  const mock = vi.fn(async (path, options = {}) => {
    const result = handler(path, options);
    if (result === undefined) throw new Error(`Unexpected request: ${options.method} ${path}`);
    const { httpStatus = 200, body = result } = result;
    return { ok: httpStatus < 400, status: httpStatus, text: async () => JSON.stringify(body) };
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

export function button(container, label) {
  return [...container.querySelectorAll("button")].find((item) => item.textContent === label);
}

export async function click(element) {
  await act(async () => element.click());
  await settle();
}

export async function change(element, value) {
  const prototype = Object.getPrototypeOf(element);
  await act(async () => {
    Object.getOwnPropertyDescriptor(prototype, "value").set.call(element, value);
    element.dispatchEvent(new Event(element.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
  });
}
