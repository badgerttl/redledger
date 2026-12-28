import { useState } from 'react';
import api from '../api/client';

export default function ScanErrors({ scan, root }) {
  const [data, setData] = useState(null);
  const [filter, setFilter] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  if (!scan.error_count) return null;
  if (!scan.has_diagnostics) return <p className="text-xs text-text-muted">Only the error count was recorded for this scan.</p>;
  const load = async () => {
    setBusy(true);
    setError('');
    try {
      const response = await api.get(root + '/scans/' + scan.id + '/diagnostics');
      if (!response.data) throw new Error('No recorded details.');
      setData(response.data);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };
  const rows = data?.items.filter(item => [item.category, item.path, item.message].join(' ').toLowerCase().includes(filter.toLowerCase()));
  return <details className="text-xs space-y-2" onToggle={e => { if (e.currentTarget.open && !data && !busy) load(); }}>
    <summary className="cursor-pointer font-medium">Error details ({scan.error_count})</summary>
    {busy && <p role="status">Loading errors…</p>}
    {error && <p role="alert">{error} <button className="btn-secondary" onClick={load}>Retry</button></p>}
    {data && <>
      <p>{Object.entries(data.counts).map(([key,count]) => key + ' (' + count + ')').join(' · ')}</p>
      {data.truncated && <p>Showing the first {data.items.length} errors. Totals include all errors.</p>}
      <input className="input" aria-label="Filter scan errors" placeholder="Filter by file or category" value={filter} onChange={e => setFilter(e.target.value)} />
      {!rows.length && <p>No matching errors.</p>}
      <ol tabIndex={0} className="max-h-64 overflow-auto divide-y divide-border">
        {rows.map((item,i) => <li className="py-2 space-y-1" key={i}>
          <strong>{item.category}</strong>
          <p className="font-mono break-all">{item.path || 'File unavailable'}{item.line ? ' · line ' + item.line : ''}{item.col ? ' · column ' + item.col : ''}</p>
          <p className="text-text-secondary">{item.message}</p>
        </li>)}
      </ol>
    </>}
  </details>;
}
