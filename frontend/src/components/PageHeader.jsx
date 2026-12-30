import Icon from "./Icon.jsx";

export default function PageHeader({ icon, eyebrow, title, description, className = "", children }) {
  return (
    <section className={`page-header ${className}`}>
      <span className="page-header-icon"><Icon name={icon} className="h-6 w-6" /></span>
      <div className="min-w-0 flex-1">
        <p className="page-header-eyebrow">{eyebrow}</p>
        <h2 className="text-2xl font-semibold">{title}</h2>
        {description && <p className="page-header-description">{description}</p>}
      </div>
      {children && <div className="page-header-actions">{children}</div>}
    </section>
  );
}
