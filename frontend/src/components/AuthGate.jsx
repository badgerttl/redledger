import { Shield, ArrowRight, Target, FileCheck2, Layers } from 'lucide-react';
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
  const signOut = async () => {
    if (unsaved?.hasDirty() && !window.confirm('Discard unsaved changes and sign out?')) return;
    unsaved?.discardAll(); setBusy(true); setError('');
    try { await api.post('/auth/logout'); window.location.reload(); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  };
  if (session) return <AuthContext.Provider value={{ ...session, signOut, signingOut: busy }}>
    {error && <div role="alert" className="fixed bottom-4 right-4 z-[80] card text-sm text-sev-critical max-w-sm">{error}</div>}
    {children}
  </AuthContext.Provider>;
  return <main className="auth-layout">
    <div className="auth-frame">
      <section className="auth-overview flex flex-col justify-between gap-10" aria-label="RedLedger workspace">
        <div className="flex items-center gap-3"><span className="brand-mark"><Shield className="w-5 h-5" strokeWidth={1.75} /></span><span className="font-semibold text-lg tracking-tight">RedLedger</span></div>
        <div className="auth-detail">
          <p className="eyebrow mb-3">Engagement workspace</p>
          <h2 className="text-3xl leading-tight font-semibold tracking-tight mb-4">Clarity at every stage.</h2>
          <p className="text-sm text-text-secondary leading-relaxed">Bring assessment work, evidence, and client reporting together in a single workspace.</p>
          <div className="mt-8 space-y-5">
            {[[Target, 'Scope and plan', 'Keep objectives and boundaries in view.'], [Layers, 'Findings and evidence', 'Connect the details to a complete picture.'], [FileCheck2, 'Review and deliver', 'Prepare a report you can stand behind.']].map(([Icon, title, description]) => <div key={title} className="flex gap-3"><Icon className="w-4 h-4 mt-0.5 text-text-muted shrink-0" /><div><p className="text-xs font-semibold">{title}</p><p className="text-xs text-text-muted mt-1 leading-relaxed">{description}</p></div></div>)}
          </div>
        </div>
        <p className="auth-detail text-xs text-text-muted">Your work. Your infrastructure.</p>
      </section>
      <form onSubmit={login} className="auth-form flex flex-col justify-center">
        <div className="mb-7"><h1 className="text-xl font-semibold tracking-tight">Sign in to RedLedger</h1><p className="mt-2 text-sm text-text-muted">Use your assigned account to continue.</p></div>
        {error && <p role="alert" className="text-sev-critical text-sm border border-sev-critical/20 bg-sev-critical/5 rounded-lg p-3 mb-5">{error}</p>}
        {!methods && !error && <p role="status" className="text-sm text-text-muted mb-5">Loading sign-in options…</p>}
        {methods?.setup_required && <p className="text-sm text-text-secondary surface-muted border border-border rounded-lg p-3 mb-5">Initial setup: configure REDLEDGER_ADMIN_PASSWORD (at least 12 characters) on the server and restart. The initial username is admin unless configured otherwise.</p>}
        <label className="label" htmlFor="login-username">Username</label>
        <input id="login-username" autoComplete="username" className="input mb-5" required value={username} onChange={e => setUsername(e.target.value)} />
        <label className="label" htmlFor="login-password">Password</label>
        <input id="login-password" autoComplete="current-password" type="password" className="input mb-6" required value={password} onChange={e => setPassword(e.target.value)} />
        <button className="btn-primary w-full" disabled={busy || !methods}>{busy ? 'Signing in…' : 'Sign in'}<ArrowRight className="w-4 h-4" aria-hidden="true" /></button>
        {methods?.oidc && <><div className="flex items-center gap-3 my-5 text-xs text-text-muted"><span className="border-t border-border flex-1" />or<span className="border-t border-border flex-1" /></div><a className="btn-secondary w-full" href="/api/auth/oidc/login">Sign in with SSO</a></>}
        <p className="text-xs text-text-muted mt-6 leading-relaxed">Access is managed by your workspace administrator.</p>
      </form>
    </div>
  </main>;
}
