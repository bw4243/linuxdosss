import { usePolling } from '../hooks/usePolling';
import { api } from '../api/client';
import type { WatchStatus, SourceHealth } from '../types/dashboard';

function formatTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return '--';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

function StatusBadge({ running, lastError }: { running: boolean; lastError: string | null }) {
  if (lastError) return <span className="status-badge status-badge--error">错误</span>;
  if (running) return <span className="status-badge status-badge--running">运行中</span>;
  return <span className="status-badge status-badge--stopped">已停止</span>;
}

function SourceStatusBadge({ status }: { status: string }) {
  const classMap: Record<string, string> = {
    ok: 'status-badge--running',
    error: 'status-badge--error',
    disabled: 'status-badge--stopped',
    never_run: 'status-badge--unknown',
  };
  const labelMap: Record<string, string> = {
    ok: '正常',
    error: '错误',
    disabled: '已禁用',
    never_run: '未运行',
  };
  return (
    <span className={`status-badge ${classMap[status] || 'status-badge--unknown'}`}>
      {labelMap[status] || status}
    </span>
  );
}

export function WatchStatusPage() {
  const statusResult = usePolling<WatchStatus>(
    () => api.get<WatchStatus>('/watch/status'),
    10000,
  );

  const healthResult = usePolling<SourceHealth[]>(
    () => api.get<SourceHealth[]>('/watch/sources/health'),
    10000,
  );

  return (
    <div className="page">
      <h1>监控状态</h1>

      {/* Status section */}
      <div className="section">
        <h2>运行时状态</h2>
        {statusResult.loading && !statusResult.data ? (
          <div className="card-loading"><div className="loading-spinner" /></div>
        ) : statusResult.error && !statusResult.data ? (
          <div className="error-alert">
            <p>{statusResult.error}</p>
            {statusResult.error.includes('503') || statusResult.error.includes('服务器错误') ? (
              <p className="error-hint">提示：监控运行时可能未初始化或配置异常，请检查后端日志。</p>
            ) : null}
            <button className="btn-retry" onClick={statusResult.refresh}>重试</button>
          </div>
        ) : statusResult.data ? (
          <div className="status-detail">
            <div className="status-detail__row">
              <span className="status-detail__label">状态</span>
              <StatusBadge running={statusResult.data.running} lastError={statusResult.data.last_error} />
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">扫描次数</span>
              <span>{statusResult.data.scan_count}</span>
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">推送次数</span>
              <span>{statusResult.data.push_count}</span>
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">最近扫描</span>
              <span>{formatTime(statusResult.data.last_scan_at)}</span>
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">最近推送</span>
              <span>{formatTime(statusResult.data.last_push_at)}</span>
            </div>
            {statusResult.data.last_error && (
              <div className="status-detail__row status-detail__row--error">
                <span className="status-detail__label">最近错误</span>
                <span className="error-text">{statusResult.data.last_error}</span>
              </div>
            )}
          </div>
        ) : null}
      </div>

      {/* Sources health */}
      <div className="section">
        <h2>监控源健康</h2>
        {healthResult.loading && !healthResult.data ? (
          <div className="card-loading"><div className="loading-spinner" /></div>
        ) : healthResult.error && !healthResult.data ? (
          <div className="error-alert">
            <p>{healthResult.error}</p>
            <button className="btn-retry" onClick={healthResult.refresh}>重试</button>
          </div>
        ) : !healthResult.data || healthResult.data.length === 0 ? (
          <p className="empty-state">暂无监控源数据</p>
        ) : (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>源名称</th>
                  <th>状态</th>
                  <th>最近运行</th>
                  <th>错误信息</th>
                </tr>
              </thead>
              <tbody>
                {healthResult.data.map((source) => (
                  <tr key={source.source_key}>
                    <td>{source.name || source.source_key}</td>
                    <td><SourceStatusBadge status={source.status} /></td>
                    <td className="td-nowrap">{formatTime(source.last_run_at)}</td>
                    <td className="td-muted">{source.last_error || '--'}</td>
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
