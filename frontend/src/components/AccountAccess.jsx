import { useEffect, useState } from 'react';
import api from '../api/client';
import { useEngagement } from '../context/EngagementContext';

export default function AccountAccess() {
  const { engagements, current } = useEngagement();
  const [admin, setAdmin] = useState(false);
  const [users, setUsers] = useState([]);
  const [members, setMembers] = useState([]);
  const [engagement, setEngagement] = useState('');
  const [userId, setUserId] = useState('');
  const [role, setRole] = useState('viewer');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [oldPassword, setOldPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const loadUsers = async () => setUsers((await api.get('/auth/users')).data);
  const loadMembers = async () => { if (engagement) setMembers((await api.get(`/auth/engagements/${engagement}/members`)).data); };
  useEffect(() => { api.get('/auth/session').then(({ data }) => {
    setAdmin(data.user.is_admin); if (data.user.is_admin) loadUsers().catch(err => setError(err.message));
  }).catch(err => setError(err.message)); }, []);
  useEffect(() => { setEngagement(current?.id ? String(current.id) : ''); }, [current?.id]);
  useEffect(() => { if (admin) loadMembers().catch(err => setError(err.message)); }, [engagement, admin]);
  const run = async (action) => { setBusy(true); setError(''); setMessage(''); try { await action(); setMessage('Saved'); } catch (err) { setError(err.message); } finally { setBusy(false); } };
  return <section className="card space-y-5">
    <h2 className="text-base font-medium">Account and engagement access</h2>
    {error && <p role="alert" className="text-red-400">{error}</p>}
    {message && <p role="status">{message}</p>}
    <form className="grid gap-3 sm:grid-cols-3" onSubmit={e => { e.preventDefault(); run(async () => {
      const { data } = await api.post('/auth/password', { current_password: oldPassword, new_password: newPassword });
      api.defaults.headers.common['X-CSRF-Token'] = data.csrf_token; setOldPassword(''); setNewPassword('');
    }); }}>
      <label>Current password<input className="input mt-1" type="password" autoComplete="current-password" required value={oldPassword} onChange={e => setOldPassword(e.target.value)} /></label>
      <label>New password<input className="input mt-1" type="password" autoComplete="new-password" minLength={12} required value={newPassword} onChange={e => setNewPassword(e.target.value)} /></label>
      <button disabled={busy} className="btn-secondary self-end">Change local password</button>
    </form>
    {admin && <>
      <form className="grid gap-3 sm:grid-cols-3" onSubmit={e => { e.preventDefault(); run(async () => {
        await api.post('/auth/users', { username, password }); setUsername(''); setPassword(''); await loadUsers();
      }); }}>
        <label>New username<input className="input mt-1" required value={username} onChange={e => setUsername(e.target.value)} /></label>
        <label>Initial password<input className="input mt-1" type="password" autoComplete="new-password" minLength={12} required value={password} onChange={e => setPassword(e.target.value)} /></label>
        <button disabled={busy} className="btn-secondary self-end">Create local account</button>
      </form>
      <p className="text-sm text-text-muted">SSO users appear after their first sign-in. New accounts have no access to existing engagements until assigned. Administrators can access all engagements.</p>
      <form className="grid gap-3 sm:grid-cols-4" onSubmit={e => { e.preventDefault(); run(async () => {
        await api.put(`/auth/engagements/${engagement}/members`, { user_id: Number(userId), role }); await loadMembers();
      }); }}>
        <label>Engagement<select className="input mt-1" required value={engagement} onChange={e => setEngagement(e.target.value)}><option value="">Select engagement</option>{engagements.map(e => <option key={e.id} value={e.id}>{e.name}</option>)}</select></label>
        <label>Account<select className="input mt-1" required value={userId} onChange={e => setUserId(e.target.value)}><option value="">Select account</option>{users.filter(u => u.active && !u.is_admin).map(u => <option key={u.id} value={u.id}>{u.username}{u.oidc_subject ? ` · SSO ${u.oidc_subject}` : ''}</option>)}</select></label>
        <label>Access<select className="input mt-1" value={role} onChange={e => setRole(e.target.value)}><option value="viewer">Viewer</option><option value="editor">Editor</option></select></label>
        <button disabled={busy} className="btn-secondary self-end">Assign access</button>
      </form>
      <ul className="space-y-2">{members.map(m => <li key={m.user_id} className="flex justify-between items-center gap-3 text-sm">
        <span>{users.find(u => u.id === m.user_id)?.username || m.user_id} · {m.role}</span>
        <button className="btn-ghost" disabled={busy} onClick={() => run(async () => { await api.delete(`/auth/engagements/${engagement}/members/${m.user_id}`); await loadMembers(); })}>Remove access</button>
      </li>)}</ul>
      <details><summary className="cursor-pointer">Account status</summary><ul>{users.map(u => <li key={u.id} className="flex justify-between items-center py-2 text-sm"><span>{u.username} · {u.is_admin ? 'Administrator' : 'Member'}</span><button className="btn-ghost" disabled={busy} onClick={() => run(async () => { await api.patch(`/auth/users/${u.id}`, { active: !u.active }); await loadUsers(); })}>{u.active ? 'Disable account' : 'Enable account'}</button></li>)}</ul></details>
    </>}
  </section>;
}
