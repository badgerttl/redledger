import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import { useSettings } from '../context/SettingsContext';
import { ASSISTANT_MODEL_STORAGE_KEY } from '../assistant/storageKeys';
import ConfirmDialog from './ConfirmDialog';
import MarkdownViewer from './MarkdownViewer';

export default function RemediationDiscussion({ engagementId, resultId }) {
  const { settings } = useSettings();
  const model = settings.assistant_model || localStorage.getItem(ASSISTANT_MODEL_STORAGE_KEY) || '';
  const [open, setOpen] = useState(false);
  const [state, setState] = useState(null);
  const [question, setQuestion] = useState('');
  const [repositories, setRepositories] = useState([]);
  const [repository, setRepository] = useState('');
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  const [clear, setClear] = useState(false);
  const [reload, setReload] = useState(0);
  const scroll = useRef(null);
  const follow = useRef(true);
  const root = '/engagements/' + engagementId + '/semgrep/' + resultId + '/remediation';
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    setError(''); setState(null); setRepository(''); setRepositories([]);
    (async () => {
      try {
        const response = await api.get(root, options);
        if (controller.signal.aborted) return;
        setState(response.data);
        if (response.data.repository_access_allowed) {
          try {
            const repos = await api.get('/code-scanner/scan-directories', options);
            if (controller.signal.aborted) return;
            setRepositories(repos.data);
            const path = JSON.parse(response.data.context).path || '';
            const previous = [...response.data.history].reverse().find(entry => entry.repository)?.repository;
            const match = repos.data.find(repo => repo.name === previous || path.startsWith(repo.name + '/'));
            setRepository(match?.name || (repos.data.length === 1 ? repos.data[0].name : ''));
          } catch { if (!controller.signal.aborted) setError('Repository list unavailable. You can still discuss the finding.'); }
        }
      } catch (e) { if (!controller.signal.aborted) setError(e.message); }
    })();
    return () => controller.abort();
  }, [open, root, reload]);
  useLayoutEffect(() => {
    if (follow.current && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [state, pending, busy]);
  const submit = async (text = question) => {
    if (busy || !text.trim() || !model || !state) return;
    setBusy(true); setError(''); setPending(text); follow.current = true;
    try {
      const result = await api.post(root, { model, question: text, repository: repository || null, revision: state.revision });
      setState(result.data); setQuestion('');
    } catch (e) { setError(e.message); }
    finally { setBusy(false); setPending(''); }
  };
  const clearHistory = async () => {
    setClear(false); setBusy(true); setError('');
    try { setState((await api.delete(root)).data); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };
  return <>
    <button type="button" disabled={busy} className="btn-secondary text-xs" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Close discussion' : 'Discuss finding with AI'}</button>
    {open && <section aria-label="Remediation discussion" className="min-w-0 rounded-xl border border-border bg-card overflow-hidden text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border p-3">
        <div><p className="font-medium">Finding discussion</p><Link to="/settings" className="text-xs text-text-muted">{model || 'Choose a chat model in Settings'}</Link></div>
        {!!state?.history.length && <button type="button" className="btn-ghost text-xs" disabled={busy} onClick={() => setClear(true)}>Delete conversation</button>}
      </div>
      {!state && !error && <p role="status" className="p-3">Loading conversation…</p>}
      {!state && error && <div role="alert" className="p-3">{error}<button type="button" className="btn-secondary ml-2" onClick={() => setReload(n => n + 1)}>Retry</button></div>}
      {state && <>
        {!!repositories.length && <div className="p-3 border-b border-border"><label className="text-xs text-text-muted">Repository context<select className="input mt-1" value={repository} disabled={busy} onChange={e => setRepository(e.target.value)}><option value="">Finding only</option>{repositories.map(repo => <option key={repo.name} value={repo.name}>{repo.name}</option>)}</select></label></div>}
        <div ref={scroll} onScroll={() => { const el = scroll.current; follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }} className="max-h-[60vh] min-h-32 overflow-y-auto p-3 space-y-4">
          {!state.history.length && !pending && <p className="py-5 text-text-muted">Ask about this finding, trace an endpoint, or discuss a fix. Related repository files are read as needed.</p>}
          {state.history.map((entry,i) => <article key={i} className={`min-w-0 rounded-lg p-3 ${entry.role === 'user' ? 'bg-accent/5 border border-accent/20' : 'surface-muted'}`}>
            <p className="mb-2 text-xs font-medium text-text-muted">{entry.role === 'user' ? 'You' : 'Assistant'}</p>
            <div className="min-w-0 [overflow-wrap:anywhere] [&_.markdown-body]:text-sm [&_pre]:max-w-full [&_pre]:overflow-x-auto"><MarkdownViewer content={entry.content} allowImages={false} /></div>
            {entry.truncated && <div className="mt-2 text-xs text-text-muted"><p>The provider reached its reply limit.</p><button type="button" className="btn-secondary mt-1" disabled={busy} onClick={() => submit('Continue exactly where your previous response stopped, without repeating earlier content.')}>Continue reply</button></div>}
            {!!entry.lookups?.length && <details className="mt-2 text-xs text-text-muted"><summary>Repository lookups ({entry.lookups.length})</summary><pre className="whitespace-pre-wrap [overflow-wrap:anywhere]">{JSON.stringify(entry.lookups, null, 2)}</pre></details>}
          </article>)}
          {pending && <><p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{pending}</p><p role="status" className="text-text-muted animate-pulse">Thinking and checking context…</p></>}
        </div>
        <div className="border-t border-border p-3 space-y-2">
          {error && <p role="alert" className="text-sev-critical">{error}</p>}
          {!state.enabled ? <p>AI is disabled or unconfigured.</p> : <>
            <textarea aria-label="Your question" className="input min-h-24" value={question} maxLength={8000} placeholder="Ask a question…" disabled={busy} onChange={e => setQuestion(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }} />
            <div className="flex items-center justify-between gap-3"><p className="text-xs text-text-muted">Enter to send · Shift+Enter for a new line</p><button type="button" className="btn-primary" disabled={busy || !model || !question.trim()} onClick={() => submit()}>{busy ? 'Thinking…' : 'Send'}</button></div>
            {!model && <Link to="/settings" className="block text-xs text-accent">Choose a chat model in Settings to start.</Link>}
            <details className="text-xs text-text-muted"><summary>Conversation context</summary><p>Sending shares this finding, recent conversation, and selected repository context with the configured provider. Related files can be read on demand. Replies are visible to engagement members. Current uploaded source may differ from the scan.</p></details>
          </>}
        </div>
      </>}
      <ConfirmDialog open={clear} title="Delete this conversation?" message="Remove these messages for all engagement members? The finding will be retained." onCancel={() => setClear(false)} onConfirm={clearHistory} />
    </section>}
  </>;
}
