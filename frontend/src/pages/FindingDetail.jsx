import FindingLifecycle, { lifecycleDefaults } from '../components/FindingLifecycle';
import { useUnsavedChanges } from '../context/UnsavedChangesContext';
import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';
import SeverityBadge from '../components/SeverityBadge';
import StatusBadge from '../components/StatusBadge';
import MarkdownViewer from '../components/MarkdownViewer';
import MarkdownEditor from '../components/MarkdownEditor';
import AttachmentGallery from '../components/AttachmentGallery';
import { ArrowLeft, Trash2, Edit2, Save, Search, Loader2, Download, ChevronDown, StickyNote, Plus, X } from 'lucide-react';

const SEVERITIES = ['Critical', 'High', 'Medium', 'Low', 'Info'];
const STATUSES = ['draft', 'confirmed', 'reported', 'remediated'];
const PHASES = ['', 'Reconnaissance', 'Scanning and Enumeration', 'Exploitation', 'Post-Exploitation', 'Reporting'];

function NotesPanel({ findingId }) {
  const [notes, setNotes] = useState([]);
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState('');
  const [saving, setSaving] = useState(false);
  const markNoteClean = useUnsavedChanges(adding && !!draft.trim());

  const loadNotes = async () => {
    try {
      const { data } = await api.get(`/findings/${findingId}/notes`);
      setNotes(data);
    } catch { /* empty */ }
  };

  useEffect(() => { loadNotes(); }, [findingId]);

  const saveNote = async () => {
    if (!draft.trim()) return;
    setSaving(true);
    try {
      await api.post(`/findings/${findingId}/notes`, { body: draft.trim() });
      markNoteClean();
      setDraft('');
      setAdding(false);
      loadNotes();
    } catch (err) { toast.error(err.message); }
    setSaving(false);
  };

  const deleteNote = async (noteId) => {
    try {
      await api.delete(`/finding-notes/${noteId}`);
      loadNotes();
    } catch (err) { toast.error(err.message); }
  };

  return (
    <div className="card mt-6">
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

export default function FindingDetail(props = {}) {
  const params = useParams();
  return <FindingDetailWorkspace key={`${props.engagementId || params.id}:${props.selectedFindingId || params.findingId}`} {...props} />;
}

function FindingDetailWorkspace({ engagementId, selectedFindingId, embedded = false, onSaved, onLoaded } = {}) {
  const params = useParams();
  const id = engagementId || params.id;
  const findingId = selectedFindingId || params.findingId;
  const navigate = useNavigate();
  const location = useLocation();
  const backTo = location.state?.from || `/e/${id}/findings`;
  const backLabel = location.state?.fromLabel || 'Findings';
  const [finding, setFinding] = useState(null);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({});
  const baseline = useRef('');
  const dirty = editing && JSON.stringify(form) !== baseline.current;
  const markClean = useUnsavedChanges(dirty);
  const [loadError, setLoadError] = useState('');
  const [screenshots, setScreenshots] = useState([]);
  const [cveInput, setCveInput] = useState('');
  const [cveLookupLoading, setCveLookupLoading] = useState(false);
  const [allAssets, setAllAssets] = useState([]);
  const [history, setHistory] = useState([]);
  const [exportOpen, setExportOpen] = useState(false);

  const load = async () => {
    try {
      const [f, s, a, h] = await Promise.all([
        api.get(`/findings/${findingId}`),
        api.get(`/findings/${findingId}/screenshots`),
        api.get(`/engagements/${id}/assets`),
        api.get(`/findings/${findingId}/history`),
      ]);
      if (f.data.engagement_id !== Number(id)) throw new Error('This finding does not belong to the current engagement');
      setFinding(f.data);
      setHistory(h.data);
      setLoadError('');
      setScreenshots(s.data);
      setAllAssets(a.data);
      onLoaded?.();
    } catch (err) {
      if (err.name !== 'CanceledError') { setLoadError(err.message); toast.error(err.message); }
    }
  };

  useEffect(() => { load(); }, [findingId]);

  const startEdit = () => {
    const initial = {
      ...lifecycleDefaults(finding),
      title: finding.title,
      description: finding.description,
      impact: finding.impact,
      remediation: finding.remediation,
      references: finding.references || '',
      severity: finding.severity,
      cvss_score: finding.cvss_score ?? '',
      cvss_vector: finding.cvss_vector,
      status: finding.status,
      phase: finding.phase,
      asset_ids: finding.affected_assets?.map(a => a.id) ?? [],
    };
    baseline.current = JSON.stringify(initial);
    setForm(initial);
    setEditing(true);
  };

  const toggleAsset = (assetId) => {
    setForm(f => ({
      ...f,
      asset_ids: f.asset_ids.includes(assetId)
        ? f.asset_ids.filter(id => id !== assetId)
        : [...f.asset_ids, assetId],
    }));
  };

  const lookupCve = async () => {
    const cve = cveInput.trim().toUpperCase();
    if (!/^CVE-\d{4}-\d{4,}$/.test(cve)) {
      toast.error('Enter a valid CVE ID (e.g. CVE-2021-44228)');
      return;
    }
    const cached = sessionStorage.getItem(`cve:${cve}`);
    if (cached) {
      applyCveData(cve, JSON.parse(cached));
      return;
    }
    setCveLookupLoading(true);
    try {
      const res = await fetch(`https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=${cve}`);
      if (!res.ok) throw new Error(`NVD API returned ${res.status}`);
      const json = await res.json();
      const vuln = json.vulnerabilities?.[0]?.cve;
      if (!vuln) { toast.error('CVE not found in NVD'); return; }
      const metric = vuln.metrics?.cvssMetricV31?.[0] || vuln.metrics?.cvssMetricV30?.[0] || vuln.metrics?.cvssMetricV2?.[0];
      const data = {
        score: metric?.cvssData?.baseScore ?? null,
        vector: metric?.cvssData?.vectorString ?? '',
        description: vuln.descriptions?.find(d => d.lang === 'en')?.value ?? '',
      };
      sessionStorage.setItem(`cve:${cve}`, JSON.stringify(data));
      applyCveData(cve, data);
    } catch (err) {
      toast.error(`CVE lookup failed: ${err.message}`);
    } finally {
      setCveLookupLoading(false);
    }
  };

  const applyCveData = (cve, data) => {
    setForm(prev => ({
      ...prev,
      cvss_score: data.score != null ? String(data.score) : prev.cvss_score,
      cvss_vector: data.vector || prev.cvss_vector,
      description: prev.description
        ? `${prev.description}\n\n**NVD:** ${data.description}`
        : data.description,
      references: prev.references
        ? `${prev.references}\nhttps://nvd.nist.gov/vuln/detail/${cve}`
        : `https://nvd.nist.gov/vuln/detail/${cve}`,
    }));
    toast.success(`${cve} data applied`);
  };

  const handleSave = async () => {
    if (form.cvss_score !== '') {
      const score = parseFloat(form.cvss_score);
      if (isNaN(score) || score < 0 || score > 10) { toast.error('CVSS score must be between 0.0 and 10.0'); return; }
    }
    try {
      const payload = { ...form, cvss_score: form.cvss_score !== '' ? parseFloat(form.cvss_score) : null };
      await api.patch(`/findings/${findingId}`, payload);
      toast.success('Finding updated');
      markClean();
      setEditing(false);
      onSaved?.();
      load();
    } catch (err) { toast.error(err.message); }
  };

  const uploadFile = async (files) => {
    const file = files[0];
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    formData.append('caption', '');
    try {
      await api.post(`/findings/${findingId}/screenshots`, formData);
      load();
      toast.success('Evidence uploaded');
    } catch (err) { toast.error(err.message); }
  };

  const deleteFile = async (scId) => {
    try {
      await api.delete(`/screenshots/${scId}`);
      load();
    } catch (err) { toast.error(err.message); }
  };

  if (loadError) return <div role="alert" className="text-red-400">Could not load finding: {loadError}. <button onClick={load} className="btn-secondary">Retry</button></div>;
  if (!finding) return <div role="status" className="text-text-muted">Loading finding…</div>;

  return (
    <div>
      {!embedded && <button onClick={() => navigate(backTo)} className="btn-ghost mb-4 flex items-center gap-2">
        <ArrowLeft className="w-4 h-4" /> Back to {backLabel}
      </button>}

      <div className="page-header">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <h1 className="page-title">{finding.title}</h1>
          <SeverityBadge severity={finding.severity} />
          <StatusBadge status={finding.status} />
        </div>
        <div className="flex items-center gap-2">
          {!editing && (
            <div className="relative">
              <button
                type="button"
                onClick={() => setExportOpen((o) => !o)}
                className="btn-secondary flex items-center gap-2"
              >
                <Download className="w-4 h-4" />
                Export
                <ChevronDown className="w-3.5 h-3.5" />
              </button>
              {exportOpen && (
                <div
                  className="absolute right-0 top-full mt-1 w-44 bg-card border border-border rounded-lg shadow-xl z-20 overflow-hidden"
                  onMouseLeave={() => setExportOpen(false)}
                >
                  <button
                    type="button"
                    className="w-full text-left px-4 py-2.5 text-sm hover:bg-white/5 transition-colors flex items-center gap-2"
                    onClick={() => { window.open(`/api/findings/${findingId}/report/download?format=html`, '_blank'); setExportOpen(false); }}
                  >
                    <Download className="w-3.5 h-3.5 text-text-muted" /> HTML
                  </button>
                  <button
                    type="button"
                    className="w-full text-left px-4 py-2.5 text-sm hover:bg-white/5 transition-colors flex items-center gap-2"
                    onClick={() => { window.open(`/api/findings/${findingId}/report/download?format=pdf`, '_blank'); setExportOpen(false); }}
                  >
                    <Download className="w-3.5 h-3.5 text-text-muted" /> PDF
                  </button>
                </div>
              )}
            </div>
          )}
          {editing && <button className="btn-secondary" onClick={() => { if (!dirty || window.confirm('Discard unsaved finding changes?')) { markClean(); setEditing(false); } }}>Cancel</button>}
          <button onClick={editing ? handleSave : startEdit} className="btn-primary flex items-center gap-2">
            {editing ? <><Save className="w-4 h-4" /> Save</> : <><Edit2 className="w-4 h-4" /> Edit</>}
          </button>
        </div>
      </div>

      {editing ? (
        <div className="space-y-4 mb-6">
          <FindingLifecycle value={form} onChange={setForm} evidence={screenshots} />
          <div className="card">
            <label className="label mb-2 block">Affected Assets</label>
            <div className="flex flex-wrap gap-2">
              {allAssets.length === 0 && <span className="text-xs text-text-muted">No assets in this engagement</span>}
              {allAssets.map(a => {
                const selected = form.asset_ids?.includes(a.id);
                return (
                  <button
                    key={a.id}
                    type="button"
                    onClick={() => toggleAsset(a.id)}
                    className={`inline-flex items-center gap-1.5 px-2 py-1 rounded text-xs border transition-colors ${selected ? 'bg-accent/20 border-accent text-accent' : 'bg-transparent border-border text-text-muted hover:border-accent/50 hover:text-text-secondary'}`}
                  >
                    {selected && <span className="w-1.5 h-1.5 rounded-full bg-accent shrink-0" />}
                    {a.name}{a.target ? ` (${a.target})` : ''}
                  </button>
                );
              })}
            </div>
          </div>
          <div className="card">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
              <div className="col-span-2"><label className="label" htmlFor="finding-title">Title</label><input className="input" id="finding-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></div>
              <div>
                <label className="label" htmlFor="finding-severity">Severity</label>
                <select className="input" id="finding-severity" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
                  {SEVERITIES.map(s => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="finding-status">Status</label>
                <select className="input" id="finding-status" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                  {STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="finding-phase">Phase</label>
                <select className="input" id="finding-phase" value={form.phase} onChange={(e) => setForm({ ...form, phase: e.target.value })}>
                  {PHASES.map(p => <option key={p} value={p}>{p || 'Select...'}</option>)}
                </select>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div><label className="label" htmlFor="finding-cvss_score">CVSS Score</label><input type="number" step="0.1" min="0" max="10" className="input" id="finding-cvss_score" value={form.cvss_score} onChange={(e) => setForm({ ...form, cvss_score: e.target.value })} /></div>
                <div><label className="label" htmlFor="finding-cvss_vector">CVSS Vector</label><input className="input" id="finding-cvss_vector" value={form.cvss_vector} onChange={(e) => setForm({ ...form, cvss_vector: e.target.value })} /></div>
              </div>
            </div>

            {/* CVE Lookup */}
            <div className="mb-4 p-3 rounded-lg bg-input border border-border">
              <label className="label mb-2 flex items-center gap-1.5"><Search className="w-3.5 h-3.5" /> CVE Lookup (NVD)</label>
              <div className="flex gap-2">
                <input
                  className="input flex-1 font-mono text-xs"
                  placeholder="CVE-2021-44228"
                  value={cveInput}
                  onChange={(e) => setCveInput(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && lookupCve()}
                />
                <button
                  type="button"
                  onClick={lookupCve}
                  disabled={cveLookupLoading}
                  className="btn-secondary flex items-center gap-1.5 text-xs"
                >
                  {cveLookupLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
                  Lookup
                </button>
              </div>
              <p className="text-2xs text-text-muted mt-1.5">Auto-fills CVSS score, vector, description, and adds NVD reference link.</p>
            </div>

            <div className="mb-4">
              <label className="label block mb-1" htmlFor="finding-description">Description (Markdown)</label>
              <MarkdownEditor id="finding-description" value={form.description ?? ''} onChange={(v) => setForm(prev => ({ ...prev, description: v }))} minHeight={embedded ? '200px' : '480px'} />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
              <div>
                <label className="label block mb-1" htmlFor="finding-impact">Impact</label>
                <MarkdownEditor id="finding-impact" value={form.impact ?? ''} onChange={(v) => setForm(prev => ({ ...prev, impact: v }))} minHeight={embedded ? '140px' : '320px'} />
              </div>
              <div>
                <label className="label block mb-1" htmlFor="finding-remediation">Remediation</label>
                <MarkdownEditor id="finding-remediation" value={form.remediation ?? ''} onChange={(v) => setForm(prev => ({ ...prev, remediation: v }))} minHeight={embedded ? '140px' : '320px'} />
              </div>
            </div>
            <div>
              <label className="label" htmlFor="finding-references">References (one URL per line)</label>
              <textarea className="textarea text-xs font-mono" rows={3} placeholder="https://nvd.nist.gov/vuln/detail/CVE-..." id="finding-references" value={form.references ?? ''} onChange={(e) => setForm({ ...form, references: e.target.value })} />
            </div>
          </div>
          <button onClick={() => { if (!dirty || window.confirm('Discard unsaved finding changes?')) { markClean(); setEditing(false); } }} className="btn-secondary">Cancel</button>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Meta */}
          <div className="card">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
              <div><span className="text-text-muted">CVSS:</span> <span className="text-text-primary font-medium">{finding.cvss_score ?? '—'}</span></div>
              <div><span className="text-text-muted">Vector:</span> <span className="text-text-secondary font-mono text-xs">{finding.cvss_vector || '—'}</span></div>
              <div><span className="text-text-muted">Phase:</span> <span className="text-text-secondary">{finding.phase || '—'}</span></div>
              <div><span className="text-text-muted">Updated:</span> <span className="text-text-secondary">{new Date(finding.updated_at).toLocaleDateString()}</span></div>
            </div>
          </div>

          {/* Affected assets */}
          {finding.affected_assets?.length > 0 && (
            <div className="card">
              <h3 className="text-sm font-medium mb-2">Affected Assets</h3>
              <div className="flex gap-2 flex-wrap">
                {finding.affected_assets.map(a => (
                  <span key={a.id} className="inline-flex items-center px-2 py-1 rounded bg-accent/10 text-accent text-xs cursor-pointer" onClick={() => navigate(`/e/${id}/assets/${a.id}`, { state: { from: `/e/${id}/findings/${findingId}`, fromLabel: finding?.title || 'Finding' } })}>
                    {a.name} ({a.target})
                  </span>
                ))}
              </div>
            </div>
          )}

          <FindingLifecycle value={finding} evidence={screenshots} history={history} />
          {/* Description, Impact, Remediation */}
          <div className="card">
            <h3 className="text-sm font-medium mb-3">Description</h3>
            <MarkdownViewer content={finding.description} />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="card">
              <h3 className="text-sm font-medium mb-3">Impact</h3>
              <MarkdownViewer content={finding.impact} />
            </div>
            <div className="card">
              <h3 className="text-sm font-medium mb-3">Remediation</h3>
              <MarkdownViewer content={finding.remediation} />
            </div>
          </div>
          {finding.references && (
            <div className="card">
              <h3 className="text-sm font-medium mb-3">References</h3>
              <div className="space-y-1">
                {finding.references.split('\n').filter(Boolean).map((ref, i) => (
                  <a key={i} href={ref.trim()} target="_blank" rel="noopener noreferrer" className="block text-xs text-accent hover:underline font-mono truncate">
                    {ref.trim()}
                  </a>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Evidence */}
      <div className="mt-6">
        <AttachmentGallery
          attachments={screenshots}
          onUpload={uploadFile}
          onDelete={deleteFile}
          title="Evidence"
        />
      </div>

      <NotesPanel findingId={findingId} />
    </div>
  );
}
