import { useState, useEffect, useMemo } from 'react';
import { Link, useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { useEngagement } from '../context/EngagementContext';
import api from '../api/client';
import toast from 'react-hot-toast';
import ConfirmDialog from '../components/ConfirmDialog';
import { Plus, Trash2, Calendar, Shield, Clock, Search, ArrowUpRight, Target, StickyNote, Loader2, Save, Check, Circle } from 'lucide-react';

const EMPTY_FORM = { name: '', description: '', client_name: '', client_contact: '', start_date: '', end_date: '', rules_of_engagement: '' };
const EMPTY_SCOPE = { in_scope: '', out_scope: '' };
const SEVERITIES = [
  { key: 'Critical', color: 'bg-sev-critical' },
  { key: 'High', color: 'bg-sev-high' },
  { key: 'Medium', color: 'bg-sev-medium' },
  { key: 'Low', color: 'bg-sev-low' },
  { key: 'Info', color: 'bg-sev-info' },
];

function displayDate(value) {
  if (!value) return 'Not set';
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function EngagementStatus({ status }) {
  return <span className="inline-flex items-center gap-1.5 text-xs text-text-secondary capitalize whitespace-nowrap"><span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${status === 'active' ? 'bg-green-500' : 'bg-text-muted'}`} />{status || 'Not set'}</span>;
}

export default function Dashboard() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { engagements, current, refresh, setCurrent, loading: engagementsLoading, error: engagementsError } = useEngagement();
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ name: '', description: '', client_name: '', client_contact: '', start_date: '', end_date: '', rules_of_engagement: '' });
  const [createScopeForm, setCreateScopeForm] = useState({ in_scope: '', out_scope: '' });
  const [editing, setEditing] = useState(false);
  const [scopeForm, setScopeForm] = useState({ in_scope: '', out_scope: '' });
  const [deleteTarget, setDeleteTarget] = useState(null);

  // Engagement-level data
  const [scope, setScope] = useState(null);
  const [assets, setAssets] = useState([]);
  const [findings, setFindings] = useState([]);
  const [activity, setActivity] = useState([]);
  const [loading, setLoading] = useState(false);
  const [dataEngagementId, setDataEngagementId] = useState(null);
  const [dataError, setDataError] = useState('');

  const [engagementSearchQuery, setEngagementSearchQuery] = useState('');

  useEffect(() => {
    if (searchParams.get('new') === '1') {
      setForm({ ...EMPTY_FORM });
      setCreateScopeForm({ ...EMPTY_SCOPE });
      setShowCreate(true);
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, setSearchParams]);


  useEffect(() => {
    if (!current || (id && current.id !== Number(id))) return;
    const controller = new AbortController();
    const sig = { signal: controller.signal };
    setLoading(true);
    setDataError('');
    Promise.all([
      api.get(`/engagements/${current.id}/scope`, sig),
      api.get(`/engagements/${current.id}/assets`, sig),
      api.get(`/engagements/${current.id}/findings`, sig),
      api.get(`/engagements/${current.id}/activity-log?limit=10`, sig),
    ]).then(([s, a, f, act]) => {
      setScope(s.data);
      setAssets(a.data);
      setFindings(f.data);
      setActivity(act.data.items ?? []);
      setDataEngagementId(current.id);
    }).catch((err) => {
      if (err.name !== 'CanceledError') { setDataError(err.message); toast.error(err.message); }
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [current]);

  const handleCreate = async () => {
    if (!form.name.trim()) return toast.error('Name is required');
    try {
      const { data } = await api.post('/engagements', {
        ...form,
        in_scope: createScopeForm.in_scope,
        out_scope: createScopeForm.out_scope,
      });
      toast.success('Engagement created');
      await refresh();
      setShowCreate(false);
      setForm({ name: '', description: '', client_name: '', client_contact: '', start_date: '', end_date: '', rules_of_engagement: '' });
      setCreateScopeForm({ in_scope: '', out_scope: '' });
      navigate(`/e/${data.id}`);
    } catch (err) { toast.error(err.message); }
  };

  const handleUpdate = async () => {
    try {
      const [engData] = await Promise.all([
        api.patch(`/engagements/${current.id}`, form).then(r => r.data),
        api.put(`/engagements/${current.id}/scope`, { in_scope: scopeForm.in_scope, out_scope: scopeForm.out_scope }),
      ]);
      setScope({ in_scope: scopeForm.in_scope, out_scope: scopeForm.out_scope });
      toast.success('Engagement updated');
      setCurrent(engData);
      setEditing(false);
      refresh();
    } catch (err) { toast.error(err.message); }
  };

  const confirmDelete = async (eid) => {
    try {
      await api.delete(`/engagements/${eid}`);
      toast.success('Deleted');
      setDeleteTarget(null);
      setCurrent(null);
      refresh();
      navigate('/');
    } catch (err) { toast.error(err.message); }
  };

  const filteredEngagements = useMemo(() => {
    const eq = engagementSearchQuery.trim().toLowerCase();
    if (!eq) return engagements;
    return engagements.filter((e) =>
      (e.name || '').toLowerCase().includes(eq) ||
      (e.client_name || '').toLowerCase().includes(eq) ||
      (e.description || '').toLowerCase().includes(eq) ||
      (e.status || '').toLowerCase().includes(eq) ||
      (e.client_contact || '').toLowerCase().includes(eq) ||
      (e.start_date || '').toLowerCase().includes(eq) ||
      (e.end_date || '').toLowerCase().includes(eq)
    );
  }, [engagements, engagementSearchQuery]);

  if (!id) {
    const activeCount = engagements.filter(e => e.status === 'active').length;
    const completedCount = engagements.filter(e => e.status === 'complete').length;
    const setupCount = engagements.filter(e => !e.client_name || !e.start_date || !e.end_date).length;
    return <div className="space-y-6">
      <header className="page-header">
        <div><p className="eyebrow mb-2">Workspace</p><h1 className="page-title">Engagements</h1><p className="text-sm text-text-muted mt-2">Scope the work. Track progress. Deliver with confidence.</p></div>
        <button onClick={() => { setForm({ ...EMPTY_FORM }); setCreateScopeForm({ ...EMPTY_SCOPE }); setShowCreate(true); }} className="btn-primary inline-flex items-center gap-2"><Plus className="w-4 h-4" />New Engagement</button>
      </header>

      {showCreate && <EngagementForm title="Create Engagement" form={form} setForm={setForm} scope={createScopeForm} setScope={setCreateScopeForm} onSave={handleCreate} onCancel={() => { setShowCreate(false); setCreateScopeForm({ ...EMPTY_SCOPE }); }} creating />}

      {engagementsLoading ? <p role="status" className="card text-sm text-text-muted">Loading engagements…</p> : engagementsError ? <div role="alert" className="card text-sm">Could not load engagements: {engagementsError}<button className="btn-secondary ml-3" onClick={refresh}>Retry</button></div> : <>
        <div className="card card-flush grid grid-cols-2 lg:grid-cols-4 overflow-hidden" aria-label="Engagement overview">
          {[
            ['Total engagements', engagements.length, 'Across your workspace'],
            ['Active', activeCount, 'Work in progress'],
            ['Complete', completedCount, 'Closed engagements'],
            ['Needs setup', setupCount, 'Missing client or dates'],
          ].map(([label, value, description], index) => <div key={label} className={`px-5 py-5 ${index ? 'lg:border-l border-border' : ''} ${index % 2 ? 'border-l border-border' : ''} ${index > 1 ? 'border-t lg:border-t-0 border-border' : ''}`}><p className="text-xs font-medium text-text-muted">{label}</p><p className="metric-value mt-2">{value}</p><p className="text-xs text-text-muted mt-1">{description}</p></div>)}
        </div>

        <section className="card card-flush overflow-hidden" aria-labelledby="engagement-list-title">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-5 py-4 border-b border-border">
            <div><h2 id="engagement-list-title" className="section-heading">Your engagements</h2><p className="text-xs text-text-muted mt-1">{filteredEngagements.length} of {engagements.length} engagements</p></div>
            <div className="relative w-full sm:max-w-xs"><Search aria-hidden="true" className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-text-muted pointer-events-none" /><input type="search" aria-label="Search engagements" className="input pl-9 text-sm" placeholder="Search engagements…" value={engagementSearchQuery} onChange={e => setEngagementSearchQuery(e.target.value)} autoComplete="off" /></div>
          </div>
          {filteredEngagements.length > 0 ? <ul className="divide-y divide-border">
            {filteredEngagements.map(e => <li key={e.id} className="group flex items-stretch hover:bg-input transition-colors">
              <Link to={`/e/${e.id}`} className="min-w-0 flex-1 px-5 py-5 grid gap-3 lg:grid-cols-[minmax(0,1.5fr)_minmax(150px,1fr)_minmax(160px,1fr)] lg:items-center focus-visible:outline-offset-[-3px]">
                <div className="min-w-0"><div className="font-semibold text-sm text-text-primary leading-6 break-words group-hover:text-accent transition-colors">{e.name}</div><p className="text-xs text-text-muted mt-1 truncate">{e.client_name || 'Client not assigned'}</p></div>
                <div className="flex items-center gap-2 text-xs text-text-secondary"><Calendar className="w-3.5 h-3.5 text-text-muted shrink-0" aria-hidden="true" /><span>{e.start_date ? `${displayDate(e.start_date)} — ${e.end_date ? displayDate(e.end_date) : 'End not set'}` : 'Timeline not set'}</span></div>
                <div className="flex items-center justify-between gap-3"><EngagementStatus status={e.status} /><ArrowUpRight className="w-4 h-4 text-text-muted shrink-0" aria-hidden="true" /></div>
              </Link>
              <div className="flex items-center pr-3"><button onClick={() => setDeleteTarget(e.id)} aria-label={`Delete ${e.name}`} className="btn-ghost p-2 text-text-muted hover:text-red-500"><Trash2 className="w-4 h-4" /></button></div>
            </li>)}
          </ul> : <div className="px-6 py-14 text-center"><Shield aria-hidden="true" className="w-8 h-8 mx-auto text-text-muted mb-4" /><h3 className="text-sm font-semibold">{engagements.length ? 'No matching engagements' : 'Your next engagement starts here'}</h3><p className="text-sm text-text-muted mt-2">{engagements.length ? `No engagements match “${engagementSearchQuery.trim()}”.` : 'Create an engagement to organize scope, findings, evidence and delivery.'}</p>{engagements.length > 0 && <button className="btn-secondary mt-4" onClick={() => setEngagementSearchQuery('')}>Clear search</button>}</div>}
        </section>
      </>}
      <ConfirmDialog open={!!deleteTarget} title="Delete Engagement" message="Delete this engagement and all its data? This cannot be undone." onConfirm={() => confirmDelete(deleteTarget)} onCancel={() => setDeleteTarget(null)} />
    </div>;
  }

  if (!current || current.id !== Number(id)) return <div role="status" className="text-text-muted">Loading engagement…</div>;
  if (dataError) return <div role="alert" className="card">Could not load engagement status: {dataError}. <button className="btn-secondary ml-2" onClick={refresh}>Retry</button></div>;
  if (dataEngagementId !== current.id) return <p role="status" className="text-text-muted">Loading engagement status…</p>;

  const remediated = findings.filter(f => f.status === 'remediated').length;
  const open = findings.length - remediated;
  const priority = findings.filter(f => ['Critical', 'High'].includes(f.severity) && f.status !== 'remediated').length;
  const readiness = [
    { label: 'Scope defined', complete: !!scope?.in_scope?.trim() },
    { label: 'Client recorded', complete: !!current.client_name },
    { label: 'Timeline set', complete: !!current.start_date && !!current.end_date },
    { label: 'Finding narratives complete', complete: findings.every(f => f.description?.trim() && f.impact?.trim() && f.remediation?.trim()) },
  ];
  const readyCount = readiness.filter(check => check.complete).length;

  return <div className="space-y-6">
    <header className="page-header">
      <div className="min-w-0"><div className="flex flex-wrap items-center gap-3 mb-2"><p className="eyebrow">Engagement overview</p><EngagementStatus status={current.status} /></div><h1 className="page-title break-words">{current.name}</h1><p className="text-sm text-text-muted mt-2">{current.client_name || 'Client not assigned'}<span className="mx-2" aria-hidden="true">·</span>{current.start_date ? `${displayDate(current.start_date)} — ${current.end_date ? displayDate(current.end_date) : 'End not set'}` : 'Timeline not set'}</p></div>
      <div className="flex items-center gap-2 shrink-0"><button onClick={() => { setEditing(true); setForm(current); setScopeForm({ in_scope: scope?.in_scope || '', out_scope: scope?.out_scope || '' }); }} className="btn-secondary">Edit</button><button onClick={() => setDeleteTarget(current.id)} className="btn-ghost text-text-muted hover:text-red-500 inline-flex items-center gap-2"><Trash2 className="w-3.5 h-3.5" />Delete</button></div>
    </header>

    {editing && <EngagementForm title="Edit Engagement" form={form} setForm={setForm} scope={scopeForm} setScope={setScopeForm} onSave={handleUpdate} onCancel={() => setEditing(false)} />}
    {loading && <p role="status" className="text-xs text-text-muted">Refreshing engagement status…</p>}

    <section className="card card-flush grid grid-cols-2 xl:grid-cols-4 overflow-hidden" aria-label="Engagement metrics">
      <div className="p-5"><h2 className="text-xs font-medium text-text-muted">Open findings</h2><p className="metric-value mt-2">{open}</p><p className="text-xs text-text-muted mt-2">{priority ? `${priority} high-priority ${priority === 1 ? 'finding' : 'findings'}` : 'No high-priority findings open'}</p></div>
      <div className="p-5 border-l border-border"><h2 className="text-xs font-medium text-text-muted">Remediation progress</h2><p className="metric-value mt-2">{remediated}<span className="text-lg text-text-muted font-normal"> / {findings.length}</span></p><div role="progressbar" aria-label="Remediated findings" aria-valuenow={remediated} aria-valuemin={0} aria-valuemax={findings.length || 1} className="w-full h-1.5 mt-3 bg-input overflow-hidden rounded-sm"><div className="h-full bg-accent/75" style={{ width: `${findings.length ? remediated / findings.length * 100 : 0}%` }} /></div></div>
      <div className="p-5 border-t xl:border-t-0 xl:border-l border-border"><h2 className="text-xs font-medium text-text-muted">Report readiness</h2><p className="metric-value mt-2">{readyCount}<span className="text-lg text-text-muted font-normal"> / 4</span></p><p className="text-xs text-text-muted mt-2">{readyCount === 4 ? 'Core information complete' : `${4 - readyCount} setup ${4 - readyCount === 1 ? 'item' : 'items'} remaining`}</p></div>
      <div className="p-5 border-t xl:border-t-0 border-l border-border"><h2 className="text-xs font-medium text-text-muted">Tracked assets</h2><p className="metric-value mt-2">{assets.length}</p><Link to={`/e/${current.id}/assets`} className="text-xs text-text-secondary inline-flex items-center gap-1 mt-2 hover:text-accent">View inventory<ArrowUpRight className="w-3 h-3" /></Link></div>
    </section>

    <nav aria-label="Engagement shortcuts" className="flex flex-wrap gap-x-5 gap-y-3 text-xs font-medium border-b border-border pb-4">
      {[['scope', 'Review scope'], ['findings', `Findings (${findings.length})`], ['assets', `Assets (${assets.length})`], ['evidence', 'Evidence'], ['credentials', 'Credentials'], ['report', 'Open report workspace →']].map(([route, label]) => <Link key={route} to={`/e/${current.id}/${route}`} className="text-text-secondary hover:text-accent py-1">{label}</Link>)}
    </nav>

    <div className="grid xl:grid-cols-[minmax(0,1.65fr)_minmax(280px,1fr)] gap-6 items-start">
      <div className="space-y-6 min-w-0">
        <section className="card" aria-labelledby="finding-summary-heading">
          <div className="flex items-center justify-between gap-3 mb-5"><div><h2 id="finding-summary-heading" className="section-heading">Finding Summary</h2><p className="text-xs text-text-muted mt-1">{findings.length} findings across this engagement</p></div><Link className="text-xs text-text-secondary hover:text-accent inline-flex items-center gap-1" to={`/e/${current.id}/findings`}>View findings<ArrowUpRight className="w-3.5 h-3.5" /></Link></div>
          <SeverityWidget findings={findings} engagementId={current.id} />
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 border-t border-border mt-5 pt-4" aria-label="Finding status">
            {['draft', 'confirmed', 'reported', 'remediated'].map(status => <Link key={status} className="group min-w-0" to={`/e/${current.id}/findings?status=${status}`}><span className="text-xs text-text-muted capitalize group-hover:text-accent">{status}</span><span className="block text-lg font-semibold tabular-nums mt-1">{findings.filter(f => f.status === status).length}</span></Link>)}
          </div>
        </section>

        <section className="card" aria-labelledby="scope-overview-heading">
          <div className="flex items-center justify-between gap-3 mb-4"><h2 id="scope-overview-heading" className="section-heading">Scope overview</h2><Link to={`/e/${current.id}/scope`} className="text-xs text-text-secondary hover:text-accent inline-flex items-center gap-1">Review scope<ArrowUpRight className="w-3.5 h-3.5" /></Link></div>
          {current.description?.trim() && <p className="text-sm leading-relaxed text-text-secondary border-b border-border pb-4 mb-4 whitespace-pre-wrap">{current.description}</p>}
          <div className="grid sm:grid-cols-2 gap-5"><div><h3 className="text-xs font-semibold text-text-primary mb-2 inline-flex items-center gap-2"><Target className="w-3.5 h-3.5 text-text-muted" />In Scope</h3><p className="text-sm leading-relaxed text-text-secondary whitespace-pre-wrap line-clamp-5">{scope?.in_scope?.trim() || 'Define the targets and boundaries for this engagement.'}</p></div><div><h3 className="text-xs font-semibold text-text-primary mb-2">Out of Scope</h3><p className="text-sm leading-relaxed text-text-secondary whitespace-pre-wrap line-clamp-5">{scope?.out_scope?.trim() || 'Record explicit exclusions before work begins.'}</p></div></div>
        </section>

        <EngagementNotesPanel key={current.id} engagementId={current.id} />
      </div>

      <aside className="space-y-6 min-w-0" aria-label="Engagement details and activity">
        <section className="card"><h2 className="section-heading mb-4">Engagement details</h2><dl className="space-y-4 text-sm"><div><dt className="text-xs text-text-muted mb-1">Client</dt><dd className="text-text-primary break-words">{current.client_name || 'Not assigned'}</dd></div><div><dt className="text-xs text-text-muted mb-1">Contact</dt><dd className="text-text-secondary break-words">{current.client_contact || 'Not recorded'}</dd></div><div className="grid grid-cols-2 gap-3 border-t border-border pt-4"><div><dt className="text-xs text-text-muted mb-1">Start date</dt><dd>{displayDate(current.start_date)}</dd></div><div><dt className="text-xs text-text-muted mb-1">End date</dt><dd>{displayDate(current.end_date)}</dd></div></div></dl></section>

        <section className="card"><div className="flex items-center justify-between gap-2 mb-4"><h2 className="section-heading">Delivery checklist</h2><span className="text-xs text-text-muted">{readyCount} / 4</span></div><ul className="space-y-3">{readiness.map(item => <li key={item.label} className="flex items-center gap-2.5 text-xs text-text-secondary">{item.complete ? <Check aria-hidden="true" className="w-3.5 h-3.5 text-green-500 shrink-0" /> : <Circle aria-hidden="true" className="w-3.5 h-3.5 text-text-muted shrink-0" />}<span>{item.label}<span className="sr-only">: {item.complete ? 'complete' : 'incomplete'}</span></span></li>)}</ul><p className="text-xs text-text-muted leading-relaxed mt-4 pt-4 border-t border-border">Validate evidence and content in Reports before delivery. Empty reports are supported.</p></section>

        <section className="card"><div className="flex items-center justify-between gap-3 mb-4"><h2 className="section-heading">Recent Activity</h2><Link to={`/e/${current.id}/activity`} className="text-xs text-text-secondary hover:text-accent">View all</Link></div>{activity.length === 0 ? <div className="py-4 text-center"><Clock className="w-5 h-5 mx-auto text-text-muted mb-2" /><p className="text-xs text-text-muted">No recent activity. Updates will appear here.</p></div> : <ol className="space-y-4">{activity.map(a => <li key={a.id} className="flex gap-3"><span aria-hidden="true" className="w-1.5 h-1.5 rounded-full bg-border mt-1.5 shrink-0" /><div className="min-w-0"><p className="text-sm text-text-secondary leading-5 break-words">{a.action}</p>{a.target && <p className="text-xs text-text-muted mt-0.5 truncate">{a.target}</p>}<time className="text-xs text-text-muted block mt-1" dateTime={a.timestamp}>{displayDate(a.timestamp)} · {new Date(a.timestamp).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}</time></div></li>)}</ol>}</section>
      </aside>
    </div>
    <ConfirmDialog open={!!deleteTarget} title="Delete Engagement" message="Delete this engagement and all its data? This cannot be undone." onConfirm={() => confirmDelete(deleteTarget)} onCancel={() => setDeleteTarget(null)} />
  </div>;
}

function EngagementForm({ title, form, setForm, scope, setScope, onSave, onCancel, creating = false }) {
  const [saving, setSaving] = useState(false);
  const prefix = creating ? 'new-engagement' : 'edit-engagement';
  const field = (key, label, type = 'text') => <div><label className="label" htmlFor={`${prefix}-${key}`}>{label}</label><input id={`${prefix}-${key}`} type={type} className="input" required={key === 'name'} value={form[key] || ''} onChange={e => setForm({ ...form, [key]: e.target.value })} /></div>;
  return <form className="card" aria-label={title} onSubmit={async event => { event.preventDefault(); setSaving(true); try { await onSave(); } finally { setSaving(false); } }}>
    <div className="mb-5"><h2 className="section-heading">{title}</h2><p className="text-xs text-text-muted mt-1">Define the engagement and its boundaries before work begins.</p></div>
    <div className="grid sm:grid-cols-2 gap-4 mb-4">
      {field('name', creating ? 'Name *' : 'Name')}{field('client_name', 'Client Name')}{field('client_contact', 'Client Contact')}
      {!creating && <div><label className="label" htmlFor={`${prefix}-status`}>Status</label><select id={`${prefix}-status`} className="input" value={form.status} onChange={e => setForm({ ...form, status: e.target.value })}><option value="active">Active</option><option value="complete">Complete</option></select></div>}
      {field('start_date', 'Start Date', 'date')}{field('end_date', 'End Date', 'date')}
    </div>
    <div className="mb-4"><label className="label" htmlFor={`${prefix}-description`}>Description</label><textarea id={`${prefix}-description`} className="textarea" rows={3} value={form.description || ''} onChange={e => setForm({ ...form, description: e.target.value })} /></div>
    <div className="grid sm:grid-cols-2 gap-4 border-t border-border pt-4 mb-4">
      <div><label className="label" htmlFor={`${prefix}-in-scope`}>In Scope</label><textarea id={`${prefix}-in-scope`} className="textarea" rows={4} placeholder="Targets, ranges, domains in scope…" value={scope.in_scope} onChange={e => setScope({ ...scope, in_scope: e.target.value })} /></div>
      <div><label className="label" htmlFor={`${prefix}-out-scope`}>Out of Scope</label><textarea id={`${prefix}-out-scope`} className="textarea" rows={4} placeholder="Explicitly excluded targets…" value={scope.out_scope} onChange={e => setScope({ ...scope, out_scope: e.target.value })} /></div>
    </div>
    <div className="mb-5"><label className="label" htmlFor={`${prefix}-rules`}>Rules of Engagement</label><textarea id={`${prefix}-rules`} className="textarea" rows={3} value={form.rules_of_engagement || ''} onChange={e => setForm({ ...form, rules_of_engagement: e.target.value })} /></div>
    <div className="flex items-center gap-2"><button type="submit" disabled={saving} className="btn-primary inline-flex items-center gap-2">{saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}{creating ? 'Create' : 'Save'}</button><button type="button" onClick={onCancel} className="btn-secondary">Cancel</button></div>
  </form>;
}

function EngagementNotesPanel({ engagementId }) {
  const [notes, setNotes] = useState([]);
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState('');
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const loadNotes = async () => {
    try { const { data } = await api.get(`/engagements/${engagementId}/notes`); setNotes(data); setError(''); }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  };
  useEffect(() => { loadNotes(); }, [engagementId]);
  const saveNote = async () => {
    if (!draft.trim()) return;
    setSaving(true);
    try { await api.post(`/engagements/${engagementId}/notes`, { body: draft.trim() }); setDraft(''); setAdding(false); await loadNotes(); }
    catch (err) { toast.error(err.message); }
    finally { setSaving(false); }
  };
  const deleteNote = async noteId => {
    try { await api.delete(`/engagement-notes/${noteId}`); await loadNotes(); }
    catch (err) { toast.error(err.message); }
  };
  return <section className="card" aria-labelledby="engagement-notes-title">
    <div className="flex items-center justify-between gap-3 mb-4"><div><h2 id="engagement-notes-title" className="section-heading">Notes</h2><p className="text-xs text-text-muted mt-1">Internal context and handover details</p></div>{!adding && <button onClick={() => setAdding(true)} className="btn-ghost text-xs inline-flex items-center gap-1.5"><Plus className="w-3.5 h-3.5" />Add note</button>}</div>
    {adding && <form className="mb-4" onSubmit={event => { event.preventDefault(); saveNote(); }}><label htmlFor={`engagement-note-${engagementId}`} className="label">New note</label><textarea id={`engagement-note-${engagementId}`} className="textarea text-sm w-full mb-3" rows={4} placeholder="Add a note..." value={draft} onChange={e => setDraft(e.target.value)} autoFocus /><div className="flex gap-2"><button type="submit" disabled={saving || !draft.trim()} className="btn-primary inline-flex items-center gap-1.5">{saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}Save</button><button type="button" onClick={() => { setAdding(false); setDraft(''); }} className="btn-secondary">Cancel</button></div></form>}
    {error ? <div role="alert" className="text-sm text-text-secondary">Could not load notes: {error}<button className="btn-secondary ml-2" onClick={loadNotes}>Retry</button></div> : loading ? <p role="status" className="text-xs text-text-muted">Loading notes…</p> : notes.length === 0 && !adding ? <div className="surface-muted rounded-lg px-4 py-5 flex items-center gap-3"><StickyNote className="w-4 h-4 text-text-muted shrink-0" /><p className="text-sm text-text-muted">No notes yet. Keep decisions and handover context here.</p></div> : <div className="divide-y divide-border">{notes.map(note => <article key={note.id} className="flex items-start gap-3 py-4 first:pt-0 last:pb-0"><div className="flex-1 min-w-0"><p className="text-sm text-text-secondary leading-relaxed whitespace-pre-wrap break-words">{note.body}</p><time className="text-xs text-text-muted block mt-2" dateTime={note.created_at}>{displayDate(note.created_at)}</time></div><button onClick={() => deleteNote(note.id)} aria-label="Delete note" className="btn-ghost p-2 text-text-muted hover:text-red-500 shrink-0"><Trash2 className="w-3.5 h-3.5" /></button></article>)}</div>}
  </section>;
}

function SeverityWidget({ findings, engagementId }) {
  const counts = Object.fromEntries(SEVERITIES.map(({ key }) => [key, findings.filter(f => f.severity === key).length]));
  return <div>
    {findings.length ? <div className="flex h-2 gap-0.5 overflow-hidden rounded-sm mb-4" role="img" aria-label={SEVERITIES.map(({ key }) => `${key}: ${counts[key]}`).join(', ')}>{SEVERITIES.filter(({ key }) => counts[key]).map(({ key, color }) => <span key={key} className={color} style={{ width: `${counts[key] / findings.length * 100}%` }} />)}</div> : <p className="text-sm text-text-muted mb-4">No findings recorded. Add findings as the engagement progresses.</p>}
    <div className="grid grid-cols-5 gap-2">{SEVERITIES.map(({ key, color }) => <Link key={key} to={`/e/${engagementId}/findings?sev=${key}`} className="group min-w-0"><span className="flex items-center gap-1.5 text-[11px] text-text-muted group-hover:text-accent"><span aria-hidden="true" className={`h-1.5 w-1.5 rounded-sm shrink-0 ${color}`} />{key}</span><span className="block text-xl font-semibold tabular-nums mt-1">{counts[key]}</span></Link>)}</div>
  </div>;
}
