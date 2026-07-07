import { useState } from 'react';
import { usePolling } from '../hooks/usePolling';
import { api, ApiRequestError } from '../api/client';
import { useToast } from '../components/Toast';
import type { SessionStatus, VerifyResult, RefreshResult } from '../types/session';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';

export function SessionStatusPage() {
  const { showToast } = useToast();
  const { user } = useAuth();
  const [verifyResult, setVerifyResult] = useState<VerifyResult | null>(null);
  const [verifyLoading, setVerifyLoading] = useState(false);
  const [refreshLoading, setRefreshLoading] = useState(false);
  const canRefresh = isOperator(user?.role ?? null);

  const status = usePolling<SessionStatus>(
    () => api.get<SessionStatus>('/session/status'),
    30000,
  );

  const handleVerify = async () => {
    setVerifyLoading(true);
    setVerifyResult(null);
    try {
      const result = await api.get<VerifyResult>('/session/verify');
      setVerifyResult(result);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '验证请求失败');
      }
    } finally {
      setVerifyLoading(false);
    }
  };

  const handleRefresh = async () => {
    setRefreshLoading(true);
    try {
      const result = await api.post<RefreshResult>('/session/refresh');
      if (result.success) {
        showToast('success', result.message || '刷新成功');
        status.refresh();
      } else {
        showToast('error', result.message || '刷新失败');
      }
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '刷新失败');
      }
    } finally {
      setRefreshLoading(false);
    }
  };

  if (status.loading && !status.data) {
    return (
      <div className="page">
        <h1>登录状态</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  if (status.error) {
    return (
      <div className="page">
        <h1>登录状态</h1>
        <div className="error-alert">
          <p>加载失败: {status.error}</p>
          <button className="btn-retry" onClick={status.refresh}>重试</button>
        </div>
      </div>
    );
  }

  const s = status.data!;

  return (
    <div className="page">
      <h1>登录状态</h1>

      {/* Status card */}
      <div className="card" style={{ maxWidth: 560 }}>
        <div className="card__header">
          <span style={{ fontSize: 20 }}>🔐</span>
          <span style={{ fontWeight: 600 }}>Linux.do 登录</span>
          {s.logged_in ? (
            <span className="status-badge status-badge--running">已登录</span>
          ) : (
            <span className="status-badge status-badge--error">未登录</span>
          )}
        </div>

        <div className="card__body">
          <div className="status-detail">
            <div className="status-detail__row">
              <span className="status-detail__label">浏览器 Cookie</span>
              {s.cookie_sources.browser ? (
                <span className="status-badge status-badge--running">有效</span>
              ) : (
                <span className="status-badge status-badge--stopped">缺失</span>
              )}
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">API Cookie</span>
              {s.cookie_sources.api ? (
                <span className="status-badge status-badge--running">有效</span>
              ) : (
                <span className="status-badge status-badge--stopped">缺失</span>
              )}
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">CF Clearance</span>
              {s.has_cf_clearance ? (
                <span className="status-badge status-badge--running">存在</span>
              ) : (
                <span className="status-badge status-badge--unknown">缺失</span>
              )}
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">检测时间</span>
              <span>{formatTime(s.checked_at)}</span>
            </div>
          </div>

          <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
            <button
              className="btn btn--primary"
              onClick={handleVerify}
              disabled={verifyLoading}
            >
              {verifyLoading ? '验证中...' : '在线验证'}
            </button>
            {canRefresh && (
              <button
                className="btn btn--secondary"
                onClick={handleRefresh}
                disabled={refreshLoading}
              >
                {refreshLoading ? '刷新中...' : '刷新 Cookie'}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Verify result */}
      {verifyResult && (
        <div className="card" style={{ maxWidth: 560, marginTop: 16 }}>
          <div className="card__header">
            <span style={{ fontSize: 20 }}>{verifyResult.valid ? '✅' : '❌'}</span>
            <span style={{ fontWeight: 600 }}>验证结果</span>
          </div>
          <div className="card__body">
            <p>{verifyResult.message}</p>
            {verifyResult.valid && verifyResult.username && (
              <p style={{ marginTop: 8 }}>
                用户名: <strong>{verifyResult.username}</strong>
                {verifyResult.user_id && <span style={{ color: 'var(--color-text-muted)', marginLeft: 8 }}>ID: {verifyResult.user_id}</span>}
              </p>
            )}
          </div>
        </div>
      )}

      {/* Not-logged-in hint */}
      {!s.logged_in && (
        <div className="card" style={{ maxWidth: 560, marginTop: 16 }}>
          <div className="card__header">
            <span style={{ fontSize: 20 }}>💡</span>
            <span style={{ fontWeight: 600 }}>登录指引</span>
          </div>
          <div className="card__body">
            <p>当前未检测到有效的登录 Cookie。请在服务器终端执行以下命令完成登录：</p>
            <pre style={{ marginTop: 8, padding: '8px 12px', background: 'var(--color-bg-muted)', borderRadius: 4, fontSize: 13, overflowX: 'auto' }}>
              python3 bootstrap_login_profile.py
            </pre>
            <p style={{ marginTop: 8, color: 'var(--color-text-muted)' }}>
              脚本将打开浏览器窗口，请手动完成登录和人机验证，登录成功后 Cookie 会自动保存。
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

function formatTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return '--';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}
