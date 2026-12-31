import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { Avatar, sentAt } from "./chatShared.jsx";
import Icon from "./Icon.jsx";

const ROOM_URL = "/api/messages/everyone/";
const NEAR_END = 40;
const MAX_SUGGESTIONS = 6;
const MAX_SEEN_NAMES = 2;

function Quote({ reply }) {
  if (reply.deleted) return <span className="chat-quote italic">Original message deleted</span>;
  return (
    <span className="chat-quote">
      <span className="block truncate font-semibold">{reply.sender_name}</span>
      <span className="chat-quote-text">{reply.text}</span>
    </span>
  );
}

/** Who has read a message. Long lists open on click. */
function SeenBy({ message, reads }) {
  const [showAll, setShowAll] = useState(false);
  const line = useRef(null);
  const names = reads
    .filter((reader) => (
      reader.id !== message.sender.id
      && reader.last_read_id >= message.id
      && new Date(reader.joined_at) <= new Date(message.created_at)
    ))
    .map((reader) => reader.name);
  const hidden = names.length - MAX_SEEN_NAMES;

  useEffect(() => {
    if (showAll) line.current?.scrollIntoView?.({ block: "nearest" });
  }, [showAll]);

  if (!names.length) return null;
  return (
    <p className="chat-seen" ref={line} aria-live="off">
      Seen by {(showAll ? names : names.slice(0, MAX_SEEN_NAMES)).join(", ")}
      {hidden > 0 && (
        <>
          {" "}
          <button type="button" aria-expanded={showAll} onClick={() => setShowAll(!showAll)}>
            {showAll ? "Show less" : `and ${hidden} more`}
          </button>
        </>
      )}
    </p>
  );
}

function Message({ message, onReply, reads }) {
  const { sender, mine } = message;
  return (
    <div className={`chat-message ${mine ? "chat-message-mine" : ""}`}>
      {!mine && (
        <div className="chat-sender">
          <Avatar person={sender} showStatus={false} />
          <span className="min-w-0">
            <span className="block truncate font-semibold">{sender.name}</span>
            <span className="block truncate text-slate-500">{sender.detail}</span>
          </span>
        </div>
      )}
      <div className="chat-text">
        {mine && <span className="sr-only">You: </span>}
        {message.reply_to && <Quote reply={message.reply_to} />}
        {message.message_text}
      </div>
      <div className="chat-message-foot">
        <time dateTime={message.created_at}>{sentAt(message.created_at)}</time>
        <button
          type="button"
          className="chat-reply-button"
          aria-label={`Reply to ${mine ? "your message" : sender.name}`}
          onClick={() => onReply(message)}
        >
          <Icon name="reply" className="h-3.5 w-3.5" /> Reply
        </button>
      </div>
      {reads && <SeenBy message={message} reads={reads} />}
    </div>
  );
}

/** The company-wide chat. ChatWidget fetches its messages; this shows, sends and marks them read. */
export default function EveryoneRoom({
  room, messages, offline, composer, draft, onDraft, onSent, atEnd, onAtEnd, onRead,
}) {
  const [replyTo, setReplyTo] = useState(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [members, setMembers] = useState([]);
  const [mention, setMention] = useState(null); // { start, query } while typing after an @
  const [chosen, setChosen] = useState(0);
  const list = useRef(null);
  const newest = messages?.at(-1);
  const myNewest = messages?.findLast((message) => message.mine);
  const readsKey = JSON.stringify(room?.reads?.map((reader) => reader.last_read_id));

  useEffect(() => {
    // Without the names, @ still works when typed in full.
    api(`${ROOM_URL}members/`).then(setMembers).catch(() => {});
  }, []);

  function scrollToEnd() {
    if (list.current) list.current.scrollTop = list.current.scrollHeight;
    onAtEnd(true);
  }

  useEffect(() => {
    // Someone reading older messages is not pulled away from them.
    if (atEnd || newest?.mine) scrollToEnd();
  }, [newest?.id]);

  useEffect(() => {
    // A new "Seen by" line must not push the end out of view.
    if (atEnd) scrollToEnd();
  }, [readsKey]);

  useEffect(() => {
    if (newest && room?.unread > 0 && atEnd && !document.hidden) onRead(newest.id);
  }, [newest?.id, room, atEnd, onRead]);

  const names = mention
    ? members.filter(({ name }) => {
      const query = mention.query.toLowerCase();
      return name.toLowerCase().startsWith(query) || name.toLowerCase().includes(` ${query}`);
    }).slice(0, MAX_SUGGESTIONS)
    : [];

  function write(event) {
    const { value, selectionStart } = event.target;
    onDraft(value);
    const typed = value.slice(0, selectionStart).match(/(?:^|[\s(,])@([^@\n]*)$/);
    setMention(typed ? { start: selectionStart - typed[1].length, query: typed[1] } : null);
    setChosen(0);
  }

  function addMention({ name }) {
    onDraft(`${draft.slice(0, mention.start)}${name} ${draft.slice(mention.start + mention.query.length)}`);
    setMention(null);
    composer.current?.focus();
  }

  function reply(message) {
    setReplyTo(message);
    composer.current?.focus();
  }

  async function send(event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || sending) return;
    setSending(true);
    setError("");
    setMention(null);
    try {
      const message = await api(ROOM_URL, {
        method: "POST",
        body: JSON.stringify({ message_text: text, reply_to_message_id: replyTo?.id ?? null }),
      });
      onDraft("");
      setReplyTo(null);
      onSent(message);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSending(false);
    }
  }

  function onKeyDown(event) {
    if (names.length > 0) {
      const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
      if (step) {
        event.preventDefault();
        setChosen((chosen + step + names.length) % names.length);
        return;
      }
      if (event.key === "Enter" || event.key === "Tab") {
        event.preventDefault();
        addMention(names[chosen]);
        return;
      }
      if (event.key === "Escape") {
        event.stopPropagation();
        setMention(null);
        return;
      }
    }
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) send(event);
  }

  return (
    <>
      <div
        className="chat-messages"
        ref={list}
        role="log"
        aria-label="Messages to everyone"
        tabIndex={0}
        onScroll={({ currentTarget: box }) => onAtEnd(box.scrollHeight - box.scrollTop - box.clientHeight < NEAR_END)}
      >
        {!messages && !offline && <p className="chat-empty">Loading…</p>}
        {messages && !messages.length && <p className="chat-empty">Say hello to everyone in the company.</p>}
        {(messages || []).map((message) => (
          <Message
            key={message.id}
            message={message}
            onReply={reply}
            // Only under the newest message and your own newest one, to keep the chat readable.
            reads={message === newest || message === myNewest ? room?.reads : null}
          />
        ))}
      </div>
      {!atEnd && room?.unread > 0 && (
        <button type="button" className="chat-new-messages" onClick={scrollToEnd}>New messages</button>
      )}
      <form className="chat-composer" onSubmit={send}>
        {names.length > 0 && (
          <ul className="chat-mentions" id="chat-mentions" role="listbox" aria-label="Mention someone">
            {names.map((member, index) => (
              <li
                key={member.id}
                role="option"
                aria-selected={index === chosen}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => addMention(member)}
              >
                <span className="font-semibold">{member.name}</span>{" "}
                <span className="text-slate-500">{member.detail}</span>
              </li>
            ))}
          </ul>
        )}
        {replyTo && (
          <div className="chat-reply-bar">
            <Quote reply={{ sender_name: `Replying to ${replyTo.mine ? "yourself" : replyTo.sender.name}`, text: replyTo.message_text }} />
            <button type="button" aria-label="Cancel reply" onClick={() => setReplyTo(null)}><Icon name="close" className="h-4 w-4" /></button>
          </div>
        )}
        {error && <p className="text-xs font-medium text-danger" role="alert">{error}</p>}
        <div className="flex items-end gap-2">
          <textarea
            ref={composer}
            rows={2}
            maxLength={2000}
            aria-label="Message everyone"
            aria-controls={names.length > 0 ? "chat-mentions" : undefined}
            placeholder="Message everyone. Use @ to mention."
            value={draft}
            readOnly={sending}
            onChange={write}
            onKeyDown={onKeyDown}
          />
          <button type="submit" className="chat-send" aria-label="Send message to everyone" disabled={sending || !draft.trim()}>
            <Icon name="send" />
          </button>
        </div>
      </form>
    </>
  );
}
