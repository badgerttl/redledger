import { UnsavedChangesProvider } from './context/UnsavedChangesContext';
import AuthGate from './components/AuthGate';
import { Routes, Route, Navigate, Link, useLocation } from 'react-router-dom';
import { EngagementProvider, useEngagement } from './context/EngagementContext';
import { SettingsProvider } from './context/SettingsContext';
import { CodeReviewScanProvider } from './context/CodeReviewScanContext';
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
  const { current, error } = useEngagement();
  const { pathname } = useLocation();
  const reading = /\/(scope|report|guides|settings)(\/|$)/.test(pathname);
  return <div className={`mx-auto w-full min-w-0 ${reading ? 'max-w-5xl' : 'max-w-none'}`}>
    {error && <p role="alert" className="mb-4 text-red-400">Could not load engagement: {error}</p>}
    {current && <div className="mb-4 pr-24 text-xs text-text-muted truncate"><span>Engagement · </span><Link className="text-text-secondary hover:text-accent" to={`/e/${current.id}`}>{current.name}</Link></div>}
    {children}
  </div>;
}

export default function App() {
  return (
    <UnsavedChangesProvider>
    <AuthGate>
    <SettingsProvider>
    <CodeReviewScanProvider>
    <EngagementProvider>
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[90] btn-primary">Skip to content</a>
      <div className="flex h-screen overflow-hidden">
        <Sidebar />
        <main id="main-content" tabIndex={-1} className="flex-1 min-w-0 overflow-y-auto p-3 pt-16 md:p-5 lg:p-6 app-main data-dense">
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
    </EngagementProvider>
    </CodeReviewScanProvider>
    </SettingsProvider>
    </AuthGate>
    </UnsavedChangesProvider>
  );
}
