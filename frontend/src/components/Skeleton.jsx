export default function Skeleton({ label, rows = 3, className = "" }) {
  return (
    <div className={`space-y-3 ${className}`} role="status">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, index) => (
        <div className="loading-skeleton h-11" key={index} />
      ))}
    </div>
  );
}
