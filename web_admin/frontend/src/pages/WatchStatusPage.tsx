import { useState } from 'react';
import { usePolling } from '../hooks/usePolling';
import { api, ApiRequestError } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import { useToast } from '../components/Toast';
import { ConfirmDialog } from '../components/ConfirmDialog';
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
    degraded: 'status-badge--error',
    blocked: 'status-badge--error',
    warning: 'status-badge--unknown',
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

function HealthBadge({ status }: { status: string | undefined }) {
  const value = status || 'unknown';
  const className = value === 'ok'
    ? 'status-badge--running'
    : value === 'degraded' || value === 'blocked'
      ? 'status-badge--error'
      : 'status-badge--unknown';
  return <span className={`status-badge ${className}`}>{value}</span>;
}

interface DryRunRun {
  source_key: string;
  collector: string;
  fetched_count: number;
  hit_count: number;
  notify_count: number;
  error: string | null;
}

interface DryRunScanResult {
  dry_run: boolean;
  runs: DryRunRun[];
  hit_count: number;
  notify_count: number;
  eval_observation_count: number;
}

export function WatchStatusPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canOperate = user ? isOperator(user.role) : false;

  const [confirmAction, setConfirmAction] = useState<'stop' | 'restart' | null>(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [dryRunLoading, setDryRunLoading] = useState(false);
  const [dryRunResult, setDryRunResult] = useState<DryRunScanResult | null>(null);

  const statusResult = usePolling<WatchStatus>(
    () => api.get<WatchStatus>('/watch/status'),
    10000,
  );

  const healthResult = usePolling<SourceHealth[]>(
    () => api.get<SourceHealth[]>('/watch/sources/health'),
    10000,
  );

  const handleLifecycleAction = async (action: 'start' | 'stop' | 'restart') => {
    setActionLoading(true);
    try {
      await api.post(`/watch/${action}`);
      showToast('success', `监控已${action === 'start' ? '启动' : action === 'stop' ? '停止' : '重启'}`);
      statusResult.refresh();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '操作失败');
      }
    } finally {
      setActionLoading(false);
      setConfirmAction(null);
    }
  };

  const onConfirmAction = () => {
    if (confirmAction) handleLifecycleAction(confirmAction);
  };

  const handleDryRun = async () => {
    setDryRunLoading(true);
    try {
      const result = await api.post<DryRunScanResult>('/watch/scan/dry-run');
      setDryRunResult(result);
      showToast('success', '安全试扫完成');
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '安全试扫失败');
      }
    } finally {
      setDryRunLoading(false);
    }
  };

  return (
    <div className="page">
      <h1>监控状态</h1>

      {/* Lifecycle controls */}
      {canOperate && (
        <div className="section lifecycle-controls">
          <h2>生命周期控制</h2>
          <div className="btn-group">
            <button
              className="btn btn--primary"
              onClick={() => handleLifecycleAction('start')}
              disabled={actionLoading}
            >
              启动
            </button>
            <button
              className="btn btn--warning"
              onClick={() => setConfirmAction('stop')}
              disabled={actionLoading}
            >
              停止
            </button>
            <button
              className="btn btn--secondary"
              onClick={() => setConfirmAction('restart')}
              disabled={actionLoading}
            >
              重启
            </button>
            <button
              className="btn btn--secondary"
              onClick={handleDryRun}
              disabled={actionLoading || dryRunLoading}
            >
              {dryRunLoading ? '试扫中…' : '安全试扫'}
            </button>
          </div>
          {dryRunResult ? (
            <div className="status-detail" style={{ marginTop: '1rem' }}>
              <div className="status-detail__row">
                <span className="status-detail__label">试扫结果</span>
                <span>命中 {dryRunResult.hit_count}，通知 {dryRunResult.notify_count}</span>
              </div>
              {dryRunResult.runs.map((run) => (
                <div className="status-detail__row" key={run.source_key}>
                  <span className="status-detail__label">{run.source_key}</span>
                  <span>
                    {run.source_key}：抓取 {run.fetched_count}，命中 {run.hit_count}
                    {run.error ? `，错误 ${run.error}` : ''}
                  </span>
                </div>
              ))}
            </div>
          ) : null}
        </div>
      )}

      <ConfirmDialog
        open={confirmAction !== null}
        title={confirmAction === 'stop' ? '确认停止' : '确认重启'}
        message={confirmAction === 'stop'
          ? '停止监控后将不再采集新数据，确定要停止吗？'
          : '重启监控会短暂中断采集，确定要重启吗？'}
        confirmLabel={confirmAction === 'stop' ? '停止' : '重启'}
        danger={confirmAction === 'stop'}
        loading={actionLoading}
        onConfirm={onConfirmAction}
        onCancel={() => setConfirmAction(null)}
      />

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
              <span className="status-detail__label">总体健康</span>
              <HealthBadge status={statusResult.data.health?.overall_status} />
            </div>
            {statusResult.data.health?.cookie?.last_probe ? (
              <div className="status-detail__row">
                <span className="status-detail__label">Cookie 探测</span>
                <span>
                  {statusResult.data.health.cookie.last_probe.ok
                    ? '正常'
                    : statusResult.data.health.cookie.last_probe.category || '异常'}
                </span>
              </div>
            ) : null}
            <div className="status-detail__row">
              <span className="status-detail__label">当前源</span>
              <span>{statusResult.data.current_source || '--'}</span>
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">累计命中</span>
              <span>{statusResult.data.hits_total}</span>
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">待推送</span>
              <span>{statusResult.data.pending_count}</span>
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">最近扫描</span>
              <span>{formatTime(statusResult.data.last_scan_at)}</span>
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
                  <th>连续失败</th>
                  <th>错误类别</th>
                  <th>最近运行</th>
                  <th>错误信息</th>
                </tr>
              </thead>
              <tbody>
                {healthResult.data.map((source) => (
                  <tr key={source.key}>
                    <td>{source.value || source.raw || source.key}</td>
                    <td><SourceStatusBadge status={source.health_status} /></td>
                    <td>{source.consecutive_failures ? `连续失败 ${source.consecutive_failures} 次` : '--'}</td>
                    <td className="td-muted">{source.last_error_category || '--'}</td>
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
