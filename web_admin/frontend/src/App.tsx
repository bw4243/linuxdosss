import { Routes, Route, Navigate } from 'react-router-dom';
import { useAuth } from './auth/AuthProvider';
import { PermissionGuard } from './auth/PermissionGuard';
import { LoginPage } from './auth/LoginPage';
import { AppLayout } from './layout/AppLayout';
import { DashboardPage } from './pages/DashboardPage';
import { WatchStatusPage } from './pages/WatchStatusPage';
import { RulesPage } from './pages/RulesPage';
import { RuleEditorPage } from './pages/RuleEditorPage';
import { HitsPage } from './pages/HitsPage';
import { HitDetailPage } from './pages/HitDetailPage';
import { SourcesPage } from './pages/SourcesPage';
import { SchedulePage } from './pages/SchedulePage';
import { NotFoundPage } from './pages/NotFoundPage';
import { ToastProvider } from './components/Toast';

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
                  <Route
                    path="/notifier"
                    element={
                      <PermissionGuard minRole="operator">
                        <PlaceholderPage title="Notifier" />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/llm"
                    element={
                      <PermissionGuard minRole="operator">
                        <PlaceholderPage title="LLM" />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/admin"
                    element={
                      <PermissionGuard minRole="admin">
                        <PlaceholderPage title="Admin" />
                      </PermissionGuard>
                    }
                  />
                  <Route
                    path="/messages"
                    element={
                      <PermissionGuard minRole="operator">
                        <PlaceholderPage title="Messages" />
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

function PlaceholderPage({ title }: { title: string }) {
  return (
    <div className="placeholder-page">
      <h1>{title}</h1>
      <p>此页面正在开发中。</p>
    </div>
  );
}
