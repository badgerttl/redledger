import { useEffect, useRef, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useEngagement } from '../context/EngagementContext';
import { useChatNotifications } from '../context/ChatNotificationsContext';
import { LayoutDashboard, Server, AlertTriangle, Key, Terminal, CheckSquare, Clock, BookOpen, FileText,
  ChevronLeft, ChevronRight, Shield, Plus, MessageSquare, Settings, ScanLine, Crosshair, Target, X, Layers, Image } from 'lucide-react';

const GROUPS = [
  ['Engagement', [['', LayoutDashboard, 'Dashboard'], ['/scope', Target, 'Scope'], ['/activity', Clock, 'Activity']]],
  ['Work', [['/assets', Server, 'Assets'], ['/findings', AlertTriangle, 'Findings'], ['/evidence', Image, 'Evidence'], ['/credentials', Key, 'Credentials'],
    ['/tool-output', Terminal, 'Tool output'], ['/checklists', CheckSquare, 'Checklists'], ['/assistant', MessageSquare, 'Assistant'], ['/code-review', ScanLine, 'Code review']]],
  ['Delivery', [['/report', FileText, 'Reports']]],
];

export default function Sidebar({ mobileOpen, onMobileChange, toggleRef }) {
  const [collapsed, setCollapsed] = useState(false);
  const [desktop, setDesktop] = useState(() => window.matchMedia('(min-width: 768px)').matches);
  const { engagements, current, setCurrent } = useEngagement();
  const { unreadCount } = useChatNotifications();
  const navigate = useNavigate();
  const location = useLocation();
  const panel = useRef(null);
  const closeButton = useRef(null);
  const engId = location.pathname.match(/^\/e\/(\d+)/)?.[1] || current?.id;
  const compact = desktop && collapsed;
  const close = () => { onMobileChange(false); toggleRef.current?.focus(); };
  useEffect(() => {
    const media = window.matchMedia('(min-width: 768px)');
    const update = () => { setDesktop(media.matches); onMobileChange(false); };
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, [onMobileChange]);
  useEffect(() => { onMobileChange(false); }, [location.pathname, onMobileChange]);
  useEffect(() => {
    if (!mobileOpen) return;
    closeButton.current?.focus();
    const key = event => {
      if (event.key === 'Escape') { onMobileChange(false); toggleRef.current?.focus(); }
      if (event.key === 'Tab') {
        const controls = [...panel.current.querySelectorAll('button:not([disabled]), select, a')].filter(element => element.getClientRects().length);
        const first = controls[0], last = controls.at(-1);
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    };
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, [mobileOpen, onMobileChange, toggleRef]);
  const item = (to, Icon, label, scoped = true) => <NavLink key={to || 'dashboard'} to={scoped ? `/e/${engId}${to}` : to}
    end={to === '' || to === '/'} title={compact ? label : undefined} aria-label={label}
    aria-describedby={to === '/assistant' && unreadCount > 0 ? 'assistant-navigation-unread' : undefined}
    className={`nav-link relative ${compact ? 'justify-center !px-0' : ''}`}>
    <Icon className="w-4 h-4 shrink-0" strokeWidth={1.65} />{!compact && <span>{label}</span>}
    {to === '/assistant' && unreadCount > 0 && <span id="assistant-navigation-unread"
      aria-label={`${unreadCount} unread ${unreadCount === 1 ? 'reply' : 'replies'}`}
      className={`rounded-full bg-accent px-1.5 text-[0.625rem] font-semibold leading-4 text-white ${compact ? 'absolute -right-1 -top-1' : 'ml-auto shrink-0'}`}>{unreadCount > 99 ? '99+' : unreadCount}</span>}
  </NavLink>;
  return <>
    {mobileOpen && <button className="fixed inset-0 z-40 bg-black/40 md:hidden" aria-label="Close navigation overlay" onClick={close} tabIndex={-1} />}
    <aside ref={panel} id="primary-navigation" aria-label="Primary navigation" role={mobileOpen ? 'dialog' : undefined} aria-modal={mobileOpen || undefined}
      inert={!desktop && !mobileOpen ? '' : undefined}
      className={`fixed md:static inset-y-0 left-0 z-50 md:z-auto bg-sidebar border-r border-sidebar-border flex flex-col h-dvh shrink-0 transition-transform md:translate-x-0 ${mobileOpen ? 'translate-x-0' : '-translate-x-full'} ${compact ? 'w-[4.5rem]' : 'w-60 max-w-[calc(100vw-3rem)]'}`}>
      <div className={`flex items-center justify-between border-b border-sidebar-border shrink-0 h-16 ${compact ? 'px-3' : 'px-5'}`}>
        <button className="flex items-center gap-2.5 text-sidebar-text min-w-0" onClick={() => { setCurrent(null); navigate('/'); onMobileChange(false); }} aria-label="All engagements">
          <span className="brand-mark"><Shield className="w-[1.125rem] h-[1.125rem]" strokeWidth={1.75} /></span>{!compact && <span className="font-semibold text-base tracking-tight">RedLedger</span>}
        </button>
        <button ref={closeButton} className="md:hidden btn-ghost !p-1.5" aria-label="Close navigation" onClick={close}><X className="w-5 h-5" /></button>
      </div>
      {!compact && <div className="px-4 pt-5 pb-3">
        <label className="block text-[0.625rem] font-semibold uppercase tracking-widest text-sidebar-text-muted mb-2" htmlFor="current-engagement">Current engagement</label>
        <select id="current-engagement" className="input !bg-card !text-xs !font-medium !py-2" value={engId || ''} onChange={e => { if (e.target.value) navigate(`/e/${e.target.value}`); }}>
          <option value="">Select engagement</option>{engagements.map(e => <option key={e.id} value={e.id}>{e.name}</option>)}
        </select>
      </div>}
      <nav className={`flex-1 overflow-y-auto p-3 pt-2 ${compact ? 'space-y-4' : ''}`} aria-label="Sections">
        {item('/', Layers, 'All engagements', false)}
        {engId && GROUPS.map(([name, items]) => <section key={name} aria-label={name}>
          {!compact && <h2 className="nav-section-label">{name}</h2>}
          {items.map(([to, Icon, label]) => item(to, Icon, label))}
        </section>)}
        <section aria-label="Reference and settings">
          {!compact && <h2 className="nav-section-label">Reference / Settings</h2>}
          {item('/guides', BookOpen, 'Guides', false)}{item('/payloads', Crosshair, 'Payloads', false)}{item('/settings', Settings, 'Settings', false)}
        </section>
      </nav>
      <div className="border-t border-sidebar-border p-3 space-y-2">
        {!compact && <button className="btn-secondary !bg-transparent w-full !text-xs" onClick={() => { navigate('/?new=1'); onMobileChange(false); }}><Plus className="w-3.5 h-3.5" />New engagement</button>}
        <button className="hidden md:flex items-center justify-center gap-2 w-full h-7 text-sidebar-text-muted hover:text-sidebar-text text-[0.6875rem] rounded-md" aria-label={collapsed ? 'Expand navigation' : 'Collapse navigation'} onClick={() => setCollapsed(!collapsed)}>
          {collapsed ? <ChevronRight className="w-3.5 h-3.5" /> : <><ChevronLeft className="w-3.5 h-3.5" /><span>Collapse navigation</span></>}
        </button>
      </div>
    </aside>
  </>;
}
