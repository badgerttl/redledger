import { Link, useLocation } from 'react-router-dom';
import { ChevronRight, LogOut, Menu } from 'lucide-react';
import { useEngagement } from '../context/EngagementContext';
import { useChatNotifications } from '../context/ChatNotificationsContext';
import { useAuth } from './AuthGate';

const SECTIONS = { scope: 'Scope', activity: 'Activity', assets: 'Assets', findings: 'Findings', evidence: 'Evidence', credentials: 'Credentials', 'tool-output': 'Tool output', checklists: 'Checklists', assistant: 'Assistant', 'code-review': 'Code review', report: 'Reports', guides: 'Guides', payloads: 'Payloads', settings: 'Settings' };
export default function AppHeader({ navigationOpen, onOpenNavigation, navigationToggle }) {
  const { current } = useEngagement();
  const { unreadCount } = useChatNotifications();
  const user = useAuth();
  const { pathname } = useLocation();
  const scoped = /^\/e\/\d+/.test(pathname);
  const parts = pathname.split('/').filter(Boolean);
  const section = scoped ? SECTIONS[parts[2]] || 'Dashboard' : SECTIONS[parts[0]] || 'Engagements';
  return <header className="app-header flex items-center justify-between gap-3 px-3 md:px-6 lg:px-8 shrink-0">
    <div className="flex min-w-0 items-center gap-3">
      <button ref={navigationToggle} type="button" className="btn-ghost relative md:hidden !p-2 shrink-0" aria-label="Open navigation" aria-expanded={navigationOpen} aria-controls="primary-navigation" aria-describedby={unreadCount > 0 ? 'assistant-mobile-unread' : undefined} onClick={onOpenNavigation}><Menu className="w-5 h-5" />
        {unreadCount > 0 && <span id="assistant-mobile-unread" aria-label={`${unreadCount} unread ${unreadCount === 1 ? 'reply' : 'replies'}`} className="absolute -right-1 -top-1 rounded-full bg-accent px-1.5 text-[0.625rem] font-semibold leading-4 text-white">{unreadCount > 99 ? '99+' : unreadCount}</span>}
      </button>
      <nav aria-label="Breadcrumb" className="flex items-center gap-2 min-w-0 text-xs">
        <Link to="/" className="text-text-muted hover:text-text-primary hidden sm:inline shrink-0">Workspace</Link>
        <ChevronRight className="hidden sm:block w-3 h-3 text-text-muted shrink-0" aria-hidden="true" />
        {scoped && current && <><Link to={`/e/${current.id}`} className="max-w-[16rem] lg:max-w-[28rem] truncate text-text-secondary hover:text-text-primary" title={current.name}>{current.name}</Link><ChevronRight className="w-3 h-3 text-text-muted shrink-0 hidden sm:block" aria-hidden="true" /></>}
        <span className={`text-text-primary font-medium truncate ${scoped && current ? 'hidden sm:block' : ''}`}>{section}</span>
      </nav>
    </div>
    <div className="flex items-center gap-3 shrink-0">
      <div className="hidden sm:flex items-center gap-2.5 border-r border-border pr-3">
        <span className="w-7 h-7 rounded-full surface-muted border border-border flex items-center justify-center text-xs font-semibold text-text-secondary" aria-hidden="true">{user.username.slice(0, 1).toUpperCase()}</span>
        <span className="text-xs text-text-secondary max-w-28 truncate">{user.username}</span>
      </div>
      <button type="button" className="btn-ghost !px-2 text-xs" aria-label="Sign out" title="Sign out" onClick={user.signOut} disabled={user.signingOut}><LogOut className="w-4 h-4" /><span className="hidden sm:inline">Sign out</span></button>
    </div>
  </header>;
}
