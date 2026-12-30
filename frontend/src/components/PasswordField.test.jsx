import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it } from "vitest";
import PasswordField from "./PasswordField.jsx";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

describe("PasswordField", () => {
  let root;
  let container;

  afterEach(async () => {
    if (root) {
      await act(async () => root.unmount());
      root = null;
    }
    container?.remove();
    container = null;
  });

  it("toggles visibility accessibly without changing the value", async () => {
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
    await act(async () => {
      root.render(<PasswordField id="password" value="secret-value" onChange={() => {}} />);
    });

    const input = container.querySelector("input");
    expect(input.type).toBe("password");
    const toggle = container.querySelector('[aria-label="Show password"]');
    await act(async () => toggle.click());
    expect(input.type).toBe("text");
    expect(input.value).toBe("secret-value");
    expect(container.querySelector('[aria-label="Hide password"]')).not.toBeNull();
  });
});
