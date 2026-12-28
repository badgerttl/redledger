export default function StatusBadge({ status }) {
  return <span className="status-badge" data-status={status}>
    <span aria-hidden="true" className="w-1.5 h-1.5 rounded-full bg-current shrink-0" />
    {status}
  </span>;
}
