import clsx from 'clsx';

const COLORS = {
  Critical: 'bg-sev-critical/5 text-sev-critical border-sev-critical/20',
  High: 'bg-sev-high/5 text-sev-high border-sev-high/20',
  Medium: 'bg-sev-medium/5 text-sev-medium border-sev-medium/20',
  Low: 'bg-sev-low/5 text-sev-low border-sev-low/20',
  Info: 'bg-sev-info/5 text-sev-info border-sev-info/20',
};

export default function SeverityBadge({ severity }) {
  return (
    <span className={clsx('severity-badge', COLORS[severity] || COLORS.Info)}>
      {severity}
    </span>
  );
}
