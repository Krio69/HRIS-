import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";

function Scorecard({ month, employeeName }) {
  const snapshot = month.snapshot;
  const calculation = snapshot?.calculation;
  if (!calculation) return null;
  return (
    <article className="scorecard-print panel" data-scorecard={month.calendar_month_id}>
      <div className="border-b-2 border-slate-800 pb-4 text-center">
        <p className="text-xs font-bold uppercase tracking-widest">Nepal Realistic Solution</p>
        <h2 className="mt-2 text-xl font-bold">Monthly Work Evaluation Sheet</h2>
        <p className="mt-1">{month.name} {month.bs_year}</p>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
        <dt className="font-semibold">Employee</dt><dd>{employeeName}</dd>
        <dt className="font-semibold">Review date</dt><dd>{month.review_date || "—"}</dd>
      </dl>
      <table className="mt-5 w-full border-collapse text-sm">
        <thead>
          <tr><th className="border border-slate-400 p-2 text-left">Evaluation area</th><th className="border border-slate-400 p-2">Calculation / input</th><th className="border border-slate-400 p-2">Score</th></tr>
        </thead>
        <tbody>
          <tr>
            <td className="border border-slate-400 p-2">Work Plan</td>
            <td className="border border-slate-400 p-2 text-center">{calculation.work_plan.numerator} approved ÷ {calculation.work_plan.denominator} planned × {calculation.work_plan.weight}</td>
            <td className="border border-slate-400 p-2 text-center">{calculation.work_plan.score}</td>
          </tr>
          <tr>
            <td className="border border-slate-400 p-2">Time Commitment</td>
            <td className="border border-slate-400 p-2 text-center">{calculation.time_commitment.present_days} present ÷ {calculation.time_commitment.working_days} working days × {calculation.time_commitment.weight}</td>
            <td className="border border-slate-400 p-2 text-center">{calculation.time_commitment.score}</td>
          </tr>
          <tr><td className="border border-slate-400 p-2">Innovative Contributions</td><td className="border border-slate-400 p-2 text-center">Supervisor-entered</td><td className="border border-slate-400 p-2 text-center">{calculation.innovation.score}</td></tr>
          <tr><td className="border border-slate-400 p-2">Teamwork and Initiative</td><td className="border border-slate-400 p-2 text-center">Supervisor-entered</td><td className="border border-slate-400 p-2 text-center">{calculation.teamwork.score}</td></tr>
        </tbody>
        <tfoot>
          <tr><th className="border border-slate-400 p-2 text-left" colSpan="2">Final score</th><th className="border border-slate-400 p-2">{month.total_score} · Grade {month.grade}</th></tr>
        </tfoot>
      </table>
      {month.supervisor_comment && (
        <div className="mt-5">
          <h3 className="font-semibold">Supervisor comment</h3>
          <p className="mt-1 whitespace-pre-wrap text-sm">{month.supervisor_comment}</p>
        </div>
      )}
      <div className="mt-10 grid grid-cols-2 gap-8 text-center text-sm">
        <div className="border-t border-slate-500 pt-2">Employee signature</div>
        <div className="border-t border-slate-500 pt-2">Supervisor signature</div>
      </div>
    </article>
  );
}

export default function MyPerformancePage({ user }) {
  const [report, setReport] = useState({ years: [] });
  const [printingMonthId, setPrintingMonthId] = useState(null);
  const [printingYear, setPrintingYear] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/evaluations/performance/")
      .then(setReport)
      .catch((requestError) => setError(requestError.message));
  }, []);

  useEffect(() => {
    if (!printingMonthId && !printingYear) return undefined;
    const afterPrint = () => {
      setPrintingMonthId(null);
      setPrintingYear(null);
    };
    window.addEventListener("afterprint", afterPrint);
    window.print();
    return () => window.removeEventListener("afterprint", afterPrint);
  }, [printingMonthId, printingYear]);

  const employeeName = [user.first_name, user.last_name].filter(Boolean).join(" ") || user.username;
  const printableMonth = report.years
    .flatMap((year) => year.months)
    .find((month) => month.calendar_month_id === printingMonthId);
  const printableYear = report.years.find((year) => year.bs_year === printingYear);
  const isPrinting = Boolean(printingMonthId || printingYear);

  return (
    <div className="space-y-6">
      <PageHeader
        icon="award"
        eyebrow="Employee workspace"
        title="My Performance"
        description="View final monthly scores, quarterly averages, and your annual summary."
        className={isPrinting ? "screen-only" : ""}
      />

      {error && <p className="error-message screen-only" role="alert">{error}</p>}

      {report.years.map((year) => (
        <section className={`panel ${isPrinting ? "screen-only" : ""}`} key={year.bs_year}>
          <h3 className="text-xl font-semibold">Nepali year {year.bs_year}</h3>
          <button className="button-small mt-3" type="button" onClick={() => setPrintingYear(year.bs_year)}>
            Print full-year PDF pack
          </button>
          <div className="mt-4 overflow-x-auto">
            <table className="data-table w-full min-w-[560px] border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-slate-600">
                  <th className="p-2">Period</th><th className="p-2">Status</th><th className="p-2">Score</th><th className="p-2">Grade</th><th className="p-2">Scorecard</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {year.months.map((month) => (
                  <tr key={month.calendar_month_id}>
                    <td className="p-2">{month.name}</td>
                    <td className="p-2"><StatusBadge status={month.status} /></td>
                    <td className="p-2">{month.total_score ?? "—"}</td>
                    <td className="p-2">{month.grade ?? "—"}</td>
                    <td className="p-2">
                      {month.status === "final" && (
                        <button className="button-small" type="button" onClick={() => setPrintingMonthId(month.calendar_month_id)}>
                          Print / Save as PDF
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
                {year.quarters.map((quarter) => (
                  <tr className="bg-tint font-semibold" key={`q-${quarter.quarter}`}>
                    <td className="p-2">Quarter {quarter.quarter}</td>
                    <td className="p-2"><StatusBadge status={quarter.status} /></td>
                    <td className="p-2">{quarter.average_score ?? "—"}</td>
                    <td className="p-2">{quarter.grade ?? "—"}</td>
                    <td className="p-2">—</td>
                  </tr>
                ))}
                <tr className="bg-accent-soft font-bold">
                  <td className="p-2">Annual average</td>
                  <td className="p-2"><StatusBadge status={year.annual.status} /></td>
                  <td className="p-2">{year.annual.average_score ?? "—"}</td>
                  <td className="p-2">{year.annual.grade ?? "—"}</td>
                  <td className="p-2">—</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      ))}

      {report.years.length === 0 && !error && (
        <p className={`panel text-slate-600 ${isPrinting ? "screen-only" : ""}`}>No Nepali calendar months are available yet.</p>
      )}
      {printableMonth && (
        <div className="print-only">
          <Scorecard month={printableMonth} employeeName={employeeName} />
        </div>
      )}
      {printableYear && (
        <div className="print-only year-pack">
          <section className="scorecard-print year-pack-summary">
            <header className="border-b-2 border-slate-800 pb-4 text-center">
              <p className="text-xs font-bold uppercase tracking-widest">Nepal Realistic Solution</p>
              <h2 className="mt-2 text-xl font-bold">Full-Year Work Evaluation Pack</h2>
              <p className="mt-1">Nepali year {printableYear.bs_year} · {employeeName}</p>
            </header>
            <table className="mt-5 w-full border-collapse text-sm">
              <thead><tr><th className="border border-slate-400 p-2 text-left">Period</th><th className="border border-slate-400 p-2">Status</th><th className="border border-slate-400 p-2">Score</th><th className="border border-slate-400 p-2">Grade</th></tr></thead>
              <tbody>
                {printableYear.months.map((month) => (
                  <tr key={month.calendar_month_id}><td className="border border-slate-400 p-2">{month.name}</td><td className="border border-slate-400 p-2">{month.status.replaceAll("_", " ")}</td><td className="border border-slate-400 p-2">{month.total_score ?? "—"}</td><td className="border border-slate-400 p-2">{month.grade ?? "—"}</td></tr>
                ))}
                {printableYear.quarters.map((quarter) => (
                  <tr key={`print-q-${quarter.quarter}`}><td className="border border-slate-400 p-2">Quarter {quarter.quarter}</td><td className="border border-slate-400 p-2">{quarter.status.replaceAll("_", " ")}</td><td className="border border-slate-400 p-2">{quarter.average_score ?? "—"}</td><td className="border border-slate-400 p-2">{quarter.grade ?? "—"}</td></tr>
                ))}
                <tr className="font-bold"><td className="border border-slate-400 p-2">Annual average</td><td className="border border-slate-400 p-2">{printableYear.annual.status.replaceAll("_", " ")}</td><td className="border border-slate-400 p-2">{printableYear.annual.average_score ?? "—"}</td><td className="border border-slate-400 p-2">{printableYear.annual.grade ?? "—"}</td></tr>
              </tbody>
            </table>
          </section>
          {printableYear.months.filter((month) => month.status === "final").map((month) => (
            <Scorecard key={month.calendar_month_id} month={month} employeeName={employeeName} />
          ))}
        </div>
      )}
      <p className={`text-xs text-slate-500 ${isPrinting ? "screen-only" : ""}`}>
        To create a PDF, choose “Save as PDF” in your browser’s print dialog.
      </p>
    </div>
  );
}
