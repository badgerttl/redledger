import { useState, useEffect, useMemo } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { useEngagement } from '../context/EngagementContext';
import StatusBadge from '../components/StatusBadge';
import api from '../api/client';
import toast from 'react-hot-toast';
import ConfirmDialog from '../components/ConfirmDialog';
import {
  Plus, Trash2, Calendar, User, Shield, Clock,
  Server, Search, KeyRound, FileSearch, Target, StickyNote,
  ChevronDown, ChevronRight, ChevronUp, Loader2, Save, X,
} from 'lucide-react';
import { ASSET_TYPES, assetTypeLabel, AssetIcon } from '../utils/assetTypes';
import MarkdownEditor from '../components/MarkdownEditor';
import MarkdownViewer from '../components/MarkdownViewer';

const ASSET_TYPE_ORDER = Object.fromEntries(ASSET_TYPES.map((t, i) => [t.value, i]));
const SEV_ORDER = { Critical: 0, High: 1, Medium: 2, Low: 3, Info: 4 };
const STATUS_ORDER = { draft: 0, confirmed: 1, reported: 2, remediated: 3, review: 4 };

function tagsSortKey(item) {
  const tags = item.tags;
  if (!tags?.length) return '';
  return tags
    .map((t) => t.name)
    .sort((a, b) => a.localeCompare(b, undefined, { sensitivity: 'base' }))
    .join(', ');
}

function firstLinkedAssetName(item, key = 'assets') {
  return item[key]?.[0]?.name || '';
}

export default function Dashboard() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { engagements, current, refresh, selectEngagement, setCurrent } = useEngagement();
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

  // ── Engagement list view ───────────────────────────────────────────────────
  if (!id) {
    return (
      <div>
        <div className="page-header">
          <h1 className="page-title">Engagements</h1>
          <button onClick={() => setShowCreate(true)} className="btn-primary flex items-center gap-2">
            <Plus className="w-4 h-4" /> New Engagement
          </button>
        </div>

        {engagements.length > 0 && (
          <div className="mb-5">
            <div className="relative max-w-md">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-text-muted pointer-events-none" />
              <input
                type="search"
                className="input pl-9 text-sm"
                placeholder="Search engagements…"
                value={engagementSearchQuery}
                onChange={(e) => setEngagementSearchQuery(e.target.value)}
                autoComplete="off"
              />
            </div>
          </div>
        )}

        {showCreate && (
          <div className="card mb-6">
            <h2 className="text-base font-medium mb-4">Create Engagement</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
              <div><label className="label">Name *</label><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
              <div><label className="label">Client Name</label><input className="input" value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} /></div>
              <div><label className="label">Start Date</label><input type="date" className="input" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} /></div>
              <div><label className="label">End Date</label><input type="date" className="input" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} /></div>
            </div>
            <div className="mb-4"><label className="label">Description</label><textarea className="textarea" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
              <div>
                <label className="label flex items-center gap-2 mb-1"><Target className="w-3.5 h-3.5 text-text-muted" /> In scope</label>
                <textarea className="textarea min-h-[120px]" placeholder="Targets, ranges, domains in scope…" value={createScopeForm.in_scope} onChange={(e) => setCreateScopeForm({ ...createScopeForm, in_scope: e.target.value })} />
              </div>
              <div>
                <label className="label flex items-center gap-2 mb-1"><Target className="w-3.5 h-3.5 text-text-muted" /> Out of scope</label>
                <textarea className="textarea min-h-[120px]" placeholder="Explicitly excluded targets…" value={createScopeForm.out_scope} onChange={(e) => setCreateScopeForm({ ...createScopeForm, out_scope: e.target.value })} />
              </div>
            </div>
            <div className="flex gap-3">
              <button onClick={handleCreate} className="btn-primary">Create</button>
              <button onClick={() => { setShowCreate(false); setCreateScopeForm({ in_scope: '', out_scope: '' }); }} className="btn-secondary">Cancel</button>
            </div>
          </div>
        )}

        <div className="grid gap-3">
          {filteredEngagements.map((e) => (
            <div key={e.id} className="card flex items-center justify-between cursor-pointer hover:border-accent/30 transition-colors" onClick={() => navigate(`/e/${e.id}`)}>
              <div>
                <div className="flex items-center gap-3 mb-1">
                  <span className="font-medium text-text-primary">{e.name}</span>
                  <StatusBadge status={e.status} />
                </div>
                <p className="text-xs text-text-muted">
                  {e.client_name && <span>{e.client_name} · </span>}
                  {e.start_date && <span>{e.start_date} — {e.end_date || '?'} · </span>}
                  Created {new Date(e.created_at).toLocaleDateString()}
                </p>
              </div>
              <button
                onClick={(ev) => { ev.stopPropagation(); setDeleteTarget(e.id); }}
                className="text-text-muted hover:text-red-400 transition-colors p-1"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
          {engagements.length === 0 && !showCreate && (
            <div className="text-center py-12 text-text-muted">
              <Shield className="w-12 h-12 mx-auto mb-3 opacity-30" />
              <p>No engagements yet. Create one to get started.</p>
            </div>
          )}
          {engagements.length > 0 && filteredEngagements.length === 0 && (
            <div className="text-center py-12 text-sm text-text-muted">
              No engagements match &quot;{engagementSearchQuery.trim()}&quot;
            </div>
          )}
        </div>

        <ConfirmDialog
          open={!!deleteTarget}
          title="Delete Engagement"
          message="Delete this engagement and all its data? This cannot be undone."
          onConfirm={() => confirmDelete(deleteTarget)}
          onCancel={() => setDeleteTarget(null)}
        />
      </div>
    );
  }

  if (!current || current.id !== Number(id)) return <div role="status" className="text-text-muted">Loading engagement…</div>;

  if (dataError) return <div role="alert">Could not load engagement status: {dataError}. <button className="btn-secondary" onClick={refresh}>Retry</button></div>;
  if (dataEngagementId !== current.id) return <p role="status">Loading engagement status…</p>;

  // ── Engagement dashboard ───────────────────────────────────────────────────
  return (
    <div>
      {/* Header */}
      <div className="page-header">
        <div>
          <h1 className="page-title">{current.name}</h1>
          <p className="text-sm text-text-muted mt-0.5">Engagement Dashboard</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => { setEditing(true); setForm(current); setScopeForm({ in_scope: scope?.in_scope || '', out_scope: scope?.out_scope || '' }); }} className="btn-secondary">Edit</button>
          <button onClick={() => setDeleteTarget(current.id)} className="btn-danger">Delete</button>
        </div>
      </div>

      {/* Edit form */}
      {editing && (
        <div className="card mb-6">
          <h2 className="text-base font-medium mb-4">Edit Engagement</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
            <div><label className="label">Name</label><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
            <div><label className="label">Client Name</label><input className="input" value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} /></div>
            <div><label className="label">Client Contact</label><input className="input" value={form.client_contact} onChange={(e) => setForm({ ...form, client_contact: e.target.value })} /></div>
            <div>
              <label className="label">Status</label>
              <select className="input" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                <option value="active">Active</option>
                <option value="complete">Complete</option>
              </select>
            </div>
            <div><label className="label">Start Date</label><input type="date" className="input" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} /></div>
            <div><label className="label">End Date</label><input type="date" className="input" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} /></div>
          </div>
          <div className="mb-4"><label className="label">Description</label><textarea className="textarea" value={form.description || ''} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
          <div className="mb-4"><label className="label">Rules of Engagement</label><textarea className="textarea min-h-[120px]" value={form.rules_of_engagement || ''} onChange={(e) => setForm({ ...form, rules_of_engagement: e.target.value })} /></div>
          <div className="border-t border-border pt-4 mb-4">
            <p className="text-sm font-medium text-text-primary mb-3">Scope</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="label">In Scope</label>
                <textarea className="textarea min-h-[120px]" placeholder="Targets, ranges, domains in scope…" value={scopeForm.in_scope} onChange={(e) => setScopeForm({ ...scopeForm, in_scope: e.target.value })} />
              </div>
              <div>
                <label className="label">Out of Scope</label>
                <textarea className="textarea min-h-[120px]" placeholder="Explicitly excluded targets…" value={scopeForm.out_scope} onChange={(e) => setScopeForm({ ...scopeForm, out_scope: e.target.value })} />
              </div>
            </div>
          </div>
          <div className="flex gap-3">
            <button onClick={handleUpdate} className="btn-primary">Save</button>
            <button onClick={() => setEditing(false)} className="btn-secondary">Cancel</button>
          </div>
        </div>
      )}

      {loading && <p role="status" className="mb-4 text-sm text-text-muted">Refreshing engagement status…</p>}
      {/* Severity summary */}
      {findings.length > 0 && <SeverityWidget findings={findings} />}

      <div className="grid gap-4 md:grid-cols-3 mb-6">
        <div className="card">
          <h2 className="font-medium mb-2">Report readiness</h2>
          <p className="text-2xl font-semibold">{[!!scope?.in_scope?.trim(), !!current.client_name, !!current.start_date && !!current.end_date, findings.every(f => f.description?.trim() && f.impact?.trim() && f.remediation?.trim())].filter(Boolean).length} / 4</p>
          <p className="text-xs text-text-muted mt-2">Scope, client, dates, and complete finding narratives. Empty reports are supported.</p>
          <button className="btn-ghost text-sm mt-3" onClick={() => navigate(`/e/${current.id}/report`)}>Open report workspace →</button>
        </div>
        <div className="card">
          <h2 className="font-medium mb-2">Remediation progress</h2>
          <p className="text-2xl font-semibold">{findings.filter(f => f.status === 'remediated').length} / {findings.length}</p>
          <progress aria-label="Remediated findings" className="w-full h-2 mt-3" value={findings.filter(f => f.status === 'remediated').length} max={findings.length || 1} />
          <p className="text-xs text-text-muted mt-2">{findings.filter(f => ['Critical', 'High'].includes(f.severity) && f.status !== 'remediated').length} high-priority findings remain open.</p>
        </div>
        <div className="card">
          <h2 className="font-medium mb-2">Finding status</h2>
          <div className="space-y-2">{['draft', 'confirmed', 'reported', 'remediated'].map(status => <button key={status} className="flex justify-between w-full text-sm hover:text-accent" onClick={() => navigate(`/e/${current.id}/findings?status=${status}`)}><span className="capitalize">{status}</span><span>{findings.filter(f => f.status === status).length}</span></button>)}</div>
        </div>
      </div>
      <div className="flex flex-wrap gap-2 mb-6">
        <button className="btn-secondary" onClick={() => navigate(`/e/${current.id}/scope`)}>Review scope</button>
        <button className="btn-secondary" onClick={() => navigate(`/e/${current.id}/assets`)}>Assets ({assets.length})</button>
        <button className="btn-secondary" onClick={() => navigate(`/e/${current.id}/findings`)}>Findings ({findings.length})</button>
        <button className="btn-secondary" onClick={() => navigate(`/e/${current.id}/credentials`)}>Credentials</button>
      </div>

      {/* Info panels */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
        <div className="card">
          <h3 className="text-sm font-medium text-text-primary mb-3 flex items-center gap-2"><User className="w-4 h-4" /> Client Info</h3>
          <div className="space-y-2 text-sm text-text-secondary">
            <p><span className="text-text-muted">Name:</span> {current.client_name || '—'}</p>
            <p><span className="text-text-muted">Contact:</span> {current.client_contact || '—'}</p>
          </div>
        </div>
        <div className="card">
          <h3 className="text-sm font-medium text-text-primary mb-3 flex items-center gap-2"><Calendar className="w-4 h-4" /> Timeline</h3>
          <div className="space-y-2 text-sm text-text-secondary">
            <p><span className="text-text-muted">Start:</span> {current.start_date || '—'}</p>
            <p><span className="text-text-muted">End:</span> {current.end_date || '—'}</p>
            <p><span className="text-text-muted">Status:</span> <StatusBadge status={current.status} /></p>
          </div>
        </div>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-6">
        <div className="card">
          <h3 className="text-sm font-medium text-text-primary mb-3 flex items-center gap-2"><Target className="w-4 h-4" /> In Scope</h3>
          {scope?.in_scope?.trim()
            ? <p className="text-sm text-text-secondary whitespace-pre-wrap line-clamp-4">{scope.in_scope}</p>
            : <p className="text-sm text-text-muted italic">Not defined</p>}
        </div>
        <div className="card">
          <h3 className="text-sm font-medium text-text-primary mb-3 flex items-center gap-2"><Target className="w-4 h-4" /> Out of Scope</h3>
          {scope?.out_scope?.trim()
            ? <p className="text-sm text-text-secondary whitespace-pre-wrap line-clamp-4">{scope.out_scope}</p>
            : <p className="text-sm text-text-muted italic">Not defined</p>}
        </div>
      </div>

      {/* ── Recent Activity ────────────────────────────────────────────────────── */}
      {(
        <div className="card mb-6">
          <h3 className="text-sm font-medium text-text-primary mb-3 flex items-center gap-2">
            <Clock className="w-4 h-4" /> Recent Activity
          </h3>
          <div className="space-y-2">
            {activity.length === 0 && <p className="text-sm text-text-muted">No recent activity. Updates will appear here.</p>}
            {activity.map((a) => (
              <div key={a.id} className="flex items-start gap-3 text-sm">
                <span className="text-xs text-text-muted whitespace-nowrap mt-0.5">{new Date(a.timestamp).toLocaleString()}</span>
                <span className="text-text-secondary">{a.action}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── Engagement Notes ──────────────────────────────────────────────────── */}
      <EngagementNotesPanel engagementId={current.id} />

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Engagement"
        message="Delete this engagement and all its data? This cannot be undone."
        onConfirm={() => confirmDelete(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}

function EngagementNotesPanel({ engagementId }) {
  const [notes, setNotes] = useState([]);
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState('');
  const [saving, setSaving] = useState(false);

  const loadNotes = async () => {
    try {
      const { data } = await api.get(`/engagements/${engagementId}/notes`);
      setNotes(data);
    } catch { /* empty */ }
  };

  useEffect(() => { loadNotes(); }, [engagementId]);

  const saveNote = async () => {
    if (!draft.trim()) return;
    setSaving(true);
    try {
      await api.post(`/engagements/${engagementId}/notes`, { body: draft.trim() });
      setDraft('');
      setAdding(false);
      loadNotes();
    } catch (err) { toast.error(err.message); }
    setSaving(false);
  };

  const deleteNote = async (noteId) => {
    try {
      await api.delete(`/engagement-notes/${noteId}`);
      loadNotes();
    } catch (err) { toast.error(err.message); }
  };

  return (
    <div className="card mb-6">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium flex items-center gap-2">
          <StickyNote className="w-4 h-4 text-text-muted" /> Notes
        </h3>
        {!adding && (
          <button onClick={() => setAdding(true)} className="btn-ghost text-xs flex items-center gap-1">
            <Plus className="w-3.5 h-3.5" /> Add note
          </button>
        )}
      </div>

      {adding && (
        <div className="mb-3">
          <textarea
            className="textarea text-sm w-full mb-2"
            rows={3}
            placeholder="Add a note..."
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            autoFocus
          />
          <div className="flex gap-2">
            <button onClick={saveNote} disabled={saving || !draft.trim()} className="btn-primary text-xs flex items-center gap-1">
              {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />} Save
            </button>
            <button onClick={() => { setAdding(false); setDraft(''); }} className="btn-ghost text-xs">Cancel</button>
          </div>
        </div>
      )}

      {notes.length === 0 && !adding ? (
        <p className="text-xs text-text-muted">No notes yet.</p>
      ) : (
        <div className="space-y-2">
          {notes.map(n => (
            <div key={n.id} className="group flex items-start gap-2 p-2.5 rounded-lg bg-input border border-border">
              <div className="flex-1 min-w-0">
                <p className="text-sm text-text-primary whitespace-pre-wrap">{n.body}</p>
                <p className="text-2xs text-text-muted mt-1">{new Date(n.created_at).toLocaleString()}</p>
              </div>
              <button
                onClick={() => deleteNote(n.id)}
                className="opacity-0 group-hover:opacity-100 transition-opacity text-text-muted hover:text-red-400 shrink-0"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

const SEV_CONFIG = [
  { key: 'Critical', bar: 'bg-sev-critical', text: 'text-sev-critical' },
  { key: 'High',     bar: 'bg-sev-high',     text: 'text-sev-high' },
  { key: 'Medium',   bar: 'bg-sev-medium',   text: 'text-sev-medium' },
  { key: 'Low',      bar: 'bg-sev-low',      text: 'text-sev-low' },
  { key: 'Info',     bar: 'bg-sev-info',     text: 'text-sev-info' },
];

function SeverityWidget({ findings }) {
  const counts = {};
  for (const f of findings) counts[f.severity] = (counts[f.severity] || 0) + 1;
  const total = findings.length;
  const active = SEV_CONFIG.filter(({ key }) => counts[key]);
  if (!active.length) return null;
  return (
    <div className="card mb-5">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-text-primary">Finding Summary</h3>
        <span className="text-xs text-text-muted">{total} total</span>
      </div>
      <div className="flex gap-1 h-2 rounded-full overflow-hidden mb-3">
        {SEV_CONFIG.map(({ key, bar }) =>
          counts[key] ? (
            <div
              key={key}
              className={`${bar} h-full transition-all`}
              style={{ width: `${(counts[key] / total) * 100}%` }}
              title={`${key}: ${counts[key]}`}
            />
          ) : null
        )}
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-1">
        {SEV_CONFIG.map(({ key, text }) =>
          counts[key] ? (
            <div key={key} className="flex items-center gap-1.5 text-xs">
              <span className={`font-semibold ${text}`}>{counts[key]}</span>
              <span className="text-text-muted">{key}</span>
            </div>
          ) : null
        )}
      </div>
    </div>
  );
}
