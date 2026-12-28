import { useState, useEffect, useRef } from 'react';
import { useParams } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';
import SeverityBadge from '../components/SeverityBadge';
import { useAuth } from '../components/AuthGate';
import { FileText, Download, Loader2, Eye, EyeOff, CheckSquare, Square, RefreshCw } from 'lucide-react';

export default function Report() {
  const { id } = useParams();
  return <ReportWorkspace key={id} id={id} />;
}

function ReportWorkspace({ id }) {
  const session = useAuth();
  const [options, setOptions] = useState({ template: 'technical', audience: 'client', include_evidence: true, include_internal_notes: false, selected_evidence_ids: null, branding: { organization: 'RedLedger', title: 'Penetration Test Report', footer: 'Confidential', accent: '#6366f1' } });
  const [revisions, setRevisions] = useState([]);
  const [workspaceError, setWorkspaceError] = useState('');
  const [evidence, setEvidence] = useState([]);
  const [readiness, setReadiness] = useState(null);
  const [checking, setChecking] = useState(false);
  const [reviewComment, setReviewComment] = useState('');
  const [reviewing, setReviewing] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generated, setGenerated] = useState(null);
  const [findings, setFindings] = useState([]);
  const [findingsLoading, setFindingsLoading] = useState(true);
  const [findingsError, setFindingsError] = useState('');
  const [excluded, setExcluded] = useState(new Set());
  const [previewHtml, setPreviewHtml] = useState('');
  const [previewLoading, setPreviewLoading] = useState(false);
  const [showPreview, setShowPreview] = useState(false);
  const iframeRef = useRef(null);
  const selectedRevision = revisions.find(r => r.revision_id === generated);
  const payload = () => ({ ...options, excluded_finding_ids: [...excluded] });
  const refreshHistory = async () => {
    const { data } = await api.get(`/engagements/${id}/report/revisions`);
    setRevisions(data);
    return data;
  };
  const updateOptions = (changes) => {
    setOptions(prev => ({ ...prev, ...changes }));
    setGenerated(null); setShowPreview(false); setReadiness(null);
  };
  const checkReadiness = async () => {
    setChecking(true);
    try { setReadiness((await api.post(`/engagements/${id}/report/readiness`, payload())).data); }
    catch (err) { toast.error(err.message); }
    finally { setChecking(false); }
  };
  const submitReview = async (decision) => {
    setReviewing(true);
    try {
      await api.post(`/engagements/${id}/report/revisions/${generated}/reviews`, { decision, comment: reviewComment });
      setReviewComment(''); await refreshHistory(); toast.success('Review recorded');
    } catch (err) { toast.error(err.message); }
    finally { setReviewing(false); }
  };

  useEffect(() => {
    setGenerated(null);
    setExcluded(new Set());
    setPreviewHtml('');
    setShowPreview(false);
    Promise.all([refreshHistory(), api.get(`/engagements/${id}/evidence`)]).then(([history, files]) => {
      setEvidence(files.data);
    }).catch(err => setWorkspaceError(err.message));
    api.get(`/engagements/${id}/findings`)
      .then(({ data }) => setFindings(data))
      .catch((err) => setFindingsError(err.message))
      .finally(() => setFindingsLoading(false));
  }, [id]);

  const toggleExclude = (fid) => {
    setGenerated(null);
    setShowPreview(false);
    setReadiness(null);
    setExcluded(prev => {
      const next = new Set(prev);
      next.has(fid) ? next.delete(fid) : next.add(fid);
      return next;
    });
  };

  const toggleAll = () => {
    setGenerated(null);
    setShowPreview(false);
    setReadiness(null);
    if (excluded.size === findings.length) {
      setExcluded(new Set());
    } else {
      setExcluded(new Set(findings.map(f => f.id)));
    }
  };


  const loadPreview = async () => {
    setPreviewLoading(true);
    setPreviewHtml('');
    setShowPreview(true);
    try {
      let revision = generated;
      if (!revision) {
        const response = await api.post(`/engagements/${id}/report`, payload());
        revision = response.data.revision_id;
        setGenerated(revision);
        await refreshHistory();
      }
      const { data } = await api.get(`/engagements/${id}/report/preview?revision_id=${revision}`);
      setPreviewHtml(data);
    } catch (err) { toast.error(err.message); }
    setPreviewLoading(false);
  };

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      const { data } = await api.post(`/engagements/${id}/report`, payload());
      toast.success('Report generated');
      setGenerated(data.revision_id);
      await refreshHistory();
      setShowPreview(false);
    } catch (err) { toast.error(err.message); }
    setGenerating(false);
  };

  const handleDownload = (format) => {
    window.open(`/api/engagements/${id}/report/download?format=${format}&revision_id=${generated}`, '_blank');
  };

  const includedCount = findings.length - excluded.size;

  return (
    <div>
      <div className="page-header">
        <div><p className="eyebrow mb-1.5">Delivery</p><h1 className="page-title">Report</h1><p className="text-sm text-text-muted mt-1.5">Prepare a version, review its content, and deliver consistent files.</p></div>
        <span className="text-xs text-text-muted tabular-nums">{revisions.length} saved version{revisions.length !== 1 ? 's' : ''}</span>
      </div>
      {workspaceError && <p role="alert" className="card mb-4 text-red-400">Could not load report history or evidence: {workspaceError}. Reload to retry.</p>}
      <div className="grid lg:grid-cols-[minmax(0,1.6fr)_minmax(260px,1fr)] gap-4 items-start">
        <div className="min-w-0 space-y-4">
      <div className="card">
        <div className="mb-4"><p className="eyebrow mb-1.5">01 · Configure</p><h2 className="section-heading">Report content and branding</h2></div>
        <div className="grid sm:grid-cols-2 gap-3">
          <label className="label">Template<select aria-label="Template" className="input mt-1" value={options.template} onChange={e => updateOptions({ template: e.target.value })}><option value="technical">Technical — detailed findings</option><option value="executive">Executive — impact and remediation</option></select></label>
          <label className="label">Audience<select aria-label="Audience" className="input mt-1" value={options.audience} onChange={e => updateOptions({ audience: e.target.value, include_internal_notes: false })}><option value="client">Client-facing</option><option value="internal">Internal</option></select></label>
          {['title', 'organization', 'footer'].map(key => <label key={key} className={`label ${key === 'title' ? 'sm:col-span-2' : ''}`}>{key.charAt(0).toUpperCase() + key.slice(1)}<input className="input mt-1" maxLength={key === 'footer' ? 300 : 160} value={options.branding[key]} onChange={e => updateOptions({ branding: { ...options.branding, [key]: e.target.value } })} /></label>)}
          <label className="label">Accent color<input type="color" className="input mt-1 h-10 max-w-[120px]" value={options.branding.accent} onChange={e => updateOptions({ branding: { ...options.branding, accent: e.target.value } })} /></label>
        </div>
        <label className="flex items-start gap-2 mt-3 text-sm"><input type="checkbox" checked={options.include_evidence} onChange={e => updateOptions({ include_evidence: e.target.checked })} />Include linked evidence</label>
        {options.audience === 'internal' && <label className="flex items-start gap-2 mt-3 text-sm"><input type="checkbox" checked={options.include_internal_notes} onChange={e => updateOptions({ include_internal_notes: e.target.checked })} />Include internal engagement and finding notes</label>}
        <p className="text-xs text-text-muted mt-3">Client reports exclude internal notes. Review selected text and evidence for sensitive content before delivery. Executive reports omit technical descriptions and references.</p>
        {options.include_evidence && <details className="mt-4 border-t border-border pt-3 text-sm">
          <summary className="cursor-pointer font-medium text-text-secondary">Evidence selection</summary>
          <p className="text-xs text-text-muted my-2">Automatic selection uses linked evidence and prefers redacted copies for client reports. Custom selection includes exactly the checked files, including originals if selected.</p>
          <label className="flex gap-2 items-center"><input type="checkbox" checked={options.selected_evidence_ids === null} onChange={e => updateOptions({ selected_evidence_ids: e.target.checked ? null : [] })} />Automatic selection</label>
          {options.selected_evidence_ids !== null && <div className="space-y-2 mt-2">{evidence.filter(e => !e.archived && e.finding_ids?.some(fid => !excluded.has(fid))).map(e => <label key={e.id} className="flex gap-2 items-center"><input type="checkbox" checked={options.selected_evidence_ids.includes(e.id)} onChange={event => updateOptions({ selected_evidence_ids: event.target.checked ? [...options.selected_evidence_ids, e.id] : options.selected_evidence_ids.filter(v => v !== e.id) })} /><span>{e.filename}{e.original_id ? ' (redacted copy)' : ' (original)'}</span></label>)}{!evidence.length && <p>No evidence uploaded.</p>}</div>}
        </details>}
      </div>
      {/* Finding inclusion */}
      <div className="card">
        <p className="eyebrow mb-1.5">02 · Select content</p>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h2 className="section-heading">
            Findings to Include
            <span className="ml-2 text-sm font-normal text-text-muted">({includedCount} of {findings.length})</span>
          </h2>
          {findings.length > 0 && (
            <button onClick={toggleAll} disabled={generating || previewLoading || findingsLoading || !!findingsError} className="btn-ghost text-xs">
              {excluded.size === findings.length ? 'Include all' : 'Exclude all'}
            </button>
          )}
        </div>
        {findingsLoading ? (
          <p role="status" className="text-sm text-text-muted">Loading findings…</p>
        ) : findingsError ? (
          <p role="alert" className="text-sm text-red-400">Could not load findings: {findingsError}. Reload this page to retry.</p>
        ) : findings.length === 0 ? (
          <p className="text-sm text-text-muted">No findings in this engagement.</p>
        ) : (
          <div className="divide-y divide-border border border-border rounded-lg overflow-hidden">
            {findings.map(f => {
              const isExcluded = excluded.has(f.id);
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => toggleExclude(f.id)}
                  aria-pressed={!isExcluded}
                  disabled={generating || previewLoading || findingsLoading || !!findingsError}
                  className={`w-full flex items-center gap-3 px-3 py-2.5 text-left transition-colors ${
                    isExcluded
                      ? 'bg-input text-text-muted opacity-60'
                      : 'bg-transparent hover:bg-input'
                  }`}
                >
                  {isExcluded
                    ? <Square className="w-4 h-4 text-text-muted shrink-0" />
                    : <CheckSquare className="w-4 h-4 text-accent shrink-0" />}
                  <span className="flex-1 text-sm text-text-primary truncate">{f.title}</span>
                  <SeverityBadge severity={f.severity} />
                  <span className={`text-xs px-1.5 py-0.5 rounded ${
                    f.status === 'draft' ? 'bg-yellow-500/10 text-yellow-400' : 'bg-accent/10 text-accent'
                  }`}>{f.status}</span>
                </button>
              );
            })}
          </div>
        )}
      </div>

        </div>
        <div className="min-w-0 space-y-4">
      <div className="card">
        <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="section-heading">Readiness validation</h2><button className="btn-secondary text-xs" onClick={checkReadiness} disabled={checking || findingsLoading || !!findingsError}>{checking ? 'Checking…' : 'Check readiness'}</button></div>
        {readiness ? <><ul className="divide-y divide-border text-sm mt-3">{readiness.checks.map(check => <li key={check.key} className="py-2.5 leading-relaxed">{check.passed ? '✓' : check.blocking ? 'Blocked:' : 'Review:'} {check.label}</li>)}</ul><p className="text-xs text-text-muted mt-3">{readiness.notice}</p></> : <p className="text-sm text-text-muted mt-2">Check the current selection before generating. Missing or changed evidence blocks generation; incomplete editorial fields remain review warnings.</p>}
      </div>
      {revisions.length > 0 && <div className="card">
        <p className="eyebrow mb-3">Saved versions</p><label className="label">Version history<select aria-label="Version history" className="input mt-1" value={generated || ''} onChange={e => { setGenerated(e.target.value || null); setShowPreview(false); }}><option value="">New report from current controls</option>{revisions.map((r, index) => <option key={r.revision_id} value={r.revision_id}>Version {revisions.length - index} · {new Date(r.generated_at).toLocaleString()} · {r.options.audience} / {r.options.template}</option>)}</select></label>
        {selectedRevision && <p className="text-xs text-text-muted mt-2">Preview and downloads use this frozen version ({selectedRevision.selected_finding_ids.length} findings). Generate Report creates a new version from the current configuration.</p>}
      </div>}
      <details className="card">
        <summary className="cursor-pointer"><h2 className="section-heading inline">Report Checklist</h2></summary>
        <div className="space-y-2 text-xs leading-relaxed text-text-muted mt-3">
          <p>Before generating, ensure you have:</p>
          <ul className="list-disc list-inside space-y-1 ml-2">
            <li>Defined the engagement scope (in-scope and out-of-scope)</li>
            <li>Created findings with complete descriptions, impact, and remediation</li>
            <li>Assigned CVSS scores to all findings</li>
            <li>Attached evidence screenshots to findings</li>
            <li>Documented client info and rules of engagement</li>
            <li>Completed methodology checklists</li>
          </ul>
        </div>
      </details>
        </div>
      </div>
      {/* Actions */}
      <div className="card my-4 flex flex-wrap items-center justify-between gap-4">
        <div><p className="eyebrow mb-1.5">03 · Generate</p><h2 className="section-heading">Create a report version</h2><p className="text-xs text-text-muted mt-1.5">Each version preserves the selected content across every format.</p></div>
        <div className="flex flex-wrap gap-2">
          <button onClick={loadPreview} disabled={previewLoading || generating || findingsLoading || !!findingsError} className="btn-secondary flex items-center gap-2">
            {previewLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Eye className="w-4 h-4" />}
            Preview
          </button>
          <button onClick={handleGenerate} disabled={generating || previewLoading || findingsLoading || !!findingsError} className="btn-primary flex items-center gap-2">
            {generating ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileText className="w-4 h-4" />}
            {generating ? 'Generating...' : 'Generate Report'}
          </button>
        </div>
      </div>

      {/* Preview */}
      {showPreview && (
        <div className="card card-flush mb-4 p-0 overflow-hidden">
          <div className="flex items-center justify-between px-4 py-2.5 border-b border-border">
            <span className="text-sm font-medium">Preview</span>
            <div className="flex gap-2">
              <button onClick={loadPreview} disabled={previewLoading || generating || findingsLoading || !!findingsError} className="btn-ghost text-xs flex items-center gap-1">
                <RefreshCw className={`w-3.5 h-3.5 ${previewLoading ? 'animate-spin' : ''}`} /> Refresh
              </button>
              <button onClick={() => setShowPreview(false)} className="btn-ghost text-xs flex items-center gap-1">
                <EyeOff className="w-3.5 h-3.5" /> Hide
              </button>
            </div>
          </div>
          {previewLoading ? (
            <div className="flex items-center justify-center py-16 text-text-muted">
              <Loader2 className="w-6 h-6 animate-spin mr-2" /> Loading preview...
            </div>
          ) : (
            <iframe
              ref={iframeRef}
              srcDoc={previewHtml}
              className="w-full border-0"
              style={{ height: '720px' }}
              title="Report Preview"
              sandbox=""
            />
          )}
        </div>
      )}

      {generated && <div className="grid lg:grid-cols-2 gap-4 items-start">
      {selectedRevision && <div className="card">
        <p className="eyebrow mb-1.5">Independent review</p><h2 className="section-heading mb-3">Reviewer sign-off</h2>
        <p className="text-sm text-text-muted mb-3">Review decisions apply to this immutable version and do not alter its files. A different editor must sign off.</p>
        <ul className="divide-y divide-border text-sm">{selectedRevision.reviews.map(review => <li key={review.id} className="py-3 leading-relaxed"><strong>{review.reviewer_name}</strong>: {review.decision.replaceAll('_', ' ')} · {new Date(review.created_at).toLocaleString()}<p className="whitespace-pre-wrap">{review.comment}</p></li>)}</ul>
        {!selectedRevision.reviews.length && <p className="text-sm text-text-muted">Awaiting review.</p>}
        {selectedRevision.creator_id && selectedRevision.creator_id !== session?.id ? <div className="mt-3"><label className="label">Review comment<textarea className="textarea mt-1" value={reviewComment} maxLength={4000} onChange={e => setReviewComment(e.target.value)} /></label><div className="flex flex-wrap gap-2 mt-2"><button className="btn-primary" disabled={reviewing} onClick={() => submitReview('approved')}>Approve revision</button><button className="btn-secondary" disabled={reviewing} onClick={() => submitReview('changes_requested')}>Request changes</button></div></div> : <p className="text-xs text-text-muted mt-3">Ask another engagement editor or administrator to review this revision.</p>}
      </div>}
      {/* Download */}
      {generated && (
        <div className="card">
          <p className="eyebrow mb-1.5">Delivery files</p><h2 className="section-heading mb-4">Download Report</h2>
          <div className="flex gap-2 flex-wrap">
            <button onClick={() => handleDownload('md')} className="btn-secondary flex items-center gap-2 text-xs">
              <Download className="w-4 h-4" /> Markdown (.md)
            </button>
            <button onClick={() => handleDownload('html')} className="btn-secondary flex items-center gap-2 text-xs">
              <Download className="w-4 h-4" /> HTML (.html)
            </button>
            <button onClick={() => handleDownload('pdf')} className="btn-secondary flex items-center gap-2 text-xs">
              <Download className="w-4 h-4" /> PDF (.pdf)
            </button>
          </div>
          <p className="text-xs text-text-muted mt-3">
            HTML and PDF exports are styled and print-ready. Markdown can be further edited in any text editor.
          </p>
        </div>
      )}

      </div>}
    </div>
  );
}
