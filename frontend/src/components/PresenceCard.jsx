import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import PresenceStatus from "./PresenceStatus.jsx";
import { formatDuration, formatPresenceDate, formatPresenceTime } from "./presenceFormat.js";
import { notifyToast } from "./toasts.js";
import Icon from "./Icon.jsx";

function Moment({ label, value, tone }) {
  return (
    <div className={`time-tile time-tile-${tone}`}>
      <dt className="text-sm text-slate-500">{label}</dt>
      <dd className="mt-1 text-xl font-bold tabular-nums">{value ? formatPresenceTime(value) : "—"}</dd>
      {value && <dd className="text-sm text-slate-600">{formatPresenceDate(value)}</dd>}
    </div>
  );
}

export default function PresenceCard({ showHistory = false }) {
  const [presence, setPresence] = useState(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      setPresence(await api("/api/presence/me/"));
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function record(path, successToast) {
    setSaving(true);
    setError("");
    try {
      setPresence(await api(path, { method: "POST", body: "{}", successToast }));
    } catch (requestError) {
      // The status may have changed in another tab, so show the server's version.
      await load();
      setError(requestError.message);
      notifyToast(requestError.message, "error");
    } finally {
      setSaving(false);
    }
  }

  if (!presence) {
    return (
      <section className="panel" aria-label="Online check-in">
        {error ? (
          <div className="flex flex-wrap items-center gap-3">
            <p className="error-message" role="alert">{error}</p>
            <button className="button-small" type="button" onClick={load}>Try again</button>
          </div>
        ) : (
          <div role="status">
            <span className="sr-only">Loading your online status…</span>
            <div className="loading-skeleton h-6 w-40" />
            <div className="loading-skeleton mt-4 h-16 w-full" />
          </div>
        )}
      </section>
    );
  }

  const online = presence.status === "online";
  const { session, history } = presence;

  return (
    <>
      <section className={`panel presence-card space-y-5 ${online ? "presence-card-online" : ""}`} aria-label="Online check-in">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <span className="presence-orb"><Icon name="activity" className="h-7 w-7" /></span>
          <div className="min-w-0 flex-1 basis-60">
            <div className="flex flex-wrap items-center gap-3">
              <h3 className="text-lg font-semibold">Online check-in</h3>
              <span aria-live="polite"><PresenceStatus online={online} /></span>
            </div>
            <p className="mt-1 text-sm text-slate-600">
              Shows Human Resources when you are online. It does not record official attendance.
            </p>
          </div>
          {online ? (
            <button
              className="presence-button presence-button-out"
              type="button"
              disabled={saving}
              onClick={() => record("/api/presence/check-out/", "You have checked out.")}
            >
              {saving ? "Checking out…" : "I'm Checking Out"}
            </button>
          ) : (
            <button
              className="presence-button presence-button-in"
              type="button"
              disabled={saving}
              onClick={() => record("/api/presence/check-in/", "You are now online.")}
            >
              {saving ? "Checking in…" : "I'm Online"}
            </button>
          )}
        </div>
        {error && <p className="error-message" role="alert">{error}</p>}
        {session ? (
          <dl className="grid gap-3 sm:grid-cols-3">
            <Moment label={online ? "Checked in" : "Last check-in"} value={session.checked_in_at} tone="in" />
            <Moment label={online ? "Check-out" : "Last check-out"} value={session.checked_out_at} tone="out" />
            <div className="time-tile time-tile-duration">
              <dt className="text-sm text-slate-500">Session duration</dt>
              <dd className={`mt-1 font-bold tabular-nums ${online ? "text-base" : "text-xl"}`}>
                {online ? "Shown after check-out" : formatDuration(session.duration_seconds)}
              </dd>
            </div>
          </dl>
        ) : (
          <p className="text-sm text-slate-500">You have not checked in yet.</p>
        )}
      </section>

      {showHistory && (
        <section className="panel">
          <h3 className="text-lg font-semibold">My recent sessions</h3>
          {history.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">Your check-ins will be listed here.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="data-table w-full min-w-[560px] text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3">Date</th>
                    <th className="py-2 pr-3">Check-in</th>
                    <th className="py-2 pr-3">Check-out</th>
                    <th className="py-2">Duration</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((item) => (
                    <tr className="border-b border-slate-100" key={item.id}>
                      <td className="py-2 pr-3">{formatPresenceDate(item.checked_in_at)}</td>
                      <td className="py-2 pr-3">{formatPresenceTime(item.checked_in_at)}</td>
                      <td className="py-2 pr-3">
                        {item.is_online ? "Still online" : formatPresenceTime(item.checked_out_at)}
                      </td>
                      <td className="py-2">{formatDuration(item.duration_seconds)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </>
  );
}
