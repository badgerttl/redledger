import { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { FileText, Image as ImageIcon, Upload, Download } from 'lucide-react';
import api from '../api/client';
import { useUnsavedChanges, useUnsavedRegistry } from '../context/UnsavedChangesContext';

export default function Evidence() {
  const { id } = useParams();
  return <EvidenceLibrary key={id} engagementId={id} />;
}

function EvidenceLibrary({ engagementId }) {
  const registry = useUnsavedRegistry();
  const select = id => { if (id === selected) return; if (registry?.hasDirty() && !window.confirm("Discard unsaved evidence changes?")) return; registry?.discardAll(); setSelected(id); };
  const [items, setItems] = useState([]);
  const [findings, setFindings] = useState([]);
  const [selected, setSelected] = useState(null);
  const [archived, setArchived] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [caption, setCaption] = useState('');
  const [capturedAt, setCapturedAt] = useState('');
  const upload = useRef(null);
  const load = async () => {
    try {
      const [e, f] = await Promise.all([
        api.get(`/engagements/${engagementId}/evidence?include_archived=${archived}`),
        api.get(`/engagements/${engagementId}/findings`),
      ]);
      setItems(e.data); setFindings(f.data); setError('');
    } catch (err) { setError(err.message); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); }, [archived]);
  const add = async (event) => {
    event.preventDefault();
    if (registry?.hasDirty()) { toast.error("Save evidence changes before uploading another file"); return; }
    const file = upload.current.files[0];
    if (!file) return;
    const data = new FormData(); data.append('file', file); data.append('caption', caption);
    if (capturedAt) data.append('captured_at', capturedAt);
    setBusy(true);
    try {
      const result = await api.post(`/engagements/${engagementId}/evidence`, data);
      upload.current.value = ''; setCaption(''); setCapturedAt(''); setSelected(result.data.id);
      await load(); toast.success('Original evidence preserved');
    } catch (err) { toast.error(err.message); }
    finally { setBusy(false); }
  };
  const active = items.find(item => item.id === selected);
  return <div className="space-y-5">
    <header><p className="eyebrow mb-1.5">Work</p><h1 className="page-title">Evidence library</h1><p className="text-sm text-text-muted mt-1.5">Preserve originals, link findings, and prepare redacted copies for review.</p></header>
    <div className="card card-flush p-0">
    <div className="px-4 py-3 border-b border-border flex items-center gap-2"><Upload className="w-4 h-4 text-text-muted" /><h2 className="section-heading">Add evidence</h2><span className="text-xs text-text-muted ml-auto">Images or PDF · up to 50 MB</span></div>
    <form onSubmit={add} className="p-4 grid md:grid-cols-2 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1fr)_auto] gap-3 items-end" aria-label="Upload evidence">
      <label className="text-sm">Original file<input ref={upload} type="file" required accept="image/png,image/jpeg,image/gif,image/webp,application/pdf" className="input mt-1 file:mr-2 file:border-0 file:bg-transparent file:text-xs file:font-medium file:text-text-secondary" /></label>
      <label className="text-sm">Caption<input className="input mt-1" value={caption} onChange={e => setCaption(e.target.value)} /></label>
      <label className="text-sm">Capture date<input type="datetime-local" className="input mt-1" value={capturedAt} onChange={e => setCapturedAt(e.target.value)} /></label>
      <button className="btn-primary" disabled={busy}>{busy ? 'Uploading…' : 'Upload evidence'}</button>
    </form>
    </div>
    <div className="flex flex-wrap items-center justify-between gap-3"><p className="eyebrow">Library <span className="ml-2 text-text-muted normal-case tracking-normal font-normal">{items.length} file{items.length !== 1 ? 's' : ''}</span></p>
    <label className="flex items-center gap-2 text-xs text-text-secondary"><input type="checkbox" checked={archived} onChange={e => { if (registry?.hasDirty() && !window.confirm("Discard unsaved evidence changes?")) return; registry?.discardAll(); setSelected(null); setArchived(e.target.checked); }} />Include archived evidence</label></div>
    {error && <div role="alert" className="card p-4 text-red-400">{error}<button className="btn-secondary ml-3" onClick={load}>Retry</button></div>}
    {loading ? <p role="status">Loading evidence…</p> : <div className="grid xl:grid-cols-[minmax(260px,0.8fr)_minmax(0,1.7fr)] gap-4 items-start">
      <div className="card card-flush p-0 overflow-hidden" aria-label="Evidence items">
        {!items.length && <p className="p-5 text-sm text-text-muted">No evidence yet. Upload an original image or PDF to begin.</p>}
        {items.map(item => <button key={item.id} className={`flex gap-3 p-4 text-left w-full min-w-0 border-b last:border-b-0 border-border transition-colors hover:bg-input ${selected === item.id ? 'bg-input' : ''}`} aria-pressed={selected === item.id} onClick={() => select(item.id)}>
          <span className={`mt-0.5 shrink-0 ${selected === item.id ? 'text-accent' : 'text-text-muted'}`}>{/\.(png|jpe?g|gif|webp)$/i.test(item.filename) ? <ImageIcon className="w-4 h-4" /> : <FileText className="w-4 h-4" />}</span>
          <span className="min-w-0"><span className="text-sm font-medium block break-words">{item.caption || item.filename}</span>
          <span className="text-xs text-text-muted block mt-1">{item.is_redacted ? `Redacted copy · original #${item.original_id}` : 'Original'}{item.archived ? ' · Archived' : ''} · {item.finding_ids.length} linked findings</span>
          <span className={`text-xs ${item.integrity === 'verified' ? 'text-text-muted' : 'text-red-400'}`}>{item.integrity === 'verified' ? 'Integrity verified' : item.integrity}</span></span>
        </button>)}
      </div>
      {active ? <EvidenceDetail key={active.id} evidence={active} findings={findings} onSaved={load} onCreated={async item => { await load(); setSelected(item.id); }} /> : <p className="card p-6 text-sm text-text-muted border-dashed">Select evidence to inspect its provenance, edit links, or create a redacted copy.</p>}
    </div>}
  </div>;
}

function EvidenceDetail({ evidence, findings, onSaved, onCreated }) {
  const initial = { caption: evidence.caption, captured_at: evidence.captured_at, finding_ids: evidence.finding_ids };
  const [form, setForm] = useState(initial);
  const baseline = useRef(JSON.stringify(initial));
  const dirty = JSON.stringify(form) !== baseline.current;
  const markClean = useUnsavedChanges(dirty);
  const [rectangle, setRectangle] = useState([0, 0, 20, 20]);
  const [dimensions, setDimensions] = useState(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const image = /\.(png|jpe?g|gif|webp)$/i.test(evidence.filename);
  const fileUrl = `/api/screenshots/${evidence.id}/file`;
  const save = async event => {
    event.preventDefault(); setBusy(true);
    try {
      await api.patch(`/screenshots/${evidence.id}`, form);
      baseline.current = JSON.stringify(form); markClean(); await onSaved(); toast.success('Evidence updated');
    } catch (err) { toast.error(err.message); }
    finally { setBusy(false); }
  };
  const archive = async () => {
    if (dirty && !window.confirm('Discard unsaved evidence changes?')) return;
    setBusy(true);
    try { await api.patch(`/screenshots/${evidence.id}`, { archived: !evidence.archived }); setForm(initial); baseline.current = JSON.stringify(initial); markClean(); await onSaved(); }
    catch (err) { toast.error(err.message); }
    finally { setBusy(false); }
  };
  const redact = async () => {
    if (dirty) { toast.error('Save metadata before creating a redacted copy'); return; }
    setBusy(true);
    try {
      const response = await api.post(`/screenshots/${evidence.id}/redactions`, { rectangles: [rectangle], note });
      await onCreated(response.data); toast.success('Redacted copy created; original retained');
    } catch (err) { toast.error(err.message); }
    finally { setBusy(false); }
  };
  return <section className="card card-flush p-0 min-w-0 overflow-hidden" aria-label="Evidence details">
    <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-border"><div className="min-w-0"><p className="eyebrow mb-1">{evidence.is_redacted ? 'Redacted copy' : 'Original evidence'}</p><h2 className="section-heading break-all">{evidence.filename}</h2></div><a className="btn-secondary inline-flex items-center gap-2 text-xs" href={fileUrl}><Download className="w-3.5 h-3.5" />Download {evidence.is_redacted ? 'copy' : 'original'}</a></div>
    <div className="p-4 space-y-4">
    {image && <div className="surface-muted p-4 rounded-lg"><p className="eyebrow mb-3">Redaction preview</p><div className="relative w-fit max-w-full mx-auto">
      <img src={fileUrl} alt={evidence.caption || evidence.filename} className="max-w-full max-h-[360px] rounded-sm" onLoad={e => setDimensions([e.target.naturalWidth, e.target.naturalHeight])} />
      {dimensions && <div aria-hidden="true" className="absolute bg-black/90 border-2 border-accent pointer-events-none" style={{ left: `${100 * rectangle[0] / dimensions[0]}%`, top: `${100 * rectangle[1] / dimensions[1]}%`, width: `${100 * rectangle[2] / dimensions[0]}%`, height: `${100 * rectangle[3] / dimensions[1]}%` }} />}
    </div></div>}
    <p className="text-xs leading-relaxed text-text-muted break-all font-mono">SHA-256: {evidence.sha256 || 'Unavailable — check original file'}<br />Integrity: {evidence.integrity}</p>
    {evidence.is_redacted && <p className="text-sm">Derived from original #{evidence.original_id}. {evidence.redaction_note}</p>}
    <form onSubmit={save} className="space-y-3">
      <h3 className="section-heading border-t border-border pt-4">Details and links</h3>
      <label className="block text-sm">Evidence caption<textarea className="textarea mt-1" value={form.caption} onChange={e => setForm({ ...form, caption: e.target.value })} /></label>
      <label className="block text-sm">Captured at (ISO date/time)<input className="input mt-1" value={form.captured_at} onChange={e => setForm({ ...form, captured_at: e.target.value })} /></label>
      <fieldset><legend className="text-sm font-medium mb-2">Linked findings</legend><div className="max-h-48 overflow-y-auto space-y-2">
        {!findings.length && <p className="text-sm text-text-muted">No findings in this engagement.</p>}
        {findings.map(finding => <label key={finding.id} className="flex items-start gap-2 text-sm"><input type="checkbox" checked={form.finding_ids.includes(finding.id)} onChange={e => setForm({ ...form, finding_ids: e.target.checked ? [...form.finding_ids, finding.id] : form.finding_ids.filter(id => id !== finding.id) })} /><span>{finding.title}</span></label>)}
      </div></fieldset>
      <div className="flex flex-wrap gap-2"><button className="btn-primary" disabled={busy || !dirty}>Save metadata</button><button type="button" className="btn-ghost" disabled={busy} onClick={archive}>{evidence.archived ? 'Restore to library' : 'Archive evidence'}</button></div>
    </form>
    {image && <fieldset className="border-t border-border pt-4 space-y-3"><legend className="section-heading pt-3">Create redacted copy</legend>
      <p className="text-sm text-text-muted">Set a rectangle in original image pixels. Black pixels replace that area in a new PNG; inspect the result before sharing. Repeat on a copy for additional areas.</p>
      {dimensions && <p className="text-xs text-text-muted">Original dimensions: {dimensions[0]} × {dimensions[1]} pixels</p>}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">{['X', 'Y', 'Width', 'Height'].map((label, i) => <label key={label} className="text-sm">{label}<input className="input mt-1" type="number" min={i < 2 ? 0 : 1} value={rectangle[i]} onChange={e => setRectangle(rectangle.map((v, n) => n === i ? Number(e.target.value) : v))} /></label>)}</div>
      <label className="block text-sm">Redaction reason<input className="input mt-1" value={note} onChange={e => setNote(e.target.value)} /></label>
      <button className="btn-secondary" disabled={busy || dirty} onClick={redact}>Create redacted copy</button>
    </fieldset>}
    <p className="text-xs text-text-muted">Archiving hides evidence from new finding attachments and reports. Original bytes remain in private recovery backups.</p>
    </div>
  </section>;
}
