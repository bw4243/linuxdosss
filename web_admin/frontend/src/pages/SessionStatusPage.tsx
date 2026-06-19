import { useState } from 'react';
import { usePolling } from '../hooks/usePolling';
import { api, ApiRequestError } from '../api/client';
import { useToast } from '../components/Toast';
import type { SessionStatus, VerifyResult, RefreshResult } from '../types/session';

export function SessionStatusPage() {
  const { showToast } = useToast();
  const [verifyResult, setVerifyResult] = useState<VerifyResult | null>(null);
  const [verifyLoading, setVerifyLoading] = useState(false);
  const [refreshLoading, setRefreshLoading] = useState(false);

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
        showToast('success', result.message);
        status.refresh();
      } else {
        showToast('error', result.message);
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
        <h1 className="page__title">登录状态</h1>
        <p>加载中...</p>
      </div>
    );
  }

  if (status.error) {
    return (
      <div className="page">
        <h1 className="page__title">登录状态</h1>
        <p className="error-text">加载失败: {status.error}</p>
      </div>
    );
  }

  const s = status.data!;

  return (
    <div className="page">
      <h1 className="page__title">登录状态</h1>
      <p className="page__subtitle">Linux.do 论坛账号登录状态</p>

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
          <table className="detail-table" style={{ width: '100%' }}>
            <tbody>
              <tr>
                <td className="detail-table__label">浏览器 Cookie</td>
                <td>
                  {s.cookie_sources.browser ? (
                    <span className="status-badge status-badge--running">有效</span>
                  ) : (
                    <span className="status-badge status-badge--stopped">缺失</span>
                  )}
                </td>
              </tr>
              <tr>
                <td className="detail-table__label">API Cookie</td>
                <td>
                  {s.cookie_sources.api ? (
                    <span className="status-badge status-badge--running">有效</span>
                  ) : (
                    <span className="status-badge status-badge--stopped">缺失</span>
                  )}
                </td>
              </tr>
              <tr>
                <td className="detail-table__label">CF Clearance</td>
                <td>
                  {s.has_cf_clearance ? (
                    <span className="status-badge status-badge--running">存在</span>
                  ) : (
                    <span className="status-badge status-badge--unknown">缺失</span>
                  )}
                </td>
              </tr>
              <tr>
                <td className="detail-table__label">检测时间</td>
                <td className="detail-table__value">{formatTime(s.checked_at)}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="card__footer" style={{ display: 'flex', gap: 8 }}>
          <button
            className="btn btn--primary"
            onClick={handleVerify}
            disabled={verifyLoading}
          >
            {verifyLoading ? '验证中...' : '在线验证'}
          </button>
          <button
            className="btn btn--secondary"
            onClick={handleRefresh}
            disabled={refreshLoading}
          >
            {refreshLoading ? '刷新中...' : '刷新 Cookie'}
          </button>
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
            <pre className="code-block" style={{ marginTop: 8 }}>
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
