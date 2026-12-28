const fields = [
  ['remediation_owner', 'Remediation owner', 'text'],
  ['due_date', 'Due date', 'date'],
  ['ticket_reference', 'Ticket reference', 'text'],
  ['disposition', 'Disposition', ['open', 'accepted_risk', 'false_positive', 'duplicate']],
  ['retest_date', 'Retest date', 'date'],
  ['retest_result', 'Retest result', ['pending', 'passed', 'failed', 'inconclusive']],
];
export const lifecycleDefaults = (finding) => Object.fromEntries([
  ...fields.map(([key]) => [key, finding[key] || '']),
  ['verification_notes', finding.verification_notes || ''],
  ['verification_evidence_ids', finding.verification_evidence_ids || []],
]);
const label = (value) => String(value ?? '—').replaceAll('_', ' ');
export default function FindingLifecycle({ value, onChange, evidence = [], history = [] }) {
  const editing = !!onChange;
  return <section className="card space-y-4" aria-label="Remediation tracking">
    <h3 className="text-sm font-medium">Remediation tracking</h3>
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
      {fields.map(([key, title, type]) => <div key={key}>
        {editing ? <><label className="label" htmlFor={`lifecycle-${key}`}>{title}</label>
          {Array.isArray(type) ? <select id={`lifecycle-${key}`} className="input" value={value[key]} onChange={e => onChange({ ...value, [key]: e.target.value })}>{type.map(option => <option key={option} value={option}>{label(option)}</option>)}</select>
            : <input id={`lifecycle-${key}`} type={type} className="input" value={value[key] || ''} onChange={e => onChange({ ...value, [key]: e.target.value })} />}</>
          : <><div className="label">{title}</div><p className="text-sm break-words">{label(value[key] || 'Unassigned')}</p></>}
      </div>)}
    </div>
    <div>{editing ? <><label className="label" htmlFor="verification-notes">Verification notes</label><textarea id="verification-notes" className="textarea" rows={3} value={value.verification_notes || ''} onChange={e => onChange({ ...value, verification_notes: e.target.value })} /></> : <><div className="label">Verification notes</div><p className="text-sm whitespace-pre-wrap">{value.verification_notes || 'No verification recorded.'}</p></>}</div>
    <fieldset><legend className="label mb-2">Verification evidence</legend>
      {editing && evidence.map(item => <label key={item.id} className="flex items-center gap-2 text-sm mb-2"><input type="checkbox" checked={(value.verification_evidence_ids || []).includes(item.id)} onChange={e => onChange({ ...value, verification_evidence_ids: e.target.checked ? [...(value.verification_evidence_ids || []), item.id] : value.verification_evidence_ids.filter(id => id !== item.id) })} />{item.caption || item.filename}</label>)}
      {!editing && (value.verification_evidence_ids || []).map(id => <a key={id} href={`/api/screenshots/${id}/file`} className="block text-sm text-accent" target="_blank" rel="noopener noreferrer">{evidence.find(e => e.id === id)?.caption || evidence.find(e => e.id === id)?.filename || `Evidence ${id}`}</a>)}
      {(!editing && !value.verification_evidence_ids?.length || editing && !evidence.length) && <p className="text-sm text-text-muted">No verification evidence selected. Upload or link evidence to this finding first.</p>}
    </fieldset>
    {!editing && <details><summary className="cursor-pointer text-sm">Change history ({history.length})</summary><ol className="mt-3 space-y-3">{history.map(item => <li key={item.id} className="text-xs border-l-2 border-border pl-3"><p className="text-text-muted">{new Date(item.created_at + (item.created_at.endsWith('Z') ? '' : 'Z')).toLocaleString()} · Account {item.actor_id ?? 'legacy'}</p>{Object.entries(item.changes).map(([key, change]) => <p key={key} className="break-words">{label(key === 'verification_evidence_json' ? 'verification_evidence' : key)}: {label(change.before)} → {label(change.after)}</p>)}</li>)}</ol>{!history.length && <p className="text-sm text-text-muted mt-2">History starts with the next lifecycle update.</p>}</details>}
  </section>;
}
