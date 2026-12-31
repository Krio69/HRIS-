import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ChatWidget, { POLL_DELAY } from "./ChatWidget.jsx";
import { button, change, cleanup, click, render, settle, stubApi } from "../testUtils.jsx";

const sita = { id: 5, name: "Sita Rai", detail: "Officer · Finance" };
const note = (id, text, extra = {}) => ({
  id, mine: false, sender: sita, message_text: text, reply_to: null, created_at: "2026-12-30T04:00:00Z", ...extra,
});

let server;
let calls;
let toasts;
const onToast = (event) => toasts.push(event.detail.message);

/** A small copy of the real server: reading moves a marker, and only others' messages count. */
function serve() {
  stubApi((path, options) => {
    const body = options.body ? JSON.parse(options.body) : null;
    calls.push({ path, body });
    const unread = () => server.messages.filter((item) => !item.mine && item.id > server.read);
    if (path.endsWith("/members/")) return [sita, { id: 6, name: "Ram Thapa", detail: "Intern" }];
    if (path.endsWith("/everyone/read/")) {
      server.read = Math.max(server.read, body.message_id);
      return { unread: unread().length };
    }
    if (path.endsWith("/everyone/")) {
      if (server.sendResult) return server.sendResult;
      const parent = server.messages.find((item) => item.id === body.reply_to_message_id);
      const sent = note(server.messages.length + 1, body.message_text, {
        mine: true, reply_to: parent ? { id: parent.id, sender_name: parent.sender.name, text: parent.message_text, deleted: false } : null,
      });
      server.messages.push(sent);
      return sent;
    }
    const last = server.messages.at(-1);
    return {
      people: [{ id: 5, name: "Sita Rai", detail: "Officer", online: true, unread: server.direct }],
      unread_total: server.direct,
      latest_unread: server.direct ? { id: server.directId, sender_id: 5 } : null,
      messages: body.person_id ? [] : null,
      room: {
        name: "Everyone", member_count: 12, online_count: 3, unread: unread().length,
        latest: last ? { id: last.id, mine: last.mine, sender_name: "Sita", text: last.message_text } : null,
        alert: server.alert && server.alert.id > server.read ? server.alert : null,
        messages: body.room_after === undefined ? null : server.messages.filter((item) => item.id > body.room_after),
        reads: body.room_after === undefined ? null : server.reads,
      },
    };
  });
}

const total = (view) => view.querySelector(".chat-count-total")?.textContent;
const row = (view) => view.querySelector(".chat-room-row");
const log = (view) => view.querySelector(".chat-messages");
const box = (view) => view.querySelector("textarea");
const nextPoll = () => act(async () => { await vi.advanceTimersByTimeAsync(POLL_DELAY); });
const press = (view, key) => act(async () => box(view).dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true })));

async function open({ room = true } = {}) {
  const view = await render(<ChatWidget pageTitle="Leave" />);
  await settle();
  await click(view.querySelector(".chat-bubble"));
  if (room) {
    await click(row(view));
    await settle();
  }
  return view;
}

/** jsdom has no layout, so give the message list a size and a scroll position. */
async function scrollTo(view, scrollTop) {
  Object.defineProperties(log(view), {
    scrollHeight: { value: 1000, configurable: true }, clientHeight: { value: 300, configurable: true },
  });
  log(view).scrollTop = scrollTop;
  await act(async () => log(view).dispatchEvent(new Event("scroll", { bubbles: true })));
  await settle();
}

describe("Everyone room", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(document, "hidden", "get").mockReturnValue(false);
    calls = [];
    toasts = [];
    server = { messages: [note(1, "Lunch is ready")], read: 0, direct: 0, directId: 1, alert: null, reads: [] };
    window.addEventListener("hris:toast", onToast);
    serve();
  });
  afterEach(async () => {
    window.removeEventListener("hris:toast", onToast);
    await cleanup();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("is pinned above the direct messages with its own count, and the bubble adds both", async () => {
    server.direct = 2;
    const view = await open({ room: false });
    expect(total(view)).toBe("3");
    expect(row(view).textContent).toContain("12 members, 3 online");
    expect(row(view).textContent).toContain("Sita: Lunch is ready");
    expect(row(view).querySelector(".chat-count").textContent).toBe("1");
    const order = [...view.querySelectorAll(".chat-room-row, .chat-divider, input[type=search], .chat-person")];
    expect(order.map((item) => item.className || item.type)).toEqual(["chat-room-row", "chat-divider", "search", "chat-person"]);
    // Searching staff never hides the room.
    await change(view.querySelector("input[type=search]"), "zzz");
    expect(row(view)).not.toBeNull();
  });

  it("opens with a clear header and sender details, and is marked as read", async () => {
    const view = await open();
    expect(view.querySelector("h2").textContent).toBe("Everyone • Company-wide Chat");
    expect(view.querySelector(".chat-sender").textContent).toContain("Sita RaiOfficer · Finance");
    expect(calls.filter((call) => call.path.endsWith("/read/")).map((call) => call.body)).toEqual([{ message_id: 1 }]);
    expect(total(view)).toBeUndefined();
    server.messages.push(note(2, "Second"));
    await nextPoll();
    await settle();
    expect(server.read).toBe(2);
    expect(total(view)).toBeUndefined();
    await click(view.querySelector("[aria-label='Back to chat list']"));
    await nextPoll();
    expect(calls.at(-1).body).toEqual({});
  });

  it("does not mark messages read while the reader is scrolled up", async () => {
    const view = await open();
    await scrollTo(view, 100);
    server.messages.push(note(2, "New one"));
    await nextPoll();
    expect(server.read).toBe(1);
    expect(total(view)).toBe("1");
    expect(log(view).scrollTop).toBe(100);
    await click(button(view, "New messages"));
    await settle();
    expect(server.read).toBe(2);
    expect(button(view, "New messages")).toBeUndefined();
  });

  it("replies with a quote that can be cancelled, and shows the sent message once", async () => {
    const view = await open();
    await click(view.querySelector("[aria-label='Reply to Sita Rai']"));
    expect(view.querySelector(".chat-reply-bar").textContent).toContain("Replying to Sita RaiLunch is ready");
    await click(view.querySelector("[aria-label='Cancel reply']"));
    expect(view.querySelector(".chat-reply-bar")).toBeNull();

    await click(view.querySelector("[aria-label='Reply to Sita Rai']"));
    await change(box(view), "Coming");
    await click(view.querySelector(".chat-send"));
    expect(calls.find((call) => call.path.endsWith("/everyone/")).body).toEqual({ message_text: "Coming", reply_to_message_id: 1 });
    await nextPoll();
    await nextPoll();
    const mine = view.querySelectorAll(".chat-message-mine");
    expect(mine).toHaveLength(1);
    expect(mine[0].querySelector(".chat-quote").textContent).toBe("Sita RaiLunch is ready");
    expect(view.querySelector(".chat-reply-bar")).toBeNull();
    expect(box(view).value).toBe("");
    expect(toasts).toEqual([]);
  });

  it("shows when the quoted message was deleted, and keeps the text when sending fails", async () => {
    server.messages.push(note(2, "Agreed", { reply_to: { id: null, sender_name: "", text: "", deleted: true } }));
    const view = await open();
    expect(view.querySelector(".chat-quote").textContent).toBe("Original message deleted");
    server.sendResult = { httpStatus: 400, body: { detail: "The message you are replying to is no longer available." } };
    await change(box(view), "Important");
    await click(view.querySelector(".chat-send"));
    expect(view.querySelector("[role=alert]").textContent).toContain("no longer available");
    expect(box(view).value).toBe("Important");
  });

  it("stays silent for general messages and shows one toast for a reply or a mention", async () => {
    const view = await open({ room: false });
    server.messages.push(note(2, "General"));
    await nextPoll();
    expect(total(view)).toBe("2");
    expect(toasts).toEqual([]);
    server.messages.push(note(3, "Yes"));
    server.alert = { id: 3, sender_name: "Sita Rai", is_reply: true };
    await nextPoll();
    await nextPoll();
    expect(toasts).toEqual(["Sita Rai replied to you in Everyone"]);
    server.messages.push(note(4, "@Me"));
    server.alert = { id: 4, sender_name: "Sita Rai", is_reply: false };
    await nextPoll();
    expect(toasts[1]).toBe("Sita Rai mentioned you in Everyone");
    expect(button(view, "Sita Rai sent you a message")).toBeUndefined();
  });

  it("does not repeat an old alert after a refresh, or toast someone already reading", async () => {
    server.alert = { id: 1, sender_name: "Sita Rai", is_reply: true };
    const view = await open();
    server.messages.push(note(2, "Again"));
    server.alert = { id: 2, sender_name: "Sita Rai", is_reply: true };
    await nextPoll();
    expect(log(view).textContent).toContain("Again");
    expect(toasts).toEqual([]);
  });

  it("still announces a direct message while the room is open", async () => {
    const view = await open();
    server.direct = 1;
    server.directId = 9;
    await nextPoll();
    expect(total(view)).toBe("1");
    await click(button(view, "Sita Rai sent you a message"));
    expect(view.querySelector("h2").textContent).toBe("Sita Rai");
    await nextPoll();
    expect(calls.at(-1).body).toEqual({ person_id: 5, after: 0 });
  });

  it("shows who has seen the newest message and your own newest message", async () => {
    const reader = (id, name, last_read_id, joined_at = "2026-12-01T00:00:00Z") => ({ id, name, last_read_id, joined_at });
    server.messages.push(note(2, "Mine", { mine: true, sender: { id: 1, name: "Me", detail: "" } }), note(3, "Newest"));
    server.reads = [reader(5, "Sita Rai", 3), reader(6, "Ram Thapa", 2), reader(7, "Late Joiner", 3, "2026-12-31T00:00:00Z")];
    const view = await open();
    const seen = () => [...view.querySelectorAll(".chat-seen")].map((item) => item.textContent);
    // Not the sender of a message, nor someone who joined after it.
    expect(seen()).toEqual(["Seen by Sita Rai, Ram Thapa"]);
    server.reads = [reader(5, "Sita Rai", 3), reader(6, "Ram Thapa", 3), reader(8, "Gita KC", 3), reader(9, "Hari Lama", 2)];
    await nextPoll();
    expect(seen()).toEqual(["Seen by Sita Rai, Ram Thapa and 2 more", "Seen by Ram Thapa, Gita KC"]);
    await click(button(view, "and 2 more"));
    expect(seen()[0]).toBe("Seen by Sita Rai, Ram Thapa, Gita KC, Hari Lama Show less");
  });

  it("suggests names after @ and inserts the chosen one", async () => {
    const view = await open();
    await change(box(view), "Hi @r");
    expect([...view.querySelectorAll("[role=option]")].map((item) => item.textContent)).toEqual([
      "Sita Rai Officer · Finance", "Ram Thapa Intern",
    ]);
    await press(view, "ArrowDown");
    await press(view, "Enter");
    expect(box(view).value).toBe("Hi @Ram Thapa ");
    expect(view.querySelector("[role=option]")).toBeNull();
    await change(box(view), "@s");
    await press(view, "Escape");
    expect(view.querySelector("[role=option]")).toBeNull();
    expect(view.querySelector(".chat-panel")).not.toBeNull();
    await change(box(view), "mail@s");
    expect(view.querySelector("[role=option]")).toBeNull();
  });
});
