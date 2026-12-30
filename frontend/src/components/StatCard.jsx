import Icon from "./Icon.jsx";

/** Summary figure. Pass percent to add a progress bar. */
export default function StatCard({ label, value, icon, tone = "brand", percent }) {
  const width = Math.min(100, Math.max(0, Number(percent) || 0));
  return (
    <article className={`stat-card stat-${tone}`}>
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-medium text-slate-600">{label}</p>
        <span className="stat-icon"><Icon name={icon} /></span>
      </div>
      <p className="mt-1 text-3xl font-bold tracking-tight">{value}</p>
      {percent !== undefined && (
        <div className="stat-progress" role="progressbar" aria-label={label} aria-valuemin="0" aria-valuemax="100" aria-valuenow={width}>
          <span style={{ width: `${width}%` }} />
        </div>
      )}
    </article>
  );
}
