import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { notifyToast } from "../components/toasts.js";

const eventTitles = {
  review_requested: "Review requested",
  review_done: "Review completed",
  review_reminder: "Review reminder",
  review_escalation: "Review follow-up",
  attendance_reminder: "Attendance reminder",
  leave_submitted: "Leave request submitted",
  leave_decided: "Leave request updated",
  leave_cancelled: "Leave request cancelled",
  daily_work_submitted: "Daily work submitted",
  daily_work_reviewed: "Daily work reviewed",
  presence_checked_in: "Employee online",
  presence_checked_out: "Employee checked out",
};

function formatTime(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export default function NotificationCenter({ onNavigate = () => {} }) {
  const [notifications, setNotifications] = useState([]);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [preferences, setPreferences] = useState(null);
  const [preferencesOpen, setPreferencesOpen] = useState(false);
  const [preferenceError, setPreferenceError] = useState("");
  const [preferenceSaving, setPreferenceSaving] = useState("");
  const [markingAllRead, setMarkingAllRead] = useState(false);
  const [badgePulsing, setBadgePulsing] = useState(false);
  const panelRef = useRef(null);
  const triggerRef = useRef(null);
  const previousUnread = useRef(null);
  const pulseTimer = useRef(null);

  const loadNotifications = useCallback(async (showLoading = false) => {
    if (showLoading) setLoading(true);
    try {
      const result = await api("/api/notifications/");
      const unread = result.filter((item) => !item.read_at).length;
      if (previousUnread.current !== null && unread > previousUnread.current) {
        setBadgePulsing(true);
        clearTimeout(pulseTimer.current);
        pulseTimer.current = setTimeout(() => setBadgePulsing(false), 650);
      }
      previousUnread.current = unread;
      setNotifications(result);
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      if (showLoading) setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadNotifications(true);
    api("/api/notifications/preferences/")
      .then(setPreferences)
      .catch((requestError) => setPreferenceError(requestError.message));
    const timer = setInterval(() => loadNotifications(), 30000);
    return () => {
      clearInterval(timer);
      clearTimeout(pulseTimer.current);
    };
  }, [loadNotifications]);

  useEffect(() => {
    if (!open) return undefined;
    function handlePointerDown(event) {
      if (panelRef.current && !panelRef.current.contains(event.target)) setOpen(false);
    }
    function handleKeyDown(event) {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    }
    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  async function markRead(item) {
    try {
      const updated = await api(`/api/notifications/${item.id}/read/`, {
        method: "POST",
        body: "{}",
      });
      setNotifications((current) => current.map((notice) => (
        notice.id === item.id ? updated : notice
      )));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function markAllRead() {
    const unread = notifications.filter((item) => !item.read_at);
    if (!unread.length) return;
    setError("");
    setMarkingAllRead(true);
    try {
      const results = await Promise.allSettled(unread.map((item) => api(
        `/api/notifications/${item.id}/read/`,
        { method: "POST", body: "{}" },
      )));
      const updates = new Map();
      results.forEach((result, index) => {
        if (result.status === "fulfilled") updates.set(unread[index].id, result.value);
      });
      setNotifications((current) => current.map((item) => updates.get(item.id) || item));
      const failures = results.filter((result) => result.status === "rejected").length;
      if (failures) {
        setError("Some notifications could not be marked as read. Please try again.");
      } else {
        notifyToast("All notifications marked as read.", "success");
      }
    } finally {
      setMarkingAllRead(false);
    }
  }

  async function updatePreference(field, value) {
    setPreferenceSaving(field);
    setPreferenceError("");
    try {
      const updated = await api("/api/notifications/preferences/", {
        method: "PATCH",
        body: JSON.stringify({ [field]: value }),
      });
      setPreferences(updated);
      notifyToast("Notification preference saved.", "success");
    } catch (requestError) {
      setPreferenceError(requestError.message);
    } finally {
      setPreferenceSaving("");
    }
  }

  function openNotification(item) {
    if (item.target_url && item.target_url.startsWith("/") && !item.target_url.startsWith("//")) {
      onNavigate(item.target_url);
      setOpen(false);
    }
    if (!item.read_at) markRead(item);
  }

  const unreadCount = notifications.filter((item) => !item.read_at).length;

  return (
    <div className="notification-anchor" ref={panelRef}>
      <button
        ref={triggerRef}
        className="notification-trigger"
        type="button"
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-controls="notification-panel"
        aria-label={`Notifications, ${unreadCount} unread`}
        onClick={() => setOpen((value) => !value)}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true" className={`notification-bell ${badgePulsing ? "notification-bell-pulse" : ""}`}>
          <path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" />
        </svg>
        <span className="notification-trigger-label">Notifications</span>
        {unreadCount > 0 && (
          <span key={unreadCount} className={`notification-count ${badgePulsing ? "notification-count-pulse" : ""}`}>
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>
      {open && (
        <section className="notification-panel" id="notification-panel" role="dialog" aria-label="Notifications">
          <div className="notification-panel-heading">
            <div>
              <h2 className="text-base font-semibold">Notifications</h2>
              <p className="mt-0.5 text-xs text-slate-500">
                {unreadCount ? `${unreadCount} unread` : "You're all caught up"}
              </p>
            </div>
            <button
              className="notification-text-action"
              type="button"
              disabled={!unreadCount || markingAllRead}
              onClick={markAllRead}
            >
              {markingAllRead ? "Marking…" : "Mark all read"}
            </button>
          </div>
          {error && <p className="error-message mx-3 mt-3" role="alert">{error}</p>}
          <div className="notification-toolbar">
            <button className="notification-text-action" type="button" onClick={() => loadNotifications(true)}>
              Refresh
            </button>
            <button
              className="notification-text-action"
              type="button"
              aria-expanded={preferencesOpen}
              onClick={() => setPreferencesOpen((current) => !current)}
            >
              Email preferences
            </button>
          </div>
          {preferencesOpen && (
            <div className="notification-preferences">
              {preferenceError && <p className="error-message mb-2" role="alert">{preferenceError}</p>}
              {preferences ? [
                ["task_reviews", "Task reviews"],
                ["leave_updates", "Leave updates"],
                ["daily_work_updates", "Daily work updates"],
                ["attendance_reminders", "Attendance reminders"],
              ].map(([field, label]) => (
                <label className="notification-preference" key={field}>
                  <span>{label}</span>
                  <input
                    type="checkbox"
                    checked={Boolean(preferences[field])}
                    disabled={preferenceSaving === field}
                    onChange={(event) => updatePreference(field, event.target.checked)}
                  />
                </label>
              )) : (
                <p className="text-sm text-slate-500">Email preferences are unavailable.</p>
              )}
            </div>
          )}
          <ul className="notification-list" aria-label="Recent notifications">
            {loading ? (
              <li className="notification-loading" role="status" aria-label="Loading notifications">
                <span className="sr-only">Loading notifications…</span>
                {[0, 1, 2].map((item) => (
                  <span className="notification-skeleton-row" key={item}>
                    <span className="loading-skeleton notification-skeleton-title" />
                    <span className="loading-skeleton notification-skeleton-message" />
                  </span>
                ))}
              </li>
            ) : notifications.length ? notifications.map((item) => (
              <li className={`notification-item ${item.read_at ? "notification-read" : "notification-unread"}`} key={item.id}>
                <button className="notification-content" type="button" onClick={() => openNotification(item)}>
                  <span className="notification-item-heading">
                    <span className="notification-dot" aria-hidden="true" />
                    <span className="font-semibold">{eventTitles[item.event] || "HRIS update"}</span>
                  </span>
                  <span className="notification-message">{item.message}</span>
                  <time className="notification-time" dateTime={item.created_at}>
                    {formatTime(item.created_at)}
                  </time>
                </button>
                {!item.read_at && (
                  <button
                    className="notification-read-action"
                    type="button"
                    onClick={() => markRead(item)}
                    aria-label="Mark notification as read"
                  >
                    Mark read
                  </button>
                )}
              </li>
            )) : (
              <li className="notification-empty">
                {error ? "Notifications couldn't be loaded." : "No notifications yet."}
              </li>
            )}
          </ul>
        </section>
      )}
    </div>
  );
}
