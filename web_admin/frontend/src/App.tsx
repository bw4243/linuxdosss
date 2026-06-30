import { Routes, Route, Navigate } from 'react-router-dom';
import { useAuth } from './auth/AuthProvider';
import { PermissionGuard } from './auth/PermissionGuard';
import { LoginPage } from './auth/LoginPage';
import { AppLayout } from './layout/AppLayout';
import { DashboardPage } from './pages/DashboardPage';
import { WatchStatusPage } from './pages/WatchStatusPage';
import { RulesPage } from './pages/RulesPage';
import { RuleEditorPage } from './pages/RuleEditorPage';
import { AuthorAllowlistPage } from './pages/AuthorAllowlistPage';
import { HitsPage } from './pages/HitsPage';
import { HitDetailPage } from './pages/HitDetailPage';
import { SourcesPage } from './pages/SourcesPage';
import { SchedulePage } from './pages/SchedulePage';
import { CDKeyPage } from './pages/CDKeyPage';
import { KeywordMonitorPage } from './pages/KeywordMonitorPage';
import { MessagesPage } from './pages/MessagesPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { SessionStatusPage } from './pages/SessionStatusPage';
import { ToastProvider } from './components/Toast';
import { AdminPage } from './pages/admin/AdminPage';
import { SettingsPage } from './pages/admin/SettingsPage';
import { NotifierPage } from './pages/admin/NotifierPage';
import { LLMPage } from './pages/admin/LLMPage';
import { AuditPage } from './pages/admin/AuditPage';
import { AutotunePage } from './pages/admin/AutotunePage';
import { RecommendationsPage } from './pages/admin/RecommendationsPage';
import { ExperimentsPage } from './pages/admin/ExperimentsPage';

export function App() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="loading-screen">
        <div className="loading-spinner" />
        <p>加载中...</p>
      </div>
    );
  }

  return (
    <ToastProvider>
      <Routes>
        <Route path="/login" element={user ? <Navigate to="/" replace /> : <LoginPage />} />
        <Route
          path="/*"
          element={
            <PermissionGuard>
              <AppLayout>
                <Routes>
                  <Route path="/" element={<Navigate to="/dashboard" replace />} />
                  <Route path="/dashboard" element={<DashboardPage />} />
                  <Route path="/watch" element={<WatchStatusPage />} />
                  <Route path="/rules" element={<RulesPage />} />
                  <Route path="/author-allowlist" element={<AuthorAllowlistPage />} />
                  <Route path="/rules/new" element={
                    <PermissionGuard minRole="operator">
                      <RuleEditorPage />
                    </PermissionGuard>
                  } />
                  <Route path="/rules/:name/edit" element={
                    <PermissionGuard minRole="operator">
                      <RuleEditorPage />
                    </PermissionGuard>
                  } />
                  <Route path="/hits" element={<HitsPage />} />
                  <Route path="/hits/:id" element={<HitDetailPage />} />
                  <Route path="/sources" element={<SourcesPage />} />
                  <Route path="/schedule" element={<SchedulePage />} />
                  <Route path="/session" element={<SessionStatusPage />} />
                  <Route path="/cdkey" element={<CDKeyPage />} />
                  <Route path="/keyword" element={<KeywordMonitorPage />} />
                  <Route
                    path="/admin"
                    element={
                      <PermissionGuard minRole="admin">
                        <AdminPage />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/admin/settings"
                    element={
                      <PermissionGuard minRole="admin">
                        <SettingsPage />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/admin/notifier"
                    element={
                      <PermissionGuard minRole="admin">
                        <NotifierPage />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/admin/llm"
                    element={
                      <PermissionGuard minRole="admin">
                        <LLMPage />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/admin/audit"
                    element={
                      <PermissionGuard minRole="admin">
                        <AuditPage />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/admin/autotune"
                    element={
                      <PermissionGuard minRole="admin">
                        <AutotunePage />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/admin/recommendations"
                    element={
                      <PermissionGuard minRole="admin">
                        <RecommendationsPage />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/admin/experiments"
                    element={
                      <PermissionGuard minRole="admin">
                        <ExperimentsPage />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/messages"
                    element={
                      <PermissionGuard minRole="operator">
                        <MessagesPage />
                      </PermissionGuard>
                    }
                  />
                  <Route path="*" element={<NotFoundPage />} />
                </Routes>
              </AppLayout>
            </PermissionGuard>
          }
        />
      </Routes>
    </ToastProvider>
  );
}
