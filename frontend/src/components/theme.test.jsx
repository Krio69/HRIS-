import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { button, change, cleanup, click, render } from "../testUtils.jsx";
import ConfirmDialog from "./ConfirmDialog.jsx";
import { confirmAction } from "./dialogs.js";
import StatusBadge, { statusTone } from "./StatusBadge.jsx";

describe("shared design components", () => {
  afterEach(cleanup);

  it("gives each status a consistent meaning and readable text", async () => {
    expect(["approved", "pending", "absent", "submitted", "sick_leave", "draft", null].map(statusTone))
      .toEqual(["success", "warning", "danger", "info", "accent", "neutral", "neutral"]);
    const view = await render(<StatusBadge status="needs_changes" />);
    expect(view.textContent).toBe("needs changes");
  });

  it("returns the user's choice from the confirmation dialog", async () => {
    const view = await render(<ConfirmDialog />);
    let pending;
    await act(async () => { pending = confirmAction({ title: "T", message: "M", confirmLabel: "Continue" }); });
    await click(button(view, "Go back"));
    expect(await pending).toBe(false);

    await act(async () => { pending = confirmAction({ title: "T", message: "M", confirmLabel: "Continue" }); });
    await click(button(view, "Continue"));
    expect(await pending).toBe(true);

    await act(async () => {
      pending = confirmAction({ title: "T", message: "M", confirmLabel: "Continue", inputLabel: "Reason" });
    });
    await change(view.querySelector("input"), "Plans changed");
    await click(button(view, "Continue"));
    expect(await pending).toBe("Plans changed");
    expect(view.querySelector("dialog")).toBeNull();
  });
});
