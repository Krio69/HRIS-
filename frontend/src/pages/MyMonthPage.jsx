import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";

const focusAreas = [
  ["consulting", "Consulting"],
  ["organization", "Organization"],
  ["accounts", "Accounts"],
  ["administration", "Administration"],
  ["legal", "Legal"],
  ["finance", "Finance"],
  ["research_development", "Research and Development"],
  ["marketing_sales", "Marketing and Sales"],
  ["human_resource", "Human Resource"],
  ["digital_marketing", "Digital Marketing"],
  ["others", "Others"],
];

export default function MyMonthPage() {
  const [months, setMonths] = useState([]);
  const [monthId, setMonthId] = useState("");
  const [plan, setPlan] = useState(null);
  const [focus, setFocus] = useState({ area: "consulting", custom_area: "" });
  const [todo, setTodo] = useState("");
  const [initiative, setInitiative] = useState({ title: "", description: "" });
  const [goal, setGoal] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/planning/calendar-months/")
      .then((result) => {
        setMonths(result);
        if (result.length) setMonthId(String(result[0].id));
      })
      .catch((requestError) => setError(requestError.message));
  }, []);

  useEffect(() => {
    if (!monthId) return;
    setPlan(null);
    setError("");
    api(`/api/planning/monthly-plans/?calendar_month=${monthId}`)
      .then((result) => {
        const selected = result[0] || null;
        setPlan(selected);
        setGoal(selected?.goal || "");
      })
      .catch((requestError) => setError(requestError.message));
  }, [monthId]);

  async function createPlan() {
    setBusy(true);
    setError("");
    try {
      const created = await api("/api/planning/monthly-plans/", {
        method: "POST",
        body: JSON.stringify({ calendar_month: Number(monthId), goal }),
        successToast: "Monthly plan created.",
      });
      setPlan(created);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveGoal() {
    if (!plan) return;
    try {
      const updated = await api(`/api/planning/monthly-plans/${plan.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ goal }),
        successToast: "Monthly goal saved.",
      });
      setPlan(updated);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function addItem(kind, body, reset) {
    setBusy(true);
    setError("");
    try {
      await api(`/api/planning/monthly-plans/${plan.id}/${kind}/`, {
        method: "POST",
        body: JSON.stringify(body),
        successToast: kind === "focus"
          ? "Monthly focus added."
          : kind === "todos"
            ? "To-do item added."
            : "Initiative added.",
      });
      const [updated] = await api(`/api/planning/monthly-plans/?calendar_month=${monthId}`);
      setPlan(updated);
      reset();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggleTodo(item) {
    try {
      await api(`/api/planning/todo-items/${item.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ is_complete: !item.is_complete }),
        successToast: item.is_complete ? "To-do item reopened." : "To-do item completed.",
      });
      const [updated] = await api(`/api/planning/monthly-plans/?calendar_month=${monthId}`);
      setPlan(updated);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  const selectedMonth = months.find((month) => String(month.id) === monthId);

  return (
    <div className="space-y-6">
      <PageHeader
        icon="target"
        eyebrow="Employee planning"
        title="My Month"
        description="Set your monthly focus, to-do list, and initiatives."
      />

      <section className="panel">
        <label className="field-label max-w-sm">
          Nepali month
          <select className="field-input" value={monthId} onChange={(event) => setMonthId(event.target.value)}>
            {months.map((month) => (
              <option key={month.id} value={month.id}>{month.name} {month.bs_year}</option>
            ))}
          </select>
        </label>
        {selectedMonth && (
          <p className="mt-2 text-sm text-slate-500">
            Calendar dates: {selectedMonth.ad_start} to {selectedMonth.ad_end}
          </p>
        )}
      </section>

      {error && <p className="error-message" role="alert">{error}</p>}

      {!plan && monthId && (
        <section className="panel">
          <h3 className="text-lg font-semibold">Start your monthly plan</h3>
          <label className="field-label mt-4">
            Monthly goal
            <textarea className="field-input min-h-24" value={goal} onChange={(event) => setGoal(event.target.value)} />
          </label>
          <button className="button-primary mt-4" type="button" disabled={busy} onClick={createPlan}>
            {busy ? "Creating…" : "Create monthly plan"}
          </button>
        </section>
      )}

      {plan && (
        <>
          <section className="panel">
            <h3 className="text-lg font-semibold">Monthly goal</h3>
            <label className="field-label mt-3">
              What do you want to accomplish this month?
              <textarea
                className="field-input min-h-24"
                value={goal}
                onChange={(event) => setGoal(event.target.value)}
                onBlur={saveGoal}
              />
            </label>
            <p className="mt-2 text-xs text-slate-500" aria-live="polite">Your goal saves when you leave the field.</p>
          </section>

          <section className="panel">
            <h3 className="text-lg font-semibold">Focus departments</h3>
            <ul className="mt-3 flex flex-wrap gap-2">
              {plan.focus_areas.map((item) => (
                <li className="focus-chip" key={item.id}>
                  {focusAreas.find(([value]) => value === item.area)?.[1]}
                  {item.custom_area ? `: ${item.custom_area}` : ""}
                </li>
              ))}
              {plan.focus_areas.length === 0 && <li className="text-sm text-slate-500">No focus areas added yet.</li>}
            </ul>
            <form
              className="mt-4 grid gap-3 sm:grid-cols-[1fr_1fr_auto]"
              onSubmit={(event) => {
                event.preventDefault();
                addItem("focus", focus, () => setFocus({ area: "consulting", custom_area: "" }));
              }}
            >
              <label className="field-label">
                Focus area
                <select
                  className="field-input"
                  value={focus.area}
                  onChange={(event) => setFocus({ ...focus, area: event.target.value })}
                >
                  {focusAreas.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </label>
              {focus.area === "others" && (
                <label className="field-label">
                  Describe the area
                  <input
                    className="field-input"
                    required
                    value={focus.custom_area}
                    onChange={(event) => setFocus({ ...focus, custom_area: event.target.value })}
                  />
                </label>
              )}
              <button className="button-secondary self-end" type="submit" disabled={busy}>Add focus</button>
            </form>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="panel">
              <h3 className="text-lg font-semibold">To-do list</h3>
              <ul className="mt-3 space-y-3">
                {plan.todo_items.map((item) => (
                  <li key={item.id} className="flex items-start gap-3">
                    <input
                      aria-label={`Mark ${item.description} complete`}
                      className="mt-1 h-5 w-5"
                      type="checkbox"
                      checked={item.is_complete}
                      onChange={() => toggleTodo(item)}
                    />
                    <span className={item.is_complete ? "text-slate-500 line-through" : ""}>{item.description}</span>
                  </li>
                ))}
                {plan.todo_items.length === 0 && <li className="text-sm text-slate-500">No to-do items yet.</li>}
              </ul>
              <form
                className="mt-4 flex flex-col gap-3 sm:flex-row"
                onSubmit={(event) => {
                  event.preventDefault();
                  addItem("todos", { description: todo }, () => setTodo(""));
                }}
              >
                <label className="field-label flex-1">
                  Add a to-do
                  <input className="field-input" required value={todo} onChange={(event) => setTodo(event.target.value)} />
                </label>
                <button className="button-secondary self-end" type="submit" disabled={busy}>Add item</button>
              </form>
            </div>

            <div className="panel">
              <h3 className="text-lg font-semibold">Initiatives</h3>
              <ul className="mt-3 space-y-3">
                {plan.initiatives.map((item) => (
                  <li className="info-tile" key={item.id}>
                    <p className="font-semibold">{item.title}</p>
                    {item.description && <p className="mt-1 text-sm text-slate-600">{item.description}</p>}
                  </li>
                ))}
                {plan.initiatives.length === 0 && <li className="text-sm text-slate-500">No initiatives added yet.</li>}
              </ul>
              <form
                className="mt-4 space-y-3"
                onSubmit={(event) => {
                  event.preventDefault();
                  addItem("initiatives", initiative, () => setInitiative({ title: "", description: "" }));
                }}
              >
                <label className="field-label">
                  Initiative
                  <input
                    className="field-input"
                    required
                    value={initiative.title}
                    onChange={(event) => setInitiative({ ...initiative, title: event.target.value })}
                  />
                </label>
                <label className="field-label">
                  Details
                  <textarea
                    className="field-input min-h-20"
                    value={initiative.description}
                    onChange={(event) => setInitiative({ ...initiative, description: event.target.value })}
                  />
                </label>
                <button className="button-secondary" type="submit" disabled={busy}>Add initiative</button>
              </form>
            </div>
          </section>

          {plan.comments.length > 0 && (
            <section className="panel">
              <h3 className="text-lg font-semibold">Supervisor monthly comments</h3>
              <ul className="mt-3 space-y-3">
                {plan.comments.map((item) => (
                  <li className="border-l-4 border-accent pl-3" key={item.id}>
                    <p>{item.comment}</p>
                    <p className="mt-1 text-sm text-slate-500">{item.author_name} · {item.review_date}</p>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}
