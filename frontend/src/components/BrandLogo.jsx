export default function BrandLogo({ className = "h-12 w-12" }) {
  return (
    <img
      className={`shrink-0 rounded-full border border-slate-200 ${className}`}
      src="/nrs-logo.png"
      alt="NRS logo"
      width="256"
      height="256"
    />
  );
}
