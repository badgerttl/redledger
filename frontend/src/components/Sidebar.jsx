import { useEffect, useRef, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useEngagement } from '../context/EngagementContext';
import { LayoutDashboard, Server, AlertTriangle, Key, Terminal, CheckSquare, Clock, BookOpen, FileText,
  ChevronLeft, ChevronRight, Shield, Plus, MessageSquare, Settings, ScanLine, Crosshair, Target, Menu, X } from 'lucide-react';

const GROUPS = [
  ['Engagement', [['', LayoutDashboard, 'Dashboard'], ['/scope', Target, 'Scope'], ['/activity', Clock, 'Activity']]],
  ['Work', [['/assets', Server, 'Assets'], ['/findings', AlertTriangle, 'Findings'], ['/evidence', FileText, 'Evidence'], ['/credentials', Key, 'Credentials'],
    ['/tool-output', Terminal, 'Tool output'], ['/checklists', CheckSquare, 'Checklists'], ['/assistant', MessageSquare, 'Assistant'], ['/code-review', ScanLine, 'Code review']]],
  ['Delivery', [['/report', FileText, 'Reports']]],
];

export default function Sidebar() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [desktop, setDesktop] = useState(() => window.matchMedia('(min-width: 768px)').matches);
  const { engagements, current, setCurrent } = useEngagement();
  const navigate = useNavigate();
  const location = useLocation();
  const panel = useRef(null);
  const toggle = useRef(null);
  const engId = location.pathname.match(/^\/e\/(\d+)/)?.[1] || current?.id;
  const compact = desktop && collapsed;
  useEffect(() => {
    const media = window.matchMedia('(min-width: 768px)');
    const update = () => { setDesktop(media.matches); setMobileOpen(false); };
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  useEffect(() => { setMobileOpen(false); }, [location.pathname]);
  useEffect(() => {
    if (!mobileOpen) return;
    panel.current?.querySelector('button, select, a')?.focus();
    const key = event => {
      if (event.key === 'Escape') { setMobileOpen(false); toggle.current?.focus(); }
      if (event.key === 'Tab') {
        const controls = [...panel.current.querySelectorAll('button:not([disabled]), select, a')];
        const first = controls[0], last = controls.at(-1);
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    };
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, [mobileOpen]);
  const item = (to, Icon, label, scoped = true) => <NavLink key={to || 'dashboard'} to={scoped ? `/e/${engId}${to}` : to}
    end={to === ''} title={label} aria-label={label} className={({ isActive }) =>
      `flex items-center gap-3 min-h-10 rounded-lg px-3 text-sm transition-colors ${compact ? 'justify-center' : ''} ${isActive ? 'bg-accent/15 text-accent font-medium' : 'text-sidebar-text-muted hover:bg-white/5 hover:text-sidebar-text'}`}>
    <Icon className="w-4 h-4 shrink-0" />{!compact && <span>{label}</span>}
  </NavLink>;
  return <>
    <div className="md:hidden fixed top-0 inset-x-0 h-12 bg-sidebar border-b border-sidebar-border z-30 flex items-center pl-14 pr-28">
      <span className="text-xs text-sidebar-text truncate">{current?.name || 'RedLedger'}</span>
    </div>
    <button ref={toggle} type="button" className="md:hidden fixed top-1 left-2 z-50 p-2 text-sidebar-text" aria-label={mobileOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={mobileOpen} aria-controls="primary-navigation" onClick={() => setMobileOpen(!mobileOpen)}>
      {mobileOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
    </button>
    {mobileOpen && <button className="fixed inset-0 z-30 bg-black/60 md:hidden" aria-label="Close navigation overlay" onClick={() => setMobileOpen(false)} tabIndex={-1} />}
    <aside ref={panel} id="primary-navigation" aria-label="Primary navigation" role={mobileOpen ? 'dialog' : undefined} aria-modal={mobileOpen || undefined}
      inert={!desktop && !mobileOpen ? '' : undefined}
      className={`fixed md:static inset-y-0 left-0 z-40 bg-sidebar border-r border-sidebar-border flex flex-col h-dvh shrink-0 transition-transform md:translate-x-0 ${mobileOpen ? 'translate-x-0' : '-translate-x-full'} ${compact ? 'w-16' : 'w-60'}`}>
      <button className="h-14 flex items-center gap-2 border-b border-sidebar-border px-4 pl-14 md:pl-4 text-sidebar-text font-semibold shrink-0" onClick={() => { setCurrent(null); navigate('/'); }} aria-label="All engagements">
        <Shield className="w-5 h-5 shrink-0 text-accent" />{!compact && 'RedLedger'}
      </button>
      {!compact && <div className="p-3 border-b border-sidebar-border space-y-2">
        <label className="block text-xs text-sidebar-text-muted" htmlFor="current-engagement">Current engagement</label>
        <select id="current-engagement" className="w-full min-w-0 rounded-lg bg-sidebar text-sidebar-text border border-sidebar-border text-sm p-2" value={engId || ''} onChange={e => { if (e.target.value) navigate(`/e/${e.target.value}`); }}>
          <option value="">Select engagement</option>{engagements.map(e => <option key={e.id} value={e.id}>{e.name}</option>)}
        </select>
        <button className="flex items-center gap-1 text-xs text-sidebar-text-muted hover:text-sidebar-text py-1" onClick={() => navigate('/?new=1')}><Plus className="w-3 h-3" /> New engagement</button>
      </div>}
      <nav className="flex-1 overflow-y-auto p-2 space-y-4" aria-label="Sections">
        {engId && GROUPS.map(([name, items]) => <section key={name} aria-label={name}>
          {!compact && <h2 className="text-xs uppercase tracking-wider text-sidebar-text-muted px-3 mb-1">{name}</h2>}
          {items.map(([to, Icon, label]) => item(to, Icon, label))}
        </section>)}
        <section aria-label="Reference and settings">
          {!compact && <h2 className="text-xs uppercase tracking-wider text-sidebar-text-muted px-3 mb-1">Reference / Settings</h2>}
          {item('/guides', BookOpen, 'Guides', false)}{item('/payloads', Crosshair, 'Payloads', false)}{item('/settings', Settings, 'Settings', false)}
        </section>
      </nav>
      <button className="hidden md:flex items-center justify-center h-11 border-t border-sidebar-border text-sidebar-text-muted" aria-label={collapsed ? 'Expand navigation' : 'Collapse navigation'} onClick={() => setCollapsed(!collapsed)}>
        {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
      </button>
    </aside>
  </>;
}
