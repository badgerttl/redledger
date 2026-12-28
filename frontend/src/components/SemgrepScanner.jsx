import { useEffect, useRef, useState } from 'react';
import { FolderUp, Loader2, RefreshCw, ScanLine, Square, Trash2 } from 'lucide-react';
import ScanErrors from './ScanErrors';
import ConfirmDialog from './ConfirmDialog';
import toast from 'react-hot-toast';
import api from '../api/client';
import { useAuth } from './AuthGate';

const DEFAULT_SETTINGS = { timeout_seconds: 300, max_file_bytes: 1048576, max_source_bytes: 104857600, max_entries: 10000, workers: 2, max_memory_mb: 512, include_hidden_directories: false, excluded_directories: ['node_modules', 'vendor', '.venv', 'venv', '__pycache__', 'dist', 'build', 'coverage'] };
const SETTING_FIELDS = [['timeout_seconds', 'Timeout (seconds)', 60, 1800, 1], ['max_file_bytes', 'Maximum file size (MB)', 0.25, 10, 1048576], ['max_source_bytes', 'Maximum source size (MB)', 10, 500, 1048576], ['max_entries', 'Maximum entries', 100, 100000, 1], ['workers', 'Workers', 1, 4, 1], ['max_memory_mb', 'Memory per worker (MB)', 256, 2048, 1]];
const ACTIVE = new Set(['queued', 'running']);
const RESULTS = new Set(['completed', 'partial']);
const dateLabel = value => value ? new Date(value).toLocaleString() : '—';

const recordedCount = value => Number.isInteger(value) && value >= 0 ? value : null;
const reasonLabel = value => String(value || 'Reason not recorded').replaceAll('_', ' ');

function ScanCoverage({ scan }) {
  const [open, setOpen] = useState(false);
  const configured = recordedCount(scan.rule_count);
  const executed = recordedCount(Array.isArray(scan.rules_run) ? scan.rules_run.length : scan.rules_run);
  const available = scan.coverage_available === true && configured !== null && executed !== null;
  const pending = ACTIVE.has(scan.status);
  const details = Array.isArray(scan.skipped_details) ? scan.skipped_details : [];
  const paths = details.slice(0, 200);
  const truncated = !!scan.skipped_details_truncated || details.length > paths.length;
  const reasons = scan.skipped_reasons && typeof scan.skipped_reasons === 'object' ? Object.entries(scan.skipped_reasons) : [];
  return <details className="text-xs text-text-muted border-t border-border pt-2" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary className="cursor-pointer leading-relaxed"><span className="font-medium text-text-secondary">Coverage and skipped files</span><span className="ml-2">{available ? `${executed} of ${configured} configured checks` : pending ? 'Coverage pending' : 'Coverage unavailable'}</span></summary>
    {open && <div className="mt-3 space-y-3">
      {available ? <dl className="flex flex-wrap gap-x-6 gap-y-2"><div><dt>Configured checks</dt><dd className="font-medium text-text-primary tabular-nums">{configured}</dd></div><div><dt>Checks run</dt><dd className="font-medium text-text-primary tabular-nums">{executed}</dd></div></dl> : <p>{pending ? 'Rule coverage will be recorded when the scanner returns.' : 'Rule coverage was not recorded for this scan.'}</p>}
      <p className="break-words">Rule pack: {scan.rule_pack || 'Not recorded'}</p>
      {reasons.length > 0 && <div><h4 className="font-medium text-text-secondary mb-1.5">Skip breakdown</h4><dl className="space-y-1">{reasons.map(([reason, count]) => <div key={reason} className="flex justify-between gap-3"><dt className="break-words">{reasonLabel(reason)}</dt><dd className="tabular-nums shrink-0">{recordedCount(count) ?? 'Unknown'}</dd></div>)}</dl></div>}
      {paths.length > 0 ? <div role="region" aria-label={`Skipped paths for scan ${scan.id}`} tabIndex={0} className="max-h-56 overflow-y-auto border border-border rounded-lg">
        <ul className="divide-y divide-border">{paths.map((entry, index) => <li key={`${index}-${entry.path}`} className="px-3 py-2 space-y-1">
          <p className="font-mono text-text-secondary break-all">{entry.path || 'Path not recorded'}</p>
          <p className="leading-relaxed">{entry.kind === 'directory' ? 'Directory excluded' : 'File skipped'} · {reasonLabel(entry.reason)}{entry.kind === 'directory' && recordedCount(entry.count) === null ? ' · contents not counted individually' : recordedCount(entry.count) !== null ? ` · ${entry.count} skipped` : ''}</p>
        </li>)}</ul>
      </div> : <p>{scan.skipped_files > 0 || reasons.length > 0 ? 'Individual skipped paths were not recorded for this scan.' : 'No skipped paths were recorded.'}</p>}
      {truncated && <p className="text-sev-high">Showing {paths.length} recorded paths. The skipped-path list was truncated; use the reason totals above for the full recorded breakdown.</p>}
    </div>}
  </details>;
}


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
  const [profile, setProfile] = useState('default');
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [refreshingRules, setRefreshingRules] = useState(false);
  const [rulesNotice, setRulesNotice] = useState('');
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
          loadConfig();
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
      await api.post(root + '/scans', { repository, profile, settings: { ...settings, excluded_directories: settings.excluded_directories.map(name => name.trim()).filter(Boolean) } }, { signal });
      if (!signal?.aborted) await refreshHistory.current?.();
    } catch (error) {
      if (!signal?.aborted) setActionError(error.message || 'Could not start Semgrep');
    } finally { if (!signal?.aborted) setStarting(false); }
  };

  const refreshRules = async () => {
    setRefreshingRules(true); setActionError(''); setRulesNotice('');
    try {
      await api.post(root + `/rule-profiles/${profile}/refresh`, {}, { signal: requestSignal.current, timeout: 60000 });
      if (!requestSignal.current?.aborted) { await refreshConfig.current?.(); setRulesNotice('Official rules refreshed and cached on this server.'); }
    } catch (error) { if (!requestSignal.current?.aborted) setActionError(error.message || 'Could not refresh official rules'); }
    finally { if (!requestSignal.current?.aborted) setRefreshingRules(false); }
  };

  const [pendingDelete, setPendingDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const historyButton = useRef(null);
  const removeHistory = async () => {
    const { id } = pendingDelete;
    const signal = requestSignal.current;
    setPendingDelete(null);
    setDeleting(true);
    setActionError('');
    try {
      const response = await api.delete(root + '/scans' + (id ? '/' + id : ''), { signal });
      if (signal.aborted) return;
      setScans(previous => previous.filter(scan => id ? scan.id !== id : ACTIVE.has(scan.status)));
      toast.success(id ? 'History entry deleted' : `Deleted ${response.data.deleted} history entries`);
      historyButton.current?.focus();
      await refreshHistory.current?.();
    } catch (error) {
      if (!signal.aborted) setActionError(error.message || 'Could not delete scan history');
    } finally {
      if (!signal.aborted) setDeleting(false);
    }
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

  const profiles = Array.isArray(scanner?.profiles) ? scanner.profiles : [];
  const selectedProfile = profiles.find(item => item.id === profile);
  const metadata = selectedProfile || {};
  const configuredRules = recordedCount(metadata.rule_count);
  const languages = Array.isArray(metadata.languages) ? metadata.languages.filter(language => typeof language === 'string') : [];
  const source = typeof metadata.source === 'string' ? metadata.source : metadata.source?.name || metadata.source?.url || metadata.source?.repository || '';
  const limitations = Array.isArray(scanner?.limitations) ? scanner.limitations : scanner?.limitations ? [scanner.limitations] : [];
  return <section className="card card-flush p-0 overflow-hidden" aria-label="Semgrep scanner">
    <header className="px-4 py-4 border-b border-border flex flex-wrap items-start justify-between gap-3">
      <div><p className="eyebrow mb-1.5">Local source analysis</p><h2 className="section-heading flex items-center gap-2"><ScanLine className="w-4 h-4 text-text-muted" />Run Semgrep scan</h2></div>
      <span className="text-xs text-text-muted">{configLoading ? 'Checking scanner…' : configError ? 'Status unknown' : scanner?.available ? 'Available · local scanning' : 'Unavailable'}</span>
      <p className="w-full text-sm text-text-secondary">Run static checks on an uploaded repository. Source stays on this server; scans do not use AI or send source code or metrics to Semgrep.</p>
      {scanner && <div className="w-full text-xs text-text-muted flex flex-wrap gap-x-5 gap-y-1.5" aria-label="Configured scanner coverage"><p className="font-medium text-text-secondary">{configuredRules === null ? profile !== 'bundled' && selectedProfile?.cached === false ? 'Rule count available after first download' : 'Configured rule count unavailable' : `${configuredRules} configured rules`}</p><p>Languages: {languages.length ? `${languages.slice(0, 6).join(', ')}${languages.length > 6 ? ` +${languages.length - 6} more` : ''}` : 'Not reported'}</p></div>}
    </header>
    <div className="p-4 space-y-4">
      {configError && <div role="alert" className="text-sm text-sev-critical">{configError}<button type="button" className="btn-ghost ml-2" onClick={() => refreshConfig.current?.()}>Retry scanner status</button></div>}
      {!configLoading && !configError && !scanner?.available && <p role="status" className="text-sm text-text-muted">Semgrep is not available in this deployment. Existing imported results remain available below.</p>}
      {isAdmin ? <form onSubmit={start} className="space-y-3">
        <label className="block text-xs text-text-secondary">Scan profile<select aria-label="Scan profile" className="input mt-1" value={profile} onChange={event => setProfile(event.target.value)} disabled={configLoading || starting || hasActive || refreshingRules}>
          <option value="default">Semgrep default (recommended)</option><option value="auto">Semgrep auto</option><option value="bundled">Bundled offline checks</option>
        </select></label>
        <p className="text-xs text-text-muted">{profile === 'bundled' ? 'Uses the bundled offline checks. No rule download is needed.' : selectedProfile?.cached ? 'Uses official rules cached on this server. Scanning runs locally.' : 'First use downloads official Semgrep rules and caches them on this server. Subsequent scans use the cached rules locally.'} Rule download failures are reported; profiles are never switched automatically.</p>
        {profile !== 'bundled' && <button type="button" className="btn-secondary text-xs" disabled={refreshingRules || starting || hasActive || configLoading} onClick={refreshRules}>{refreshingRules ? 'Downloading rules…' : 'Refresh official rules'}</button>}
        {rulesNotice && <p role="status" className="text-xs text-text-secondary">{rulesNotice}</p>}
        <details className="border border-border rounded-lg p-3 text-xs text-text-secondary"><summary className="cursor-pointer font-medium">Scan settings</summary><fieldset disabled={starting || hasActive} className="mt-3 space-y-3"><div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">{SETTING_FIELDS.map(([key, label, min, max, divisor]) => <label key={key}>{label}<input className="input mt-1" aria-label={label} type="number" min={min} max={max} step={divisor === 1048576 ? 0.25 : 1} required value={settings[key] / divisor} onChange={event => setSettings(current => ({ ...current, [key]: Number(event.target.value) * divisor }))} /></label>)}</div><label className="flex items-center gap-2"><input type="checkbox" checked={settings.include_hidden_directories} onChange={event => setSettings(current => ({ ...current, include_hidden_directories: event.target.checked }))} />Include hidden directories</label><label className="block">Excluded directories (comma-separated)<input className="input mt-1" aria-label="Excluded directories (comma-separated)" value={settings.excluded_directories.join(',')} onChange={event => setSettings(current => ({ ...current, excluded_directories: event.target.value.split(',') }))} /></label><p className="text-text-muted">Git and SVN metadata directories are always excluded. Limits apply to this scan; skipped paths and execution errors appear in its history.</p></fieldset></details>
        <div className="flex flex-wrap items-end gap-2.5">
          <label className="min-w-0 w-full sm:w-auto sm:flex-1 text-xs text-text-secondary">Repository to scan<select aria-label="Repository to scan" className="input mt-1" value={repository} onChange={event => setRepository(event.target.value)} disabled={directoriesLoading || uploading || starting || hasActive}>
            <option value="">{directoriesLoading ? 'Loading repositories…' : 'Choose a repository'}</option>
            {directories.map(directory => <option key={directory.name} value={directory.name}>{directory.name} ({directory.file_count} files)</option>)}
          </select></label>
          <button type="button" className="btn-secondary inline-flex items-center gap-2" disabled={uploading || starting || hasActive} onClick={() => uploadInput.current?.click()}><FolderUp className="w-4 h-4" />{uploading ? `Uploading… ${uploadProgress}%` : 'Upload repository'}</button>
          <input ref={uploadInput} type="file" webkitdirectory="" directory="" multiple className="hidden" aria-label="Upload repository folder" onChange={upload} />
          <button type="submit" className="btn-primary inline-flex items-center gap-2" disabled={!scanner?.available || !repository || uploading || starting || hasActive || loading || refreshingRules || !!directoriesError}><ScanLine className="w-4 h-4" />{starting ? 'Starting…' : 'Run Semgrep'}</button>
          <button type="button" className="btn-ghost text-xs" disabled={directoriesLoading || uploading} onClick={() => refreshDirectories.current?.()}>Refresh repositories</button>
        </div>
        <p className="text-xs text-text-muted">Uploaded folders are stored in the shared administrator repository library. Choose the repository intended for this engagement.</p>
        {directoriesError && <p role="alert" className="text-sm text-sev-critical">Could not load repositories: {directoriesError}. Use Refresh repositories to retry.</p>}
        {!directoriesLoading && !directoriesError && !directories.length && <p className="text-sm text-text-muted">No repositories uploaded yet. Upload a source folder to begin.</p>}
      </form> : <p className="text-sm text-text-muted">An administrator can upload repositories and start or cancel scans. You can view this engagement’s scan history and results.</p>}
      {actionError && <p role="alert" className="text-sm text-sev-critical">{actionError}</p>}
      {uploadNotice && <p role={uploadNotice.skipped ? 'alert' : 'status'} className={`text-sm ${uploadNotice.skipped ? 'text-sev-high' : 'text-text-secondary'}`}>{uploadNotice.message}</p>}
      <p className="text-xs text-text-muted">Rule coverage is limited. This is not a full security audit; zero results does not establish that a repository is secure.</p>
      <details className="text-xs text-text-muted border-t border-border pt-3">
        <summary className="cursor-pointer font-medium">Rule pack and coverage limitations</summary>
        <div className="mt-2 space-y-2 leading-relaxed"><p>Rule pack: {selectedProfile?.label || profile}. These targeted checks are not a full security audit. No results does not mean the repository is secure.</p>{languages.length > 0 && <p>Configured languages: {languages.join(', ')}</p>}{source && <p className="break-all">Source: {source}</p>}{limitations.map((limitation, index) => <p key={index}>{String(limitation)}</p>)}</div>
      </details>
    </div>
    <div className="border-t border-border">
      <div className="px-4 py-3 flex flex-wrap items-center justify-between gap-2"><h3 className="section-heading">Scan history</h3>
        {isAdmin && scans.some(scan => !ACTIVE.has(scan.status)) &&
          <button type="button" className="btn-ghost text-xs ml-auto text-sev-critical" disabled={deleting}
            onClick={() => setPendingDelete({})}>Clear finished history</button>}
        <button ref={historyButton} type="button" className="btn-ghost text-xs inline-flex items-center gap-1.5" onClick={() => refreshHistory.current?.()} aria-label="Refresh scan history"><RefreshCw className="w-3.5 h-3.5" />Refresh</button></div>
      {historyError && <p role="alert" className="px-4 pb-3 text-sm text-sev-critical">Could not refresh scan history: {historyError}. Retrying automatically; you can also use Refresh.</p>}
      {loading && <p role="status" className="px-4 pb-4 flex items-center gap-2 text-sm text-text-muted"><Loader2 className="w-4 h-4 animate-spin" />Loading scan history…</p>}
      {!loading && !historyError && !scans.length && <p className="px-4 pb-4 text-sm text-text-muted">No Semgrep history for this engagement.</p>}
      <ol className="divide-y divide-border" aria-label="Semgrep scan history">
        {scans.map(scan => <li key={scan.id} className="px-4 py-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2"><div className="flex flex-wrap items-center gap-2 min-w-0"><span className="text-sm font-medium break-all">{scan.repository}</span><span className={`text-xs rounded border border-border px-2 py-0.5 ${scan.status === 'partial' || scan.status === 'failed' || scan.status === 'interrupted' ? 'text-sev-high' : 'text-text-secondary'}`}>{scan.status}</span>{ACTIVE.has(scan.status) && <Loader2 aria-label="Scan in progress" className="w-3.5 h-3.5 animate-spin text-text-muted" />}</div>
            {isAdmin && !ACTIVE.has(scan.status) &&
              <button type="button" className="btn-ghost text-xs inline-flex items-center gap-1.5" disabled={deleting}
                aria-label={`Delete history entry ${scan.id} for ${scan.repository}`} onClick={() => setPendingDelete(scan)}>
                <Trash2 className="w-3.5 h-3.5" />Delete
              </button>}
            {isAdmin && ACTIVE.has(scan.status) && <button type="button" className="btn-secondary text-xs inline-flex items-center gap-1.5" disabled={cancelling !== null} onClick={() => cancel(scan)} aria-label={`Cancel scan ${scan.id}`}><Square className="w-3 h-3" />{cancelling === scan.id ? 'Cancelling…' : 'Cancel scan'}</button>}
          </div>
          <p className="text-xs text-text-muted leading-relaxed">{scan.findings_count ?? 0} results · {scan.scanned_files ?? 0} files scanned · {scan.skipped_files ?? 0} skipped{scan.error_count ? ` · ${scan.error_count} errors` : ''}<br />Created {dateLabel(scan.created_at)}{scan.finished_at ? ` · Finished ${dateLabel(scan.finished_at)}` : ''}</p>
          {scan.error_message && <p className="text-sm text-sev-high whitespace-pre-wrap">{scan.error_message}</p>}
          <ScanErrors scan={scan} root={root} />
          <ScanCoverage scan={scan} />
          {scan.settings && <details className="text-xs text-text-muted"><summary className="cursor-pointer">Recorded scan settings</summary><dl className="mt-2 space-y-1">{SETTING_FIELDS.map(([key, label, , , divisor]) => <div key={key} className="flex flex-wrap justify-between gap-2"><dt>{label}</dt><dd>{Number.isFinite(scan.settings[key]) ? scan.settings[key] / divisor : 'Not recorded'}</dd></div>)}<div><dt>Hidden directories</dt><dd>{scan.settings.include_hidden_directories ? 'Included' : 'Excluded'}</dd></div><div><dt>Excluded directories</dt><dd className="break-words">{Array.isArray(scan.settings.excluded_directories) ? scan.settings.excluded_directories.join(', ') : 'Not recorded'}</dd></div></dl></details>}
        </li>)}
      </ol>
    </div>
    <ConfirmDialog open={!!pendingDelete}
      title={pendingDelete?.id ? 'Delete history entry?' : 'Clear finished history?'}
      message={pendingDelete?.id
        ? `Permanently delete the history entry for ${pendingDelete.repository} from ${dateLabel(pendingDelete.created_at)}? Results and uploaded files will be kept.`
        : 'Permanently delete all finished Semgrep history for this engagement, including older entries outside this list? Active scans, results and uploaded files will be kept.'}
      onCancel={() => setPendingDelete(null)} onConfirm={removeHistory} />
  </section>;
}
