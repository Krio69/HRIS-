import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";

const fields = [
  ["work_plan_weight", "Work Plan weight"],
  ["time_commitment_weight", "Time Commitment weight"],
  ["innovation_weight", "Innovation weight"],
  ["teamwork_weight", "Teamwork weight"],
  ["half_day_leave_factor", "Half-day leave factor"],
  ["grade_a_minimum", "Grade A minimum"],
  ["grade_b_minimum", "Grade B minimum"],
  ["grade_c_minimum", "Grade C minimum"],
  ["rounding_precision", "Rounding precision"],
  ["weekly_task_limit", "Weekly task limit"],
];

export default function EvaluationSettingsPage() {
  const [configs, setConfigs] = useState([]);
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    const result = await api("/api/evaluations/configuration/");
    setConfigs(result);
    if (result.length) {
      const current = result[0];
      setForm({
        ...Object.fromEntries(fields.map(([key]) => [key, String(current[key])])),
        effective_from: "",
        employees_can_view_provisional: current.employees_can_view_provisional,
      });
    }
  }

  useEffect(() => {
    load().catch((requestError) => setError(requestError.message));
  }, []);

  function updateField(key, value) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function createVersion(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const payload = {
        ...form,
        ...Object.fromEntries(fields.map(([key]) => [key, Number(form[key])])),
      };
      await api("/api/evaluations/configuration/", {
        method: "POST",
        successToast: "New evaluation settings version created.",
        body: JSON.stringify(payload),
      });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon="sliders"
        eyebrow="Administration"
        title="Evaluation settings"
        description="Settings are effective-dated versions. Existing versions cannot be edited or deleted."
      />
      {error && <p className="error-message" role="alert">{error}</p>}
      {form && (
        <form className="panel space-y-4" onSubmit={createVersion}>
          <h3 className="font-semibold">Create a new version</h3>
          <label className="field-label">
            Effective from
            <input className="field-input" type="date" required value={form.effective_from} onChange={(event) => updateField("effective_from", event.target.value)} />
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            {fields.map(([key, label]) => (
              <label className="field-label" key={key}>
                {label}
                <input className="field-input" type="number" step={key.includes("weight") || key.includes("factor") || key.includes("minimum") ? "0.01" : "1"} min="0" required value={form[key]} onChange={(event) => updateField(key, event.target.value)} />
              </label>
            ))}
          </div>
          <label className="flex min-h-11 items-center gap-3 text-sm font-medium">
            <input type="checkbox" checked={form.employees_can_view_provisional} onChange={(event) => updateField("employees_can_view_provisional", event.target.checked)} />
            Employees may view provisional scores
          </label>
          <button className="button-primary" type="submit" disabled={busy}>
            {busy ? "Creating…" : "Create settings version"}
          </button>
        </form>
      )}
      <section className="panel">
        <h3 className="font-semibold">Previous versions</h3>
        <div className="mt-3 overflow-x-auto">
          <table className="data-table w-full min-w-[760px] text-left text-sm">
            <thead><tr className="border-b text-slate-600"><th className="p-2">Effective from</th><th className="p-2">Weights (Work / Time / Innovation / Teamwork)</th><th className="p-2">Grade bands</th><th className="p-2">Weekly task limit</th><th className="p-2">Provisional visible</th></tr></thead>
            <tbody>{configs.map((config) => (
              <tr className="border-b border-slate-100" key={config.id}>
                <td className="p-2">{config.effective_from}</td>
                <td className="p-2">{config.work_plan_weight} / {config.time_commitment_weight} / {config.innovation_weight} / {config.teamwork_weight}</td>
                <td className="p-2">A {config.grade_a_minimum} · B {config.grade_b_minimum} · C {config.grade_c_minimum}</td>
                <td className="p-2">{config.weekly_task_limit}</td>
                <td className="p-2">{config.employees_can_view_provisional ? "Yes" : "No"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
