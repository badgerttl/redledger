import { useEffect, useRef, useState } from 'react';
import { FolderUp, Loader2, RefreshCw, ScanLine, Square } from 'lucide-react';
import api from '../api/client';
import { useAuth } from './AuthGate';

const ACTIVE = new Set(['queued', 'running']);
const RESULTS = new Set(['completed', 'partial']);
const dateLabel = value => value ? new Date(value).toLocaleString() : '—';

export default function SemgrepScanner({ engagementId, onCompleted }) {
  const session = useAuth();
  const isAdmin = !!session?.is_admin;
  const root = `/engagements/${engagementId}/semgrep`;
  const [scanner, setScanner] = useState(null);
  const [configLoading, setConfigLoading] = useState(true);
  const [configError, setConfigError] = useState('');
  const [directories, setDirectories] = useState([]);
  const [directoriesLoading, setDirectoriesLoading] = useState(isAdmin);
  const [directoriesError, setDirectoriesError] = useState('');
  const [repository, setRepository] = useState('');
  const [scans, setScans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [historyError, setHistoryError] = useState('');
  const [actionError, setActionError] = useState('');
  const [uploadNotice, setUploadNotice] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [starting, setStarting] = useState(false);
  const [cancelling, setCancelling] = useState(null);
  const uploadInput = useRef(null);
  const refreshHistory = useRef(null);
  const refreshDirectories = useRef(null);
  const refreshConfig = useRef(null);
  const requestSignal = useRef(null);
  const completedCallback = useRef(onCompleted);
  completedCallback.current = onCompleted;
  const hasActive = scans.some(scan => ACTIVE.has(scan.status));

  useEffect(() => {
    let disposed = false;
    let timer;
    let polling = false;
    let refreshAgain = false;
    let active = false;
    const previous = new Map();
    const controller = new AbortController();
    requestSignal.current = controller.signal;

    const loadConfig = async () => {
      if (disposed) return;
      setConfigLoading(true);
      try {
        const { data } = await api.get(root + '/scanner', { signal: controller.signal });
        if (!disposed) { setScanner(data); setConfigError(''); }
      } catch (error) {
        if (!disposed) setConfigError(error.message || 'Could not load scanner availability');
      } finally { if (!disposed) setConfigLoading(false); }
    };
    const loadDirectories = async () => {
      if (disposed || !isAdmin) return;
      setDirectoriesLoading(true);
      try {
        const { data } = await api.get('/code-scanner/scan-directories', { signal: controller.signal });
        if (!disposed) {
          setDirectories(data);
          setRepository(current => data.some(directory => directory.name === current) ? current : '');
          setDirectoriesError('');
        }
      } catch (error) {
        if (!disposed) setDirectoriesError(error.message || 'Could not load repositories');
      } finally { if (!disposed) setDirectoriesLoading(false); }
    };
    const loadScans = async () => {
      if (disposed) return;
      if (polling) { refreshAgain = true; return; }
      clearTimeout(timer);
      polling = true;
      try {
        const { data } = await api.get(root + '/scans', { signal: controller.signal });
        if (disposed) return;
        const changedResults = data.some(scan => RESULTS.has(scan.status) && previous.get(scan.id) !== scan.status);
        for (const scan of data) previous.set(scan.id, scan.status);
        active = data.some(scan => ACTIVE.has(scan.status));
        setScans(data); setHistoryError('');
        if (changedResults) {
          Promise.resolve(completedCallback.current?.()).catch(() => {
            if (!disposed) setHistoryError('Scan finished, but results could not be refreshed. Use Refresh in the results below.');
          });
        }
      } catch (error) {
        if (!disposed) setHistoryError(error.message || 'Could not load scan history');
      } finally {
        if (!disposed) {
          polling = false; setLoading(false);
          timer = setTimeout(loadScans, refreshAgain ? 0 : active ? 2500 : 10000);
          refreshAgain = false;
        }
      }
    };
    refreshConfig.current = loadConfig;
    refreshDirectories.current = loadDirectories;
    refreshHistory.current = loadScans;
    loadConfig(); loadDirectories(); loadScans();
    return () => {
      disposed = true; clearTimeout(timer); controller.abort();
      refreshConfig.current = null; refreshDirectories.current = null; refreshHistory.current = null;
    };
  }, [root, isAdmin]);

  const upload = async event => {
    const files = Array.from(event.target.files || []);
    event.target.value = '';
    if (!files.length || !isAdmin) return;
    const signal = requestSignal.current;
    const paths = files.map(file => file.webkitRelativePath || file.name);
    if (paths.some(path => !path.includes('/'))) {
      setActionError('Choose a repository folder. This browser did not provide folder-relative file paths.');
      return;
    }
    const data = new FormData();
    files.forEach(file => data.append('files', file));
    data.append('paths_json', JSON.stringify(paths));
    setUploading(true); setUploadProgress(0); setActionError(''); setUploadNotice(null);
    try {
      const response = await api.post('/code-scanner/upload-directory', data, {
        signal,
        onUploadProgress: progress => { if (!signal?.aborted && progress.total) setUploadProgress(Math.round(progress.loaded * 100 / progress.total)); },
      });
      if (signal?.aborted) return;
      const uploaded = response.data;
      await refreshDirectories.current?.();
      if (signal?.aborted) return;
      setRepository(uploaded.folder);
      setUploadNotice({ skipped: uploaded.skipped || 0, message: `${uploaded.uploaded} files uploaded to ${uploaded.folder}.${uploaded.skipped ? ` ${uploaded.skipped} files were skipped; review the repository before scanning.` : ''}` });
    } catch (error) {
      if (!signal?.aborted) setActionError(error.message || 'Repository upload failed');
    } finally { if (!signal?.aborted) setUploading(false); }
  };

  const start = async event => {
    event.preventDefault();
    if (!isAdmin || !repository || !scanner?.available || starting || hasActive) return;
    const signal = requestSignal.current;
    setStarting(true); setActionError('');
    try {
      await api.post(root + '/scans', { repository }, { signal });
      if (!signal?.aborted) await refreshHistory.current?.();
    } catch (error) {
      if (!signal?.aborted) setActionError(error.message || 'Could not start Semgrep');
    } finally { if (!signal?.aborted) setStarting(false); }
  };

  const cancel = async scan => {
    const signal = requestSignal.current;
    setCancelling(scan.id); setActionError('');
    try {
      await api.post(root + `/scans/${scan.id}/cancel`, {}, { signal });
      if (!signal?.aborted) await refreshHistory.current?.();
    } catch (error) {
      if (!signal?.aborted) setActionError(error.message || 'Could not cancel this scan');
    } finally { if (!signal?.aborted) setCancelling(null); }
  };

  const limitations = Array.isArray(scanner?.limitations) ? scanner.limitations : scanner?.limitations ? [scanner.limitations] : [];
  return <section className="card card-flush p-0 overflow-hidden" aria-label="Semgrep scanner">
    <header className="px-4 py-4 border-b border-border flex flex-wrap items-start justify-between gap-3">
      <div><p className="eyebrow mb-1.5">Local source analysis</p><h2 className="section-heading flex items-center gap-2"><ScanLine className="w-4 h-4 text-text-muted" />Run Semgrep scan</h2></div>
      <span className="text-xs text-text-muted">{configLoading ? 'Checking scanner…' : configError ? 'Status unknown' : scanner?.available ? 'Available · offline' : 'Unavailable'}</span>
      <p className="w-full text-sm text-text-secondary">Run bundled baseline checks on an uploaded repository. Source stays on this server; this scanner does not use AI or external rule downloads.</p>
    </header>
    <div className="p-4 space-y-4">
      {configError && <div role="alert" className="text-sm text-sev-critical">{configError}<button type="button" className="btn-ghost ml-2" onClick={() => refreshConfig.current?.()}>Retry scanner status</button></div>}
      {!configLoading && !configError && !scanner?.available && <p role="status" className="text-sm text-text-muted">Semgrep is not available in this deployment. Existing imported results remain available below.</p>}
      {isAdmin ? <form onSubmit={start} className="space-y-3">
        <div className="flex flex-wrap items-end gap-2.5">
          <label className="min-w-0 w-full sm:w-auto sm:flex-1 text-xs text-text-secondary">Repository to scan<select aria-label="Repository to scan" className="input mt-1" value={repository} onChange={event => setRepository(event.target.value)} disabled={directoriesLoading || uploading || starting || hasActive}>
            <option value="">{directoriesLoading ? 'Loading repositories…' : 'Choose a repository'}</option>
            {directories.map(directory => <option key={directory.name} value={directory.name}>{directory.name} ({directory.file_count} files)</option>)}
          </select></label>
          <button type="button" className="btn-secondary inline-flex items-center gap-2" disabled={uploading || starting || hasActive} onClick={() => uploadInput.current?.click()}><FolderUp className="w-4 h-4" />{uploading ? `Uploading… ${uploadProgress}%` : 'Upload repository'}</button>
          <input ref={uploadInput} type="file" webkitdirectory="" directory="" multiple className="hidden" aria-label="Upload repository folder" onChange={upload} />
          <button type="submit" className="btn-primary inline-flex items-center gap-2" disabled={!scanner?.available || !repository || uploading || starting || hasActive || loading || !!directoriesError}><ScanLine className="w-4 h-4" />{starting ? 'Starting…' : 'Run Semgrep'}</button>
          <button type="button" className="btn-ghost text-xs" disabled={directoriesLoading || uploading} onClick={() => refreshDirectories.current?.()}>Refresh repositories</button>
        </div>
        <p className="text-xs text-text-muted">Uploaded folders are stored in the shared administrator repository library. Choose the repository intended for this engagement.</p>
        {directoriesError && <p role="alert" className="text-sm text-sev-critical">Could not load repositories: {directoriesError}. Use Refresh repositories to retry.</p>}
        {!directoriesLoading && !directoriesError && !directories.length && <p className="text-sm text-text-muted">No repositories uploaded yet. Upload a source folder to begin.</p>}
      </form> : <p className="text-sm text-text-muted">An administrator can upload repositories and start or cancel scans. You can view this engagement’s scan history and results.</p>}
      {actionError && <p role="alert" className="text-sm text-sev-critical">{actionError}</p>}
      {uploadNotice && <p role={uploadNotice.skipped ? 'alert' : 'status'} className={`text-sm ${uploadNotice.skipped ? 'text-sev-high' : 'text-text-secondary'}`}>{uploadNotice.message}</p>}
      <p className="text-xs text-text-muted">Baseline coverage only. This is not a full security audit; zero results does not establish that a repository is secure.</p>
      <details className="text-xs text-text-muted border-t border-border pt-3">
        <summary className="cursor-pointer font-medium">Baseline coverage and limitations</summary>
        <div className="mt-2 space-y-2 leading-relaxed"><p>Rule pack: {typeof scanner?.rule_pack === 'string' ? scanner.rule_pack : 'Bundled baseline'}. These targeted checks are not a full security audit. No results does not mean the repository is secure.</p>{limitations.map((limitation, index) => <p key={index}>{String(limitation)}</p>)}</div>
      </details>
    </div>
    <div className="border-t border-border">
      <div className="px-4 py-3 flex flex-wrap items-center justify-between gap-2"><h3 className="section-heading">Scan history</h3><button type="button" className="btn-ghost text-xs inline-flex items-center gap-1.5" onClick={() => refreshHistory.current?.()} aria-label="Refresh scan history"><RefreshCw className="w-3.5 h-3.5" />Refresh</button></div>
      {historyError && <p role="alert" className="px-4 pb-3 text-sm text-sev-critical">Could not refresh scan history: {historyError}. Retrying automatically; you can also use Refresh.</p>}
      {loading && <p role="status" className="px-4 pb-4 flex items-center gap-2 text-sm text-text-muted"><Loader2 className="w-4 h-4 animate-spin" />Loading scan history…</p>}
      {!loading && !historyError && !scans.length && <p className="px-4 pb-4 text-sm text-text-muted">No Semgrep scans have run for this engagement.</p>}
      <ol className="divide-y divide-border" aria-label="Semgrep scan history">
        {scans.map(scan => <li key={scan.id} className="px-4 py-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2"><div className="flex flex-wrap items-center gap-2 min-w-0"><span className="text-sm font-medium break-all">{scan.repository}</span><span className={`text-xs rounded border border-border px-2 py-0.5 ${scan.status === 'partial' || scan.status === 'failed' || scan.status === 'interrupted' ? 'text-sev-high' : 'text-text-secondary'}`}>{scan.status}</span>{ACTIVE.has(scan.status) && <Loader2 aria-label="Scan in progress" className="w-3.5 h-3.5 animate-spin text-text-muted" />}</div>
            {isAdmin && ACTIVE.has(scan.status) && <button type="button" className="btn-secondary text-xs inline-flex items-center gap-1.5" disabled={cancelling !== null} onClick={() => cancel(scan)} aria-label={`Cancel scan ${scan.id}`}><Square className="w-3 h-3" />{cancelling === scan.id ? 'Cancelling…' : 'Cancel scan'}</button>}
          </div>
          <p className="text-xs text-text-muted leading-relaxed">{scan.findings_count ?? 0} results · {scan.scanned_files ?? 0} files scanned · {scan.skipped_files ?? 0} skipped{scan.error_count ? ` · ${scan.error_count} errors` : ''}<br />Created {dateLabel(scan.created_at)}{scan.finished_at ? ` · Finished ${dateLabel(scan.finished_at)}` : ''}</p>
          {scan.error_message && <p className="text-sm text-sev-high whitespace-pre-wrap">{scan.error_message}</p>}
        </li>)}
      </ol>
    </div>
  </section>;
}
