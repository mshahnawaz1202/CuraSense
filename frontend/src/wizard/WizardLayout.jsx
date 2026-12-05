export default function WizardLayout({
  icon: Icon,
  title,
  subtitle,
  children,
  actions,
  actionsTop,
}) {
  return (
    <section className="wizard-page">
      <header className="wizard-heading">
        {Icon && (
          <span className="wizard-heading-icon">
            <Icon size={19} aria-hidden="true" />
          </span>
        )}
        <div>
          <h1 className="wizard-title">{title}</h1>
          {subtitle && <p className="wizard-subtitle">{subtitle}</p>}
        </div>
      </header>

      {actionsTop && <div className="wizard-actions-top">{actionsTop}</div>}

      {children}

      {actions && <div className="wizard-actions">{actions}</div>}
    </section>
  );
}
