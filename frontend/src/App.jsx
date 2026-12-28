import { useRef, useState } from 'react';
import AppHeader from './components/AppHeader';
import { UnsavedChangesProvider } from './context/UnsavedChangesContext';
import AuthGate from './components/AuthGate';
import { Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { EngagementProvider, useEngagement } from './context/EngagementContext';
import { SettingsProvider } from './context/SettingsContext';
import { CodeReviewScanProvider } from './context/CodeReviewScanContext';
import { ChatNotificationsProvider } from './context/ChatNotificationsContext';
import Sidebar from './components/Sidebar';
import Dashboard from './pages/Dashboard';
import Scope from './pages/Scope';
import Assets from './pages/Assets';
import AssetDetail from './pages/AssetDetail';
import Findings from './pages/Findings';
import Evidence from './pages/Evidence';
import FindingDetail from './pages/FindingDetail';
import Credentials from './pages/Credentials';
import CredentialDetail from './pages/CredentialDetail';
import ToolOutput from './pages/ToolOutput';
import Checklists from './pages/Checklists';
import ActivityLog from './pages/ActivityLog';
import Guides from './pages/Guides';
import Assistant from './pages/Assistant';
import Settings from './pages/Settings';
import Report from './pages/Report';
import CodeReview from './pages/CodeReview';
import Payloads from './pages/Payloads';


function LegacyAssistantRedirect() {
  const { current } = useEngagement();
  if (current?.id) return <Navigate to={`/e/${current.id}/assistant`} replace />;
  return <Navigate to="/" replace />;
}


function ContentWidth({ children }) {
  const { error } = useEngagement();
  const { pathname } = useLocation();
  const chat = /\/assistant\/?$/.test(pathname);
  const reading = /\/(scope|report|guides|settings)(\/|$)/.test(pathname);
  return <div className={`mx-auto w-full min-w-0 ${chat ? 'h-full' : ''} ${reading ? 'max-w-5xl' : 'max-w-none'}`}>
    {error && <p role="alert" className="mb-4 text-red-400">Could not load engagement: {error}</p>}
    {children}
  </div>;
}

export default function App() {
  const assistantPage = /\/assistant\/?$/.test(useLocation().pathname);
  const [navigationOpen, setNavigationOpen] = useState(false);
  const navigationToggle = useRef(null);
  return (
    <UnsavedChangesProvider>
    <AuthGate>
    <SettingsProvider>
    <CodeReviewScanProvider>
    <EngagementProvider>
    <ChatNotificationsProvider>
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[90] btn-primary">Skip to content</a>
      <div className="flex h-dvh overflow-hidden">
        <Sidebar mobileOpen={navigationOpen} onMobileChange={setNavigationOpen} toggleRef={navigationToggle} />
        <div className="flex flex-col flex-1 min-w-0 min-h-0">
        <AppHeader navigationOpen={navigationOpen} onOpenNavigation={() => setNavigationOpen(true)} navigationToggle={navigationToggle} />
        <main id="main-content" tabIndex={-1} className={`flex-1 min-w-0 min-h-0 px-4 md:px-6 lg:px-8 app-main data-dense ${assistantPage ? 'overflow-hidden py-3 lg:py-4' : 'overflow-y-auto py-6 lg:py-7'}`}>
          <ContentWidth>
            <Routes>
              <Route path="/" element={<Dashboard key="list" />} />
              <Route path="/e/:id" element={<Dashboard key="detail" />} />
              <Route path="/e/:id/scope" element={<Scope />} />
              <Route path="/e/:id/assets" element={<Assets />} />
              <Route path="/e/:id/assets/:assetId" element={<AssetDetail />} />
              <Route path="/e/:id/evidence" element={<Evidence />} />
              <Route path="/e/:id/findings" element={<Findings />} />
              <Route path="/e/:id/findings/:findingId" element={<FindingDetail />} />
              <Route path="/e/:id/credentials" element={<Credentials />} />
              <Route path="/e/:id/credentials/:credentialId" element={<CredentialDetail />} />
              <Route path="/e/:id/tool-output" element={<ToolOutput />} />
              <Route path="/e/:id/checklists" element={<Checklists />} />
              <Route path="/e/:id/activity" element={<ActivityLog />} />

              <Route path="/e/:id/report" element={<Report />} />
              <Route path="/guides" element={<Guides />} />
              <Route path="/payloads" element={<Payloads />} />
              <Route path="/e/:id/code-review" element={<CodeReview />} />
              <Route path="/assistant" element={<LegacyAssistantRedirect />} />
              <Route path="/e/:id/assistant" element={<Assistant />} />
              <Route path="/settings" element={<Settings />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </ContentWidth>
        </main>
        </div>
      </div>
    </ChatNotificationsProvider>
    </EngagementProvider>
    </CodeReviewScanProvider>
    </SettingsProvider>
    </AuthGate>
    </UnsavedChangesProvider>
  );
}
