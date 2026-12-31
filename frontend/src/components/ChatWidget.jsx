import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import Icon from "./Icon.jsx";

export const POLL_DELAY = 4000;
const RETRY_DELAY = 15000;
const PROMPT_DELAY = 10000;
const DEFAULT_PROMPT = "Hey, chat with me";

const nepalDate = (options) => new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kathmandu", ...options });
const dayFormat = nepalDate({ day: "numeric", month: "short" });
const timeFormat = nepalDate({ hour: "2-digit", minute: "2-digit" });

function sentAt(value) {
  const date = new Date(value);
  const day = dayFormat.format(date);
  const time = timeFormat.format(date);
  return day === dayFormat.format(new Date()) ? time : `${day}, ${time}`;
}

function merge(current, incoming) {
  const byId = new Map([...current, ...incoming].map((message) => [message.id, message]));
  return [...byId.values()].sort((a, b) => a.id - b.id);
}

function Count({ value, className = "" }) {
  if (!value) return null;
  return <span className={`chat-count ${className}`} aria-hidden="true">{value > 99 ? "99+" : value}</span>;
}

function Avatar({ person }) {
  return (
    <span className="chat-avatar" aria-hidden="true">
      {person.name.slice(0, 1).toUpperCase()}
      <span className={`chat-status ${person.online ? "chat-status-online" : ""}`} />
    </span>
  );
}

/** Private messages between signed-in staff. pageTitle is the HRIS page behind the widget. */
export default function ChatWidget({ pageTitle }) {
  const [people, setPeople] = useState(null);
  const [unreadTotal, setUnreadTotal] = useState(0);
  const [offline, setOffline] = useState(false);
  const [open, setOpen] = useState(false);
  const [person, setPerson] = useState(null);
  const [messages, setMessages] = useState(null);
  const [topic, setTopic] = useState("");
  const [drafts, setDrafts] = useState({});
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [promptSender, setPromptSender] = useState(null);

  const thread = useRef(null); // { id, after } while a conversation is on screen
  const newestUnread = useRef(null);
  const requests = useRef({ sent: 0, applied: 0 });
  const timer = useRef(null);
  const mounted = useRef(false);
  const bubble = useRef(null);
  const panel = useRef(null);
  const composer = useRef(null);
  const messageList = useRef(null);

  const poll = useCallback(async () => {
    clearTimeout(timer.current);
    const number = ++requests.current.sent;
    const asked = thread.current;
    let delay = POLL_DELAY;
    try {
      const data = await api("/api/messages/poll/", {
        method: "POST",
        body: JSON.stringify(asked ? { person_id: asked.id, after: asked.after } : {}),
      });
      // A slow answer must not replace a newer one.
      if (!mounted.current || number < requests.current.applied) return;
      requests.current.applied = number;
      setOffline(false);
      setPeople(data.people);
      setUnreadTotal(data.unread_total);
      if (asked && asked === thread.current) {
        asked.after = Math.max(asked.after, ...data.messages.map((message) => message.id));
        setMessages((current) => merge(current || [], data.messages));
      }
      const latest = data.latest_unread;
      if (latest && newestUnread.current !== null && latest.id > newestUnread.current) {
        setPromptSender({ id: latest.sender_id });
      }
      newestUnread.current = Math.max(newestUnread.current || 0, latest?.id || 0);
    } catch {
      delay = RETRY_DELAY;
      if (mounted.current) setOffline(true);
    } finally {
      clearTimeout(timer.current);
      // Nothing is requested while the tab is hidden.
      if (mounted.current && !document.hidden) timer.current = setTimeout(poll, delay);
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    function onVisibilityChange() {
      if (document.hidden) clearTimeout(timer.current);
      else poll();
    }
    document.addEventListener("visibilitychange", onVisibilityChange);
    if (!document.hidden) poll();
    return () => {
      mounted.current = false;
      clearTimeout(timer.current);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [poll]);

  useEffect(() => {
    if (!promptSender) return undefined;
    const hide = setTimeout(() => setPromptSender(null), PROMPT_DELAY);
    return () => clearTimeout(hide);
  }, [promptSender]);

  useEffect(() => {
    if (!open) return;
    // On phones, focusing the message box would open the keyboard over the chat.
    if (person && window.matchMedia?.("(pointer: fine)").matches) composer.current?.focus();
    else panel.current?.focus();
  }, [open, person?.id]);

  useEffect(() => {
    if (messageList.current) messageList.current.scrollTop = messageList.current.scrollHeight;
  }, [messages]);

  function showList() {
    thread.current = null;
    setPerson(null);
    setMessages(null);
    setError("");
    setOpen(true);
  }

  function close() {
    showList();
    setOpen(false);
    setQuery("");
    bubble.current?.focus();
  }

  function openThread(target) {
    thread.current = { id: target.id, after: 0 };
    setPerson(target);
    setMessages(null);
    setError("");
    setPromptSender(null);
    // Name the page only when starting a chat, not when answering a message.
    setTopic(target.unread ? "" : (pageTitle || "").slice(0, 120));
    setOpen(true);
    poll();
  }

  async function send(event) {
    event.preventDefault();
    const text = (drafts[person.id] || "").trim();
    if (!text || sending) return;
    const target = thread.current;
    setSending(true);
    setError("");
    try {
      const message = await api("/api/messages/", {
        method: "POST",
        body: JSON.stringify({ receiver_id: target.id, message_text: text, context_topic: topic }),
      });
      setDrafts((current) => ({ ...current, [target.id]: "" }));
      if (target === thread.current) {
        setTopic("");
        setMessages((current) => merge(current || [], [message]));
      }
    } catch (requestError) {
      if (target === thread.current) setError(requestError.message);
    } finally {
      setSending(false);
    }
  }

  const sender = promptSender && people?.find((item) => item.id === promptSender.id && item.unread);
  const current = person && (people?.find((item) => item.id === person.id) || { ...person, online: false });
  const matches = (people || []).filter((item) => (
    item.name.toLowerCase().includes(query.trim().toLowerCase())
  ));

  return (
    <div className="chat-widget" onKeyDown={(event) => { if (event.key === "Escape" && open) close(); }}>
      {open && (
        <section className="chat-panel" id="chat-panel" ref={panel} tabIndex={-1} aria-label="Staff chat">
          <header className="chat-panel-header">
            {current ? (
              <>
                <button type="button" className="chat-icon-button" aria-label="Back to online staff" onClick={showList}>
                  <Icon name="chevron-left" />
                </button>
                <Avatar person={current} />
                <div className="min-w-0 flex-1">
                  <h2 className="truncate text-sm font-semibold">{current.name}</h2>
                  <p className="truncate text-xs text-slate-300">
                    {current.online ? "Online" : "Offline"} · {current.detail}
                  </p>
                </div>
              </>
            ) : (
              <h2 className="flex-1 font-semibold">Online staff</h2>
            )}
            <button type="button" className="chat-icon-button" aria-label="Close chat" onClick={close}>
              <Icon name="close" />
            </button>
          </header>

          {offline && <p className="chat-notice" role="status">Chat is not connected. Trying again…</p>}

          {!current && (
            <>
              <div className="chat-search">
                <Icon name="search" className="h-4 w-4" />
                <input
                  type="search"
                  aria-label="Search staff by name"
                  placeholder="Search by name"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </div>
              <ul className="chat-people">
                {matches.map((item) => (
                  <li key={item.id}>
                    <button type="button" className="chat-person" onClick={() => openThread(item)}>
                      <Avatar person={item} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-semibold">{item.name}</span>
                        <span className="block truncate text-xs text-slate-500">{item.detail}</span>
                      </span>
                      <span className="sr-only">
                        {item.online ? "Online" : "Offline"}{item.unread ? `, ${item.unread} unread` : ""}
                      </span>
                      <Count value={item.unread} />
                    </button>
                  </li>
                ))}
              </ul>
              {people && !matches.length && (
                <p className="chat-empty">
                  {people.length ? "No one online matches that name." : "No one else is online right now."}
                </p>
              )}
              {!people && !offline && <p className="chat-empty">Loading…</p>}
            </>
          )}

          {current && (
            <>
              <div className="chat-messages" ref={messageList} role="log" aria-label={`Messages with ${current.name}`} tabIndex={0}>
                {!messages && !offline && <p className="chat-empty">Loading…</p>}
                {messages && !messages.length && <p className="chat-empty">Say hello to {current.name}.</p>}
                {(messages || []).map((message) => (
                  <div className={`chat-message ${message.mine ? "chat-message-mine" : ""}`} key={message.id}>
                    {message.context_topic && (
                      <p className="chat-topic">Topic/Area: {message.context_topic}</p>
                    )}
                    <p className="chat-text">
                      <span className="sr-only">{message.mine ? "You" : current.name}: </span>
                      {message.message_text}
                    </p>
                    <time dateTime={message.created_at}>{sentAt(message.created_at)}</time>
                  </div>
                ))}
              </div>
              <form className="chat-composer" onSubmit={send}>
                {topic && <p className="chat-topic">Topic/Area: {topic}</p>}
                {error && <p className="text-xs font-medium text-danger" role="alert">{error}</p>}
                <div className="flex items-end gap-2">
                  <textarea
                    ref={composer}
                    rows={2}
                    maxLength={2000}
                    aria-label={`Message ${current.name}`}
                    placeholder="Write a message"
                    value={drafts[current.id] || ""}
                    readOnly={sending}
                    onChange={(event) => setDrafts((all) => ({ ...all, [current.id]: event.target.value }))}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) send(event);
                    }}
                  />
                  <button
                    type="submit"
                    className="chat-send"
                    aria-label="Send message"
                    disabled={sending || !(drafts[current.id] || "").trim()}
                  >
                    <Icon name="send" />
                  </button>
                </div>
              </form>
            </>
          )}
        </section>
      )}

      <div className="chat-launcher">
        <span role="status">
          {sender && (
            <button type="button" className="chat-prompt chat-prompt-new" onClick={() => openThread(sender)}>
              {sender.name} sent you a message
            </button>
          )}
        </span>
        {!sender && !open && (
          <button type="button" className="chat-prompt chat-prompt-default" onClick={showList}>{DEFAULT_PROMPT}</button>
        )}
        <button
          ref={bubble}
          type="button"
          className="chat-bubble"
          aria-label={`Staff chat${unreadTotal ? `, ${unreadTotal} unread` : ""}`}
          aria-expanded={open}
          aria-controls={open ? "chat-panel" : undefined}
          onClick={open ? close : showList}
        >
          <Icon name="chat" className="h-7 w-7" />
          <Count value={unreadTotal} className="chat-count-total" />
        </button>
      </div>
    </div>
  );
}
