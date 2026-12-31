const nepalDate = (options) => new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kathmandu", ...options });
const dayFormat = nepalDate({ day: "numeric", month: "short" });
const timeFormat = nepalDate({ hour: "2-digit", minute: "2-digit" });

export function sentAt(value) {
  const date = new Date(value);
  const day = dayFormat.format(date);
  const time = timeFormat.format(date);
  return day === dayFormat.format(new Date()) ? time : `${day}, ${time}`;
}

export function merge(current, incoming) {
  const byId = new Map([...current, ...incoming].map((message) => [message.id, message]));
  return [...byId.values()].sort((a, b) => a.id - b.id);
}

export function Count({ value, className = "" }) {
  if (!value) return null;
  return <span className={`chat-count ${className}`} aria-hidden="true">{value > 99 ? "99+" : value}</span>;
}

export function Avatar({ person, showStatus = true }) {
  return (
    <span className="chat-avatar" aria-hidden="true">
      {person.name.slice(0, 1).toUpperCase()}
      {showStatus && <span className={`chat-status ${person.online ? "chat-status-online" : ""}`} />}
    </span>
  );
}
