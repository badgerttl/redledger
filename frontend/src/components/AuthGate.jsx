import { createContext, useContext, useEffect, useState } from 'react';
import api from '../api/client';
import { useUnsavedRegistry } from '../context/UnsavedChangesContext';

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export default function AuthGate({ children }) {
  const unsaved = useUnsavedRegistry();
  const [session, setSession] = useState(null);
  const [methods, setMethods] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const accept = (data) => {
    api.defaults.headers.common['X-CSRF-Token'] = data.csrf_token;
    setSession(data.user);
  };
  useEffect(() => {
    api.get('/auth/session').then(({ data }) => accept(data)).catch(() => {
      api.get('/auth/methods').then(({ data }) => setMethods(data)).catch(err => setError(err.message));
    });
    const expired = () => { setSession(null); setMethods({ local: true, oidc: true }); setError('Your session expired. Sign in again.'); };
    window.addEventListener('redledger-session-expired', expired);
    return () => window.removeEventListener('redledger-session-expired', expired);
  }, []);
  const login = async (event) => {
    event.preventDefault(); setBusy(true); setError('');
    try { const { data } = await api.post('/auth/login', { username, password }); accept(data); setPassword(''); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  };
  if (session) return <AuthContext.Provider value={session}>
    <div className="fixed right-3 top-2 z-50 flex items-center gap-2 rounded-lg bg-card border border-border px-2 text-xs">
      <span className="hidden sm:inline max-w-32 truncate">{session.username}</span>
      <button className="btn-ghost" onClick={async () => {
        if (unsaved?.hasDirty() && !window.confirm('Discard unsaved changes and sign out?')) return;
        unsaved?.discardAll();
        try { await api.post('/auth/logout'); window.location.reload(); } catch (err) { setError(err.message); }
      }}>Sign out</button>
    </div>
    {children}
  </AuthContext.Provider>;
  return <main className="min-h-screen flex items-center justify-center p-4">
    <form onSubmit={login} className="card w-full max-w-md space-y-4">
      <h1 className="text-2xl font-semibold">Sign in to RedLedger</h1>
      {error && <p role="alert" className="text-red-400">{error}</p>}
      {!methods && !error && <p role="status">Loading sign-in options…</p>}
      {methods?.setup_required && <p className="text-sm text-text-muted">Initial setup: configure REDLEDGER_ADMIN_PASSWORD (at least 12 characters) on the server and restart. The initial username is admin unless configured otherwise.</p>}
      <label className="block">Username<input autoComplete="username" className="input mt-1" required value={username} onChange={e => setUsername(e.target.value)} /></label>
      <label className="block">Password<input autoComplete="current-password" type="password" className="input mt-1" required value={password} onChange={e => setPassword(e.target.value)} /></label>
      <button className="btn-primary w-full" disabled={busy || !methods}>{busy ? 'Signing in…' : 'Sign in'}</button>
      {methods?.oidc && <a className="btn-secondary block text-center" href="/api/auth/oidc/login">Sign in with SSO</a>}
    </form>
  </main>;
}
