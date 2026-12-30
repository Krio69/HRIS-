const tones = {
  success: ["active", "approved", "present", "final", "ready", "complete", "completed", "verified", "yes", "online", "entered"],
  warning: ["pending", "pending_review", "waiting", "provisional", "half_day", "on_hold", "needs_changes", "changes_requested", "redo", "missing", "in_review", "not_verified"],
  danger: ["absent", "rejected", "isnt_satisfactory", "inactive"],
  info: ["submitted", "in_progress", "reviewed", "holiday", "postponed"],
  accent: ["sick_leave", "full_day_leave", "leave"],
};

/** One meaning per colour across the product; unknown statuses stay neutral. */
export function statusTone(status) {
  const key = String(status || "").toLowerCase().replaceAll(" ", "_");
  return Object.keys(tones).find((tone) => tones[tone].includes(key)) || "neutral";
}

export default function StatusBadge({ status, tone, children, ...attributes }) {
  return (
    <span className={`badge badge-${tone || statusTone(status)}`} {...attributes}>
      <span className="badge-dot" aria-hidden="true" />
      <span className="badge-label">{children || String(status).replaceAll("_", " ")}</span>
    </span>
  );
}
