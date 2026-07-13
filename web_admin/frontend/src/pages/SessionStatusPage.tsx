import { useState } from 'react';
import { usePolling } from '../hooks/usePolling';
import { api, ApiRequestError } from '../api/client';
import { useToast } from '../components/Toast';
import type { SessionStatus, VerifyResult, RefreshResult } from '../types/session';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';

type SessionHealth = {
  local: {
    has_auth_cookies: boolean;
    has_cf_clearance: boolean;
    sources: Record<string, boolean>;
    api_cookie_mtime?: string | null;
    cookie_names?: string[];
  };
  online: {
    cf_ready: boolean;
    forum_auth_ready: boolean;
    category: string;
    detail: string;
    username?: string | null;
    user_id?: number | null;
  };
  worker: {
    socket_ok: boolean;
    profile_has_cf: boolean;
    profile_has_auth: boolean;
    detail?: string;
  };
  checked_at: string;
};

export function SessionStatusPage() {
  const { showToast } = useToast();
  const { user } = useAuth();
  const [verifyResult, setVerifyResult] = useState<VerifyResult | null>(null);
  const [verifyLoading, setVerifyLoading] = useState(false);
  const [refreshLoading, setRefreshLoading] = useState(false);
  const [health, setHealth] = useState<SessionHealth | null>(null);
  const [healthLoading, setHealthLoading] = useState(false);
  const canRefresh = isOperator(user?.role ?? null);

  const status = usePolling<SessionStatus>(
    () => api.get<SessionStatus>('/session/status'),
    30000,
  );

  const loadHealth = async () => {
    setHealthLoading(true);
    try {
      const result = await api.get<SessionHealth>('/session/health');
      setHealth(result);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '健康检查失败');
      }
    } finally {
      setHealthLoading(false);
    }
  };

  const handleVerify = async () => {
    setVerifyLoading(true);
    setVerifyResult(null);
    try {
      const result = await api.get<VerifyResult>('/session/verify');
      setVerifyResult(result);
      await loadHealth();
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
        await loadHealth();
      } else {
        showToast('error', result.message || '刷新失败');
        await loadHealth();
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
  const onlineReady = health?.online.forum_auth_ready === true || verifyResult?.valid === true;
  const onlineFailed = (verifyResult && !verifyResult.valid) || health?.online.forum_auth_ready === false;
  const showRecovery = !s.logged_in || !!onlineFailed;

  return (
    <div className="page">
      <h1>登录状态</h1>

      <div className="card" style={{ maxWidth: 640 }}>
        <div className="card__header">
          <span style={{ fontSize: 20 }}>🔐</span>
          <span style={{ fontWeight: 600 }}>Linux.do 登录</span>
          {onlineReady ? (
            <span className="status-badge status-badge--running">在线有效</span>
          ) : s.logged_in ? (
            <span className="status-badge status-badge--unknown">本地有 Cookie（未确认在线）</span>
          ) : (
            <span className="status-badge status-badge--error">本地无登录 Cookie</span>
          )}
        </div>

        <div className="card__body">
          <div className="status-detail">
            <div className="status-detail__row">
              <span className="status-detail__label">本地 API Cookie</span>
              {s.cookie_sources.api ? (
                <span className="status-badge status-badge--running">有字段</span>
              ) : (
                <span className="status-badge status-badge--stopped">缺失</span>
              )}
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">浏览器 Cookie 文件</span>
              {s.cookie_sources.browser ? (
                <span className="status-badge status-badge--running">有字段</span>
              ) : (
                <span className="status-badge status-badge--stopped">缺失</span>
              )}
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">Worker Profile</span>
              {s.cookie_sources.worker_profile ? (
                <span className="status-badge status-badge--running">有登录字段</span>
              ) : (
                <span className="status-badge status-badge--stopped">无/未知</span>
              )}
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">CF Clearance（本地）</span>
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

          <p style={{ marginTop: 10, color: 'var(--color-text-muted)', fontSize: 13 }}>
            「本地有字段」不等于论坛仍认可。请点「在线验证」或「完整健康检查」。
          </p>

          <div style={{ display: 'flex', gap: 8, marginTop: 12, flexWrap: 'wrap' }}>
            <button className="btn btn--primary" onClick={handleVerify} disabled={verifyLoading}>
              {verifyLoading ? '验证中...' : '在线验证'}
            </button>
            <button className="btn btn--secondary" onClick={loadHealth} disabled={healthLoading}>
              {healthLoading ? '检查中...' : '完整健康检查'}
            </button>
            {canRefresh && (
              <button className="btn btn--secondary" onClick={handleRefresh} disabled={refreshLoading}>
                {refreshLoading ? '刷新中...' : '刷新 Cookie'}
              </button>
            )}
          </div>
        </div>
      </div>

      {health && (
        <div className="card" style={{ maxWidth: 640, marginTop: 16 }}>
          <div className="card__header">
            <span style={{ fontSize: 20 }}>🩺</span>
            <span style={{ fontWeight: 600 }}>SessionHealth</span>
          </div>
          <div className="card__body">
            <div className="status-detail">
              <div className="status-detail__row">
                <span className="status-detail__label">在线 CF</span>
                <Badge ok={health.online.cf_ready} okText="就绪" badText="未就绪" />
              </div>
              <div className="status-detail__row">
                <span className="status-detail__label">在线论坛登录</span>
                <Badge ok={health.online.forum_auth_ready} okText="有效" badText="失效" />
              </div>
              <div className="status-detail__row">
                <span className="status-detail__label">分类</span>
                <span>{health.online.category}</span>
              </div>
              <div className="status-detail__row">
                <span className="status-detail__label">详情</span>
                <span>{health.online.detail}</span>
              </div>
              <div className="status-detail__row">
                <span className="status-detail__label">Worker Socket</span>
                <Badge ok={health.worker.socket_ok} okText="可用" badText="不可用" />
              </div>
              <div className="status-detail__row">
                <span className="status-detail__label">Worker CF / Auth</span>
                <span>
                  CF {health.worker.profile_has_cf ? '有' : '无'} / Auth {health.worker.profile_has_auth ? '有' : '无'}
                </span>
              </div>
            </div>
          </div>
        </div>
      )}

      {verifyResult && (
        <div className="card" style={{ maxWidth: 640, marginTop: 16 }}>
          <div className="card__header">
            <span style={{ fontSize: 20 }}>{verifyResult.valid ? '✅' : '❌'}</span>
            <span style={{ fontWeight: 600 }}>验证结果</span>
          </div>
          <div className="card__body">
            <p>
              {verifyResult.valid
                ? (verifyResult.message || '在线会话有效')
                : (verifyResult.message || '在线会话无效')}
            </p>
            {verifyResult.valid && verifyResult.username && (
              <p style={{ marginTop: 8 }}>
                用户名: <strong>{verifyResult.username}</strong>
                {verifyResult.user_id && (
                  <span style={{ color: 'var(--color-text-muted)', marginLeft: 8 }}>ID: {verifyResult.user_id}</span>
                )}
              </p>
            )}
            {!verifyResult.valid && (
              <p style={{ marginTop: 8, color: 'var(--color-text-muted)', fontSize: 13 }}>
                说明：上方本地状态只表示 cookie 文件字段，不代表论坛在线会话有效。
              </p>
            )}
          </div>
        </div>
      )}

      {showRecovery && (
        <div className="card" style={{ maxWidth: 640, marginTop: 16 }}>
          <div className="card__header">
            <span style={{ fontSize: 20 }}>💡</span>
            <span style={{ fontWeight: 600 }}>{!s.logged_in ? '登录指引' : '恢复登录'}</span>
          </div>
          <div className="card__body">
            <p>
              {!s.logged_in
                ? '当前未检测到有效的登录 Cookie。请刷新 Cookie，或在服务器终端完成登录：'
                : '在线验证失败或健康检查显示论坛登录失效。请先刷新 Cookie；仍失败则重新登录以更新 API cookies：'}
            </p>
            {canRefresh && (
              <div style={{ marginTop: 12 }}>
                <button className="btn btn--secondary" onClick={handleRefresh} disabled={refreshLoading}>
                  {refreshLoading ? '刷新中...' : '刷新 Cookie'}
                </button>
              </div>
            )}
            <pre style={{ marginTop: 12, padding: '8px 12px', background: 'var(--color-bg-muted)', borderRadius: 4, fontSize: 13, overflowX: 'auto' }}>
              python3 bootstrap_login_profile.py
            </pre>
            <p style={{ marginTop: 8, color: 'var(--color-text-muted)' }}>
              登录成功后应写回 API cookies 文件；仅 VNC/Worker 页面登录可能不会自动同步。
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

function Badge({ ok, okText, badText }: { ok: boolean; okText: string; badText: string }) {
  return ok ? (
    <span className="status-badge status-badge--running">{okText}</span>
  ) : (
    <span className="status-badge status-badge--error">{badText}</span>
  );
}

function formatTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return '--';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}
