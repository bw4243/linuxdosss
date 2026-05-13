import { useAuth } from '../auth/AuthProvider';
import { usePolling } from '../hooks/usePolling';
import { api } from '../api/client';
import type { DashboardData, WatchStatus, LogEntry } from '../types/dashboard';

function formatTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return '--';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

function StatusIndicator({ running, error }: { running: boolean | null; error: string | null }) {
  if (running === null) return <span className="status-badge status-badge--unknown">未知</span>;
  if (error) return <span className="status-badge status-badge--error">错误</span>;
  if (running) return <span className="status-badge status-badge--running">运行中</span>;
  return <span className="status-badge status-badge--stopped">已停止</span>;
}

function CardError({ error, onRetry }: { error: string; onRetry: () => void }) {
  return (
    <div className="card-error">
      <span className="card-error__msg">{error}</span>
      <button className="btn-retry" onClick={onRetry}>重试</button>
    </div>
  );
}

function CardLoading() {
  return <div className="card-loading"><div className="loading-spinner" /></div>;
}

export function DashboardPage() {
  const { user } = useAuth();

  const dashboard = usePolling<DashboardData>(
    () => api.get<DashboardData>('/admin/dashboard'),
    10000,
  );

  const status = usePolling<WatchStatus>(
    () => api.get<WatchStatus>('/watch/status'),
    10000,
  );

  const logs = usePolling<LogEntry[]>(
    () => api.get<LogEntry[]>('/watch/logs'),
    10000,
  );

  return (
    <div className="page dashboard-page">
      <h1>总览</h1>
      <p className="page-subtitle">欢迎回来，{user?.username}</p>

      <div className="dashboard-cards">
        {/* Running status */}
        <div className="card">
          <h3>监控状态</h3>
          {status.loading && !status.data ? <CardLoading /> :
           status.error && !status.data ? <CardError error={status.error} onRetry={status.refresh} /> :
           <div className="card__value">
             <StatusIndicator running={status.data?.running ?? null} error={status.data?.last_error ?? null} />
           </div>}
        </div>

        {/* Last scan */}
        <div className="card">
          <h3>最近扫描</h3>
          {status.loading && !status.data ? <CardLoading /> :
           status.error && !status.data ? <CardError error={status.error} onRetry={status.refresh} /> :
           <p className="card__value">{formatTime(status.data?.last_scan_at)}</p>}
        </div>

        {/* Hits today */}
        <div className="card">
          <h3>今日命中</h3>
          {dashboard.loading && !dashboard.data ? <CardLoading /> :
           dashboard.error && !dashboard.data ? <CardError error={dashboard.error} onRetry={dashboard.refresh} /> :
           <p className="card__value card__value--large">{dashboard.data?.hits.today ?? '--'}</p>}
        </div>

        {/* Pushes today */}
        <div className="card">
          <h3>今日推送</h3>
          {dashboard.loading && !dashboard.data ? <CardLoading /> :
           dashboard.error && !dashboard.data ? <CardError error={dashboard.error} onRetry={dashboard.refresh} /> :
           <p className="card__value card__value--large">{dashboard.data?.pushes.today ?? '--'}</p>}
        </div>

        {/* Active rules */}
        <div className="card">
          <h3>活跃规则</h3>
          {dashboard.loading && !dashboard.data ? <CardLoading /> :
           dashboard.error && !dashboard.data ? <CardError error={dashboard.error} onRetry={dashboard.refresh} /> :
           <p className="card__value card__value--large">{dashboard.data?.rules.enabled ?? '--'}</p>}
        </div>

        {/* Sources */}
        <div className="card">
          <h3>监控源</h3>
          {dashboard.loading && !dashboard.data ? <CardLoading /> :
           dashboard.error && !dashboard.data ? <CardError error={dashboard.error} onRetry={dashboard.refresh} /> :
           <p className="card__value card__value--large">
             {dashboard.data ? `${dashboard.data.sources.enabled}/${dashboard.data.sources.total}` : '--'}
           </p>}
        </div>
      </div>

      {/* Recent logs */}
      <div className="section">
        <h2>最近日志</h2>
        {logs.loading && !logs.data ? (
          <CardLoading />
        ) : logs.error && !logs.data ? (
          <CardError error={logs.error} onRetry={logs.refresh} />
        ) : !logs.data || logs.data.length === 0 ? (
          <p className="empty-state">暂无日志</p>
        ) : (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>级别</th>
                  <th>来源</th>
                  <th>消息</th>
                </tr>
              </thead>
              <tbody>
                {logs.data.slice(0, 20).map((entry, idx) => (
                  <tr key={idx}>
                    <td className="td-nowrap">{formatTime(entry.timestamp)}</td>
                    <td>
                      <span className={`log-level log-level--${entry.level.toLowerCase()}`}>
                        {entry.level}
                      </span>
                    </td>
                    <td className="td-muted">{entry.logger ?? '--'}</td>
                    <td>{entry.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
