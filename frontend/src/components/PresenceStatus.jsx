export default function PresenceStatus({ online }) {
  return (
    <span className={`presence-status ${online ? "presence-status-online" : "presence-status-offline"}`}>
      <span className="presence-dot" aria-hidden="true" />
      {online ? "Online" : "Offline"}
    </span>
  );
}
