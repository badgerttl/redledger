import { useEffect, useId, useRef, useState } from 'react';
import api from '../api/client';
import ConfirmDialog from './ConfirmDialog';

export default function RemediationDiscussion({ engagementId, resultId }) {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState(null);
  const [models, setModels] = useState([]);
  const [model, setModel] = useState('');
  const [question, setQuestion] = useState('');
  const [repositories, setRepositories] = useState([]);
  const [repository, setRepository] = useState('');
  const [preview, setPreview] = useState(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [clear, setClear] = useState(false);
  const modelInput = useRef(null);
  const questionInput = useRef(null);
  const consentInput = useRef(null);
  const sendHintId = useId();
  const sendHint = !model ? 'Select a model to continue.'
    : !question.trim() ? 'Enter your question to continue.'
    : !preview ? 'Send question will prepare a context preview for your confirmation.'
    : !consent ? 'Review the context and confirm sharing, then send your question.'
    : 'Ready to send to the selected provider.';
  const root = '/engagements/' + engagementId + '/semgrep/' + resultId + '/remediation';
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    setError(''); setConsent(false); setState(null); setModels([]); setModel(''); setPreview(null); setRepository(''); setRepositories([]);
    (async () => {
      try {
        const response = await api.get(root, options);
        if (controller.signal.aborted) return;
        setState(response.data);
        // The shared upload library is administrator-only.
        if (response.data.repository_access_allowed) try {
          const repos = await api.get('/code-scanner/scan-directories', options);
          if (!controller.signal.aborted) setRepositories(repos.data);
        } catch (e) { if (e.response?.status !== 403 && !controller.signal.aborted) setError('Repository list unavailable. Finding-only chat is still available.'); }
        if (response.data.enabled) {
          const list = await api.get('/assistant/models', options);
          if (!controller.signal.aborted) setModels(list.data.data || []);
        }
      } catch (e) { if (!controller.signal.aborted) setError(e.message); }
    })();
    return () => controller.abort();
  }, [open, root]);
  const loadPreview = async () => {
    setBusy(true); setError(''); setConsent(false); setPreview(null);
    try {
      const response = await api.post(root + '/context', { repository: repository || null });
      setPreview(response.data);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };
  const submit = async removing => {
    if (!removing) {
      if (!model) { modelInput.current?.focus(); return; }
      if (!question.trim()) { questionInput.current?.focus(); return; }
      if (!preview) { await loadPreview(); return; }
      if (!consent) { consentInput.current?.focus(); return; }
    }
    setClear(false); setBusy(true); setError('');
    try {
      const result = removing ? await api.delete(root) : await api.post(root, { model, question, repository: repository || null, consent, revision: state.revision, context_revision: preview?.context_revision });
      setState(result.data); setPreview(null); if (!removing) setQuestion('');
    } catch (e) { setError(e.message); }
    finally { setBusy(false); setConsent(false); }
  };
  return <>
    <button type="button" disabled={busy} className="btn-secondary text-xs" aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? 'Close discussion' : 'Discuss finding with AI'}
    </button>
    {open && <section aria-label="Remediation discussion" className="surface-muted rounded-lg p-3 text-sm space-y-3 break-words">
      {error && !state && <p role="alert" className="text-sev-critical">{error}</p>}
      {!state && !error && <p role="status">Loading discussion…</p>}
      {state && <>
        <p className="font-medium">Investigate this finding</p>
        <p className="text-xs text-text-muted">Ask your own questions about this finding. Start with its source file and folder structure; the model can search and read related files to trace routes and callers. Replies are shared with engagement members.</p>
        {state.history.map((entry,i) => <div key={i} className="whitespace-pre-wrap [overflow-wrap:anywhere]"><strong>{entry.role === 'user' ? 'Question' : 'AI reply'}</strong><p>{entry.content}</p>{!!entry.lookups?.length && <details className="text-xs text-text-muted"><summary>Repository lookups ({entry.lookups.length})</summary><pre className="whitespace-pre-wrap">{JSON.stringify(entry.lookups, null, 2)}</pre></details>}</div>)}
        {!!state.history.length && <button className="btn-ghost text-xs" disabled={busy} onClick={() => setClear(true)}>Clear discussion</button>}
        {!state.enabled ? <p>AI sharing is disabled or unconfigured.</p> : <fieldset disabled={busy} className="min-w-0 space-y-2">
          <label className="block">Model<select ref={modelInput} className="input" value={model} onChange={e => { setModel(e.target.value); setConsent(false); }}>
            <option value="">Select a model</option>{models.map(m => <option key={m.id} value={m.id}>{m.id}</option>)}
          </select></label>
          <label className="block">Repository<select className="input" value={repository} onChange={e => { setRepository(e.target.value); setPreview(null); setConsent(false); }}>
            <option value="">Finding only</option>{repositories.map(repo => <option key={repo.name} value={repo.name}>{repo.name}</option>)}
          </select></label>
          <p className="text-xs text-text-muted">Choose the uploaded repository matching this scan. Current uploaded source may differ from the original scan. Shared repository access requires an administrator.</p>
          <label className="block">Your question<textarea ref={questionInput} className="input min-h-24" value={question} maxLength={8000} placeholder="Which endpoint reaches this code, and how is the route registered?" onChange={e => { setQuestion(e.target.value); setConsent(false); }} /></label>
          <button type="button" className="btn-secondary" onClick={loadPreview}>Preview context</button>
          {preview && <>
            <details className="text-xs"><summary className="cursor-pointer">Initial messages sent to the provider</summary>
              {[state.system, preview.context, ...state.history.slice(-6).map(m => m.content), question].map((text,i) => <p key={i} className="mt-2 whitespace-pre-wrap [overflow-wrap:anywhere]">{text}</p>)}
            </details>
            {preview.repository_access && <details className="text-xs"><summary>Available files ({preview.files.length}) and exclusions ({preview.excluded.length})</summary>
              <p>The model can request these files as needed. No code is executed. Common secret files, dependency directories and binary files are excluded; source code may still contain sensitive information.</p>
              <pre className="max-h-60 overflow-auto whitespace-pre-wrap">{preview.files.join('\n')}</pre>
              <pre className="max-h-40 overflow-auto whitespace-pre-wrap">{preview.excluded.map(item => item.path + ': ' + item.reason).join('\n')}</pre>
            </details>}
            <label className="flex items-start gap-2 text-xs"><input ref={consentInput} type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />Share this finding, question, up to three previous exchanges{preview.repository_access ? ', its source file and folder structure, and allow on-demand reads of the listed repository files' : ''} with the selected provider. Cloud models may send these off-site. Replies may quote source and are visible to engagement members.</label>
          </>}
          {error && <p role="alert" className="text-sev-critical">{error}</p>}
          <p id={sendHintId} role="status" className="text-xs text-text-muted">{busy ? 'Working… Please wait.' : sendHint}</p>
          <button type="button" className="btn-primary" disabled={busy} aria-describedby={sendHintId} onClick={() => submit(false)}>{busy ? 'Working…' : 'Send question'}</button>
        </fieldset>}
      </>}
      <ConfirmDialog open={clear} title="Clear discussion?" message="Remove these messages for all engagement members? The review result will be retained." onCancel={() => setClear(false)} onConfirm={() => submit(true)} />
    </section>}
  </>;
}
