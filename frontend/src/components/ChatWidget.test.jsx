import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ChatWidget, { POLL_DELAY } from "./ChatWidget.jsx";
import { button, change, cleanup, click, render, settle, stubApi } from "../testUtils.jsx";

const person = (id, name, unread = 0, online = true) => ({ id, name, detail: "Officer · Finance", online, unread });
const message = (id, text, extra = {}) => ({
  id, message_text: text, mine: false, context_topic: null, is_read: true, created_at: "2026-12-30T04:00:00Z", ...extra,
});

let server;
let calls;
let hidden;

function serve() {
  stubApi((path, options) => {
    const body = JSON.parse(options.body);
    calls.push({ path, body });
    if (path === "/api/messages/") {
      return server.sendResult || message(99, body.message_text, { mine: true, context_topic: body.context_topic || null });
    }
    // Like the real server, reading a thread clears that sender's unread messages.
    const reading = server.people.find((item) => item.id === body.person_id);
    if (reading) reading.unread = 0;
    const waiting = server.people.filter((item) => item.unread);
    return {
      people: server.people.map((item) => ({ ...item })),
      unread_total: waiting.reduce((total, item) => total + item.unread, 0),
      latest_unread: waiting.length ? server.latest : null,
      messages: body.person_id ? (server.threads[body.person_id] || []).filter((item) => item.id > body.after) : null,
    };
  });
}

const bubble = (view) => view.querySelector(".chat-bubble");
const total = (view) => view.querySelector(".chat-count-total")?.textContent;
const row = (view, name) => [...view.querySelectorAll(".chat-person")].find((item) => item.textContent.includes(name));
const nextPoll = async () => {
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_DELAY); });
};
const open = async () => {
  const view = await render(<ChatWidget pageTitle="Company Calendar" />);
  await settle();
  return view;
};

describe("ChatWidget", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    hidden = false;
    vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
    calls = [];
    server = { people: [person(1, "Asha"), person(2, "Bina")], latest: null, threads: {} };
    serve();
  });
  afterEach(async () => { await cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); });

  it("shows the default prompt and hides the badge when nothing is unread", async () => {
    const view = await open();
    expect(button(view, "Hey, chat with me")).toBeTruthy();
    expect(total(view)).toBeUndefined();
  });

  it("shows unread messages waiting from before the page loaded", async () => {
    server.people[1].unread = 3;
    server.latest = { id: 12, sender_id: 2 };
    const view = await open();
    expect(total(view)).toBe("3");
    expect(button(view, "Hey, chat with me")).toBeTruthy();
  });

  it("announces a new message, opens that thread and clears its count", async () => {
    const view = await open();
    server.people[0].unread = 2;
    server.people[1].unread = 1;
    server.latest = { id: 7, sender_id: 2 };
    server.threads[2] = [message(7, "Are you free?", { context_topic: "Leave" })];
    await nextPoll();
    expect(total(view)).toBe("3");
    await click(button(view, "Bina sent you a message"));
    expect(view.querySelector(".chat-messages").textContent).toContain("Topic/Area: LeaveBina: Are you free?");
    expect(total(view)).toBe("2");
    // Answering a message does not add a topic.
    expect(view.querySelector(".chat-composer .chat-topic")).toBeNull();
  });

  it("returns to the default prompt after a while", async () => {
    const view = await open();
    server.people[1].unread = 1;
    server.latest = { id: 7, sender_id: 2 };
    await nextPoll();
    expect(button(view, "Bina sent you a message")).toBeTruthy();
    for (let n = 0; n < 3; n += 1) await nextPoll();
    expect(button(view, "Bina sent you a message")).toBeUndefined();
    expect(button(view, "Hey, chat with me")).toBeTruthy();
    expect(total(view)).toBe("1");
  });

  it("announces a message from someone else while a thread is open", async () => {
    const view = await open();
    await click(bubble(view));
    await click(row(view, "Asha"));
    server.people[1].unread = 1;
    server.latest = { id: 8, sender_id: 2 };
    server.threads[1] = [message(9, "From Asha")];
    await nextPoll();
    expect(view.querySelector(".chat-messages").textContent).toContain("From Asha");
    expect(button(view, "Bina sent you a message")).toBeTruthy();
    expect(total(view)).toBe("1");
  });

  it("filters the online list by name", async () => {
    server.people[1].unread = 4;
    server.latest = { id: 3, sender_id: 2 };
    const view = await open();
    await click(bubble(view));
    expect(row(view, "Bina").querySelector(".chat-count").textContent).toBe("4");
    await change(view.querySelector("input[type=search]"), "ash");
    expect(view.querySelectorAll(".chat-person")).toHaveLength(1);
    await change(view.querySelector("input[type=search]"), "zzz");
    expect(view.textContent).toContain("No one online matches that name.");
  });

  it("adds the page topic to the first message only, and Back returns to the list", async () => {
    const view = await open();
    await click(bubble(view));
    await click(row(view, "Asha"));
    for (const text of ["First", "Second"]) {
      await change(view.querySelector("textarea"), text);
      await click(view.querySelector(".chat-send"));
    }
    const sent = calls.filter((call) => call.path === "/api/messages/").map((call) => call.body);
    expect(sent).toEqual([
      { receiver_id: 1, message_text: "First", context_topic: "Company Calendar" },
      { receiver_id: 1, message_text: "Second", context_topic: "" },
    ]);
    expect(view.querySelector("textarea").value).toBe("");
    await click(view.querySelector("[aria-label='Back to online staff']"));
    expect(view.querySelectorAll(".chat-person")).toHaveLength(2);
    await nextPoll();
    expect(calls.at(-1).body).toEqual({});
  });

  it("keeps the text when sending fails", async () => {
    const view = await open();
    await click(bubble(view));
    await click(row(view, "Asha"));
    server.sendResult = { httpStatus: 400, body: { detail: "This person cannot receive messages." } };
    await change(view.querySelector("textarea"), "Important");
    await click(view.querySelector(".chat-send"));
    expect(view.querySelector("[role=alert]").textContent).toBe("This person cannot receive messages.");
    expect(view.querySelector("textarea").value).toBe("Important");
  });

  it("stops asking while the tab is hidden and catches up when it returns", async () => {
    await open();
    const before = calls.length;
    hidden = true;
    await act(async () => document.dispatchEvent(new Event("visibilitychange")));
    await nextPoll();
    await nextPoll();
    expect(calls).toHaveLength(before);
    hidden = false;
    await act(async () => document.dispatchEvent(new Event("visibilitychange")));
    expect(calls).toHaveLength(before + 1);
  });

  it("closes with Escape and stops reading the thread", async () => {
    const view = await open();
    await click(bubble(view));
    await click(row(view, "Asha"));
    await act(async () => view.querySelector("textarea").dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })));
    expect(view.querySelector(".chat-panel")).toBeNull();
    await nextPoll();
    expect(calls.at(-1).body).toEqual({});
  });
});
