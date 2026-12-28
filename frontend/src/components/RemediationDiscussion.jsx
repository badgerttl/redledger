import { useEffect, useState } from 'react';
import api from '../api/client';
import ConfirmDialog from './ConfirmDialog';

export default function RemediationDiscussion({ engagementId, resultId }) {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState(null);
  const [models, setModels] = useState([]);
  const [model, setModel] = useState('');
  const [action, setAction] = useState('explain');
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [clear, setClear] = useState(false);
  const root = '/engagements/' + engagementId + '/semgrep/' + resultId + '/remediation';
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    setError(''); setConsent(false); setState(null); setModels([]); setModel('');
    (async () => {
      try {
        const response = await api.get(root, options);
        if (controller.signal.aborted) return;
        setState(response.data);
        if (response.data.enabled) {
          const list = await api.get('/assistant/models', options);
          if (!controller.signal.aborted) setModels(list.data.data || []);
        }
      } catch (e) { if (!controller.signal.aborted) setError(e.message); }
    })();
    return () => controller.abort();
  }, [open, root]);
  const submit = async removing => {
    setClear(false); setBusy(true); setError('');
    try {
      const result = removing ? await api.delete(root) : await api.post(root, { model, action, consent, revision: state.revision });
      setState(result.data);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); setConsent(false); }
  };
  return <>
    <button type="button" disabled={busy} className="btn-secondary text-xs" aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? 'Close discussion' : 'Ask AI about remediation'}
    </button>
    {open && <section aria-label="Remediation discussion" className="surface-muted rounded-lg p-3 text-sm space-y-3 break-words">
      {error && <p role="alert" className="text-sev-critical">{error}</p>}
      {!state && !error && <p role="status">Loading discussion…</p>}
      {state && <>
        <p className="font-medium">{state.context}</p>
        <p className="text-xs text-text-muted">This discussion is shared with engagement members. The model receives no source files or repository access.</p>
        {state.history.map((entry,i) => <div key={i} className="whitespace-pre-wrap [overflow-wrap:anywhere]"><strong>{entry.role === 'user' ? 'Question' : 'AI reply'}</strong><p>{entry.content}</p></div>)}
        {!!state.history.length && <button className="btn-ghost text-xs" disabled={busy} onClick={() => setClear(true)}>Clear discussion</button>}
        {!state.enabled ? <p>AI sharing is disabled or unconfigured.</p> : <fieldset disabled={busy} className="min-w-0 space-y-2">
          <label className="block">Model<select className="input" value={model} onChange={e => { setModel(e.target.value); setConsent(false); }}>
            <option value="">Select a model</option>{models.map(m => <option key={m.id} value={m.id}>{m.id}</option>)}
          </select></label>
          <label className="block">Question<select className="input" value={action} onChange={e => { setAction(e.target.value); setConsent(false); }}>
            {Object.entries(state.questions).map(([key,text]) => <option value={key} key={key}>{text}</option>)}
          </select></label>
          <p>{state.questions[action]}</p>
          <details className="text-xs"><summary className="cursor-pointer">Preview messages sent to the provider</summary>
            {[state.system, state.context, ...state.history.slice(-6).map(m => m.content), state.questions[action]].map((text,i) => <p key={i} className="mt-2 whitespace-pre-wrap [overflow-wrap:anywhere]">{text}</p>)}
          </details>
          <label className="flex items-start gap-2 text-xs"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />Share this category, question and up to three previous exchanges with the selected provider. Cloud models may send these off-site.</label>
          <button className="btn-primary" disabled={!model || !consent} onClick={() => submit(false)}>{busy ? 'Working…' : 'Send question'}</button>
        </fieldset>}
      </>}
      <ConfirmDialog open={clear} title="Clear discussion?" message="Remove these messages for all engagement members? The review result will be retained." onCancel={() => setClear(false)} onConfirm={() => submit(true)} />
    </section>}
  </>;
}
