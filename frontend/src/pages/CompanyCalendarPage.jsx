import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import { confirmAction } from "../components/dialogs.js";

const weekdays = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const typeLabels = { working: "Working day", weekend: "Weekly weekend", holiday: "Company holiday" };
// Tithis that people look for first are shown in bold.
const keyTithis = ["Ekadashi", "Purnima", "Aunsi"];
const emptyForm = { id: null, ad_date: "", name: "", notes: "" };

function formatAdDate(value, options) {
  // Calendar dates have no time zone, so format them in UTC to avoid shifting a day.
  return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", ...options })
    .format(new Date(`${value}T00:00:00Z`));
}

const shortDate = (value) => formatAdDate(value, { day: "numeric", month: "short" });
const longDate = (value) => formatAdDate(value, {
  weekday: "long", day: "numeric", month: "long", year: "numeric",
});

function buildWeeks(days) {
  const cells = [...Array(days[0]?.weekday || 0).fill(null), ...days];
  while (cells.length % 7) cells.push(null);
  return Array.from({ length: cells.length / 7 }, (_, index) => cells.slice(index * 7, index * 7 + 7));
}

function DayCell({ day, isToday }) {
  if (!day) return <td className="calendar-cell calendar-cell-empty" />;
  return (
    <td
      className={`calendar-cell calendar-${day.day_type} ${isToday ? "calendar-today" : ""}`}
      aria-current={isToday ? "date" : undefined}
      title={day.holiday?.notes || undefined}
    >
      <span className="calendar-cell-dates">
        <span className="calendar-bs-day">{day.bs_day}</span>
        <time className="calendar-ad-day" dateTime={day.ad_date}>{shortDate(day.ad_date)}</time>
      </span>
      <span className="sr-only">
        {typeLabels[day.day_type]}
        {day.holiday && day.is_weekend ? ", also a weekly weekend" : ""}
      </span>
      {isToday && <span className="calendar-today-label">Today</span>}
      {day.holiday && <span className="calendar-holiday-name">{day.holiday.name}</span>}
      {day.tithi && (
        <span className={`calendar-tithi ${keyTithis.includes(day.tithi) ? "calendar-tithi-key" : ""}`}>{day.tithi}</span>
      )}
    </td>
  );
}

export default function CompanyCalendarPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [form, setForm] = useState(null);
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const latestRequest = useRef(0);

  const load = useCallback(async (monthId) => {
    const request = latestRequest.current + 1;
    latestRequest.current = request;
    setLoading(true);
    try {
      const result = await api(monthId ? `/api/calendar/months/${monthId}/` : "/api/calendar/");
      if (request !== latestRequest.current) return;
      setData(result);
      setError("");
    } catch (requestError) {
      if (request === latestRequest.current) setError(requestError.message);
    } finally {
      if (request === latestRequest.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function saveHoliday(event) {
    event.preventDefault();
    setSaving(true);
    setFormError("");
    const { id, ...values } = form;
    try {
      await api(id ? `/api/calendar/holidays/${id}/` : "/api/calendar/holidays/", {
        method: id ? "PATCH" : "POST",
        body: JSON.stringify(values),
        successToast: id ? "Holiday updated." : "Holiday added.",
      });
      setForm(null);
      await load(data.month.id);
    } catch (requestError) {
      setFormError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  async function removeHoliday(holiday) {
    const confirmed = await confirmAction({
      title: "Remove holiday?",
      message: `"${holiday.name}" on ${longDate(holiday.ad_date)} will be removed from the company calendar.`,
      confirmLabel: "Remove holiday",
      danger: true,
    });
    if (!confirmed) return;
    try {
      await api(`/api/calendar/holidays/${holiday.id}/`, {
        method: "DELETE",
        successToast: "Holiday removed.",
      });
      await load(data.month.id);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  function openForm(values) {
    setFormError("");
    setForm(values);
  }

  if (!data) {
    return error ? (
      <section className="panel space-y-3">
        <p className="error-message" role="alert">{error}</p>
        <button className="button-small" type="button" onClick={() => load()}>Try again</button>
      </section>
    ) : (
      <section className="panel" role="status">
        <span className="sr-only">Loading company calendar…</span>
        <div className="loading-skeleton h-8 w-56" />
        <div className="loading-skeleton mt-4 h-96 w-full" />
      </section>
    );
  }

  if (!data.month) {
    return (
      <section className="panel">
        <h2 className="text-2xl font-semibold">Company Calendar</h2>
        <p className="mt-2 text-slate-600">No calendar has been set up yet. Ask your administrator to load the company calendar.</p>
      </section>
    );
  }

  const { month, months, days, today, upcoming_holidays: upcoming, can_manage: canManage } = data;
  const position = months.findIndex((item) => item.id === month.id);
  const currentMonth = months.find((item) => item.ad_start <= today && today <= item.ad_end);
  const monthHolidays = days.filter((day) => day.holiday);
  const workingDays = days.filter((day) => day.day_type === "working").length;

  return (
    <div className="space-y-6">
      <PageHeader
        icon="calendar"
        eyebrow="NRS"
        title="Company Calendar"
        description="Working week: Sunday to Friday. Saturday is the weekly weekend."
      >
        {canManage && (
          <button className="button-primary" type="button" onClick={() => openForm(emptyForm)}>Add holiday</button>
        )}
      </PageHeader>

      {error && <p className="error-message" role="alert">{error}</p>}

      {form && (
        <form className="panel space-y-4" onSubmit={saveHoliday}>
          <h3 className="text-lg font-semibold">{form.id ? "Edit holiday" : "Add holiday"}</h3>
          {formError && <p className="error-message" role="alert">{formError}</p>}
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="field-label">
              AD date
              <input
                className="field-input"
                type="date"
                required
                min={months[0].ad_start}
                max={months[months.length - 1].ad_end}
                value={form.ad_date}
                onChange={(event) => setForm({ ...form, ad_date: event.target.value })}
              />
            </label>
            <label className="field-label">
              Holiday name
              <input
                className="field-input"
                required
                maxLength="120"
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
              />
            </label>
            <label className="field-label">
              Description (optional)
              <input
                className="field-input"
                maxLength="250"
                value={form.notes}
                onChange={(event) => setForm({ ...form, notes: event.target.value })}
              />
            </label>
          </div>
          <div className="flex flex-wrap gap-3">
            <button className="button-primary" type="submit" disabled={saving}>{saving ? "Saving…" : "Save holiday"}</button>
            <button className="button-secondary" type="button" disabled={saving} onClick={() => setForm(null)}>Cancel</button>
          </div>
        </form>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_17rem]">
        <section className="panel min-w-0" aria-busy={loading}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div aria-live="polite">
              <h3 className="text-xl font-semibold">{month.name} {month.bs_year} BS</h3>
              <p className="text-sm text-slate-600">
                {formatAdDate(month.ad_start, { day: "numeric", month: "long", year: "numeric" })}
                {" – "}
                {formatAdDate(month.ad_end, { day: "numeric", month: "long", year: "numeric" })}
                {" · "}{workingDays} working days
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button className="button-small" type="button" disabled={position <= 0} onClick={() => load(months[position - 1].id)}>Previous month</button>
              {currentMonth && currentMonth.id !== month.id && (
                <button className="button-small" type="button" onClick={() => load(currentMonth.id)}>Today</button>
              )}
              <button className="button-small" type="button" disabled={position >= months.length - 1} onClick={() => load(months[position + 1].id)}>Next month</button>
            </div>
          </div>

          <table className={`calendar-grid ${loading ? "opacity-60" : ""}`}>
            <caption className="sr-only">{month.name} {month.bs_year} with AD dates</caption>
            <thead>
              <tr>
                {weekdays.map((name) => (
                  <th scope="col" key={name} abbr={name}>{name.slice(0, 3)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {buildWeeks(days).map((week, index) => (
                <tr key={week.find(Boolean)?.ad_date || index}>
                  {week.map((day, column) => (
                    <DayCell day={day} isToday={day?.ad_date === today} key={day?.ad_date || `empty-${column}`} />
                  ))}
                </tr>
              ))}
            </tbody>
          </table>

          <ul className="calendar-legend" aria-label="Calendar legend">
            <li><span className="calendar-swatch calendar-working" aria-hidden="true" />Working day</li>
            <li><span className="calendar-swatch calendar-weekend" aria-hidden="true" />Weekly weekend</li>
            <li><span className="calendar-swatch calendar-holiday" aria-hidden="true" />Company holiday</li>
            <li><span className="calendar-swatch calendar-today" aria-hidden="true" />Today</li>
          </ul>
        </section>

        <div className="space-y-6">
          <section className="panel">
            <h3 className="font-semibold">Holidays this month</h3>
            {monthHolidays.length === 0 ? (
              <p className="mt-2 text-sm text-slate-500">No company holidays this month.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {monthHolidays.map(({ holiday, bs_day: bsDay, tithi }) => (
                  <li className="holiday-item" key={holiday.id}>
                    <p className="font-semibold">{holiday.name}</p>
                    <p className="text-sm text-slate-600">{month.name} {bsDay} · {longDate(holiday.ad_date)}{tithi && ` · ${tithi}`}</p>
                    {holiday.notes && <p className="mt-1 text-sm text-slate-500">{holiday.notes}</p>}
                    {canManage && (
                      <div className="mt-2 flex gap-2">
                        <button className="button-small" type="button" aria-label={`Edit ${holiday.name}, ${longDate(holiday.ad_date)}`} onClick={() => openForm(holiday)}>Edit</button>
                        <button className="button-small" type="button" aria-label={`Remove ${holiday.name}, ${longDate(holiday.ad_date)}`} onClick={() => removeHoliday(holiday)}>Remove</button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="panel">
            <h3 className="font-semibold">Upcoming holidays</h3>
            {upcoming.length === 0 ? (
              <p className="mt-2 text-sm text-slate-500">No upcoming holidays are stored.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {upcoming.map((day) => (
                  <li className="holiday-item" key={day.ad_date}>
                    <p className="font-semibold">{day.holiday.name}</p>
                    <p className="text-sm text-slate-600">{day.bs_month} {day.bs_day}, {day.bs_year} · {longDate(day.ad_date)}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
