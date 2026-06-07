import { useState } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import { useFetch } from '../hooks/useFetch';
import { api, ApiRequestError } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import { useToast } from '../components/Toast';
import { ConfirmDialog } from '../components/ConfirmDialog';
import type { HitDetail } from '../types/hits';

function formatTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return '--';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

function safeExternalUrl(value: string): string | null {
  try {
    const url = new URL(value);
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : null;
  } catch {
    return null;
  }
}

export function HitDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const { user } = useAuth();
  const { showToast } = useToast();
  const canOperate = user ? isOperator(user.role) : false;

  const { data, loading, error, refetch } = useFetch<HitDetail>(
    () => api.get<HitDetail>(`/watch/hits/${id}`),
  );
  const detailUrl = data ? safeExternalUrl(data.url) : null;

  const [confirmAction, setConfirmAction] = useState<'feedback_good' | 'feedback_bad' | 'skip' | 'repush' | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  const handleFeedback = async (label: 'good' | 'bad') => {
    setActionLoading(true);
    try {
      await api.post(`/watch/hits/${id}/feedback`, { label });
      showToast('success', `反馈已提交：${label === 'good' ? '👍 好' : '👎 差'}`);
      setConfirmAction(null);
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '反馈提交失败');
      }
    } finally {
      setActionLoading(false);
    }
  };

  const handleAction = async (action: 'skip' | 'repush') => {
    setActionLoading(true);
    try {
      await api.post(`/watch/hits/${id}/${action}`);
      showToast('success', action === 'skip' ? '已跳过' : '已重新推送');
      setConfirmAction(null);
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '操作失败');
      }
    } finally {
      setActionLoading(false);
    }
  };

  const handleConfirmedAction = () => {
    if (confirmAction === 'feedback_good') {
      void handleFeedback('good');
    } else if (confirmAction === 'feedback_bad') {
      void handleFeedback('bad');
    } else if (confirmAction) {
      void handleAction(confirmAction);
    }
  };

  const confirmCopy = (() => {
    switch (confirmAction) {
      case 'feedback_good':
        return { title: '确认提交好评', message: '确定要将此命中标记为“好”吗？', label: '提交好评', danger: false };
      case 'feedback_bad':
        return { title: '确认提交差评', message: '确定要将此命中标记为“差”吗？', label: '提交差评', danger: true };
      case 'skip':
        return { title: '确认跳过', message: '跳过后此命中将不再被推送，确定吗？', label: '跳过', danger: true };
      case 'repush':
        return { title: '确认重新推送', message: '确定要重新推送此命中吗？', label: '重新推送', danger: false };
      default:
        return { title: '', message: '', label: '确认', danger: false };
    }
  })();

  return (
    <div className="page detail-page">
      <button
        className="btn-back"
        onClick={() => navigate({ pathname: '/hits', search: location.search })}
      >
        ← 返回列表
      </button>

      {loading ? (
        <div className="card-loading"><div className="loading-spinner" /></div>
      ) : error ? (
        <div className="error-alert">
          <p>{error}</p>
          <button className="btn-retry" onClick={refetch}>重试</button>
        </div>
      ) : !data ? (
        <p className="empty-state">暂无数据</p>
      ) : (
        <div className="detail-content">
          <h1>{data.title}</h1>

          <div className="detail-meta">
            <div className="detail-meta__row">
              <span className="detail-meta__label">链接</span>
              {detailUrl ? (
                <a
                  href={detailUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="detail-meta__link"
                >
                  {data.url}
                </a>
              ) : (
                <span className="error-text">链接协议不安全，已禁用：{data.url}</span>
              )}
            </div>
            <div className="detail-meta__row">
              <span className="detail-meta__label">来源</span>
              <span>{data.source_key}</span>
            </div>
            <div className="detail-meta__row">
              <span className="detail-meta__label">作者</span>
              <span>{data.author || '--'}</span>
            </div>
            <div className="detail-meta__row">
              <span className="detail-meta__label">分数</span>
              <span className="td-bold">{data.score}</span>
            </div>
            <div className="detail-meta__row">
              <span className="detail-meta__label">判定状态</span>
              <span className={`status-badge ${
                data.judge_status === 'approved' ? 'status-badge--running' :
                data.judge_status === 'rejected' ? 'status-badge--error' :
                'status-badge--unknown'
              }`}>
                {data.judge_status || '--'}
              </span>
            </div>
            <div className="detail-meta__row">
              <span className="detail-meta__label">反馈</span>
              <span>
                {data.feedback.length > 0
                  ? data.feedback.map((item) => `${item.user}: ${item.label}`).join('；')
                  : '--'}
              </span>
            </div>
            <div className="detail-meta__row">
              <span className="detail-meta__label">首次命中</span>
              <span>{formatTime(data.first_seen_at)}</span>
            </div>
            <div className="detail-meta__row">
              <span className="detail-meta__label">最近命中</span>
              <span>{formatTime(data.last_seen_at)}</span>
            </div>
          </div>

          {/* Matched rules */}
          <div className="detail-section">
            <h2>匹配规则</h2>
            <div className="badge-group">
              <span className="badge">{data.rule_name || data.rule_hash}</span>
            </div>
          </div>

          {/* Reasons */}
          <div className="detail-section">
            <h2>匹配原因</h2>
            {data.reasons.length === 0 ? (
              <p className="empty-state">无匹配原因</p>
            ) : (
              <ul className="reasons-list">
                {data.reasons.map((reason, idx) => (
                  <li key={idx}>{reason}</li>
                ))}
              </ul>
            )}
          </div>

          {/* Push history */}
          <div className="detail-section">
            <h2>推送历史</h2>
            {!data.push_history || data.push_history.length === 0 ? (
              <p className="empty-state">暂无推送记录</p>
            ) : (
              <div className="timeline">
                {data.push_history.map((entry, idx) => (
                  <div key={idx} className="timeline__item">
                    <div className="timeline__dot" />
                    <div className="timeline__content">
                      <span className="timeline__time">{formatTime(entry.timestamp ?? entry.pushed_at)}</span>
                      <span className="timeline__channel">{entry.channel}</span>
                      <span className={`status-badge ${
                        entry.status === 'delivered' || entry.status === 'success'
                          ? 'status-badge--running'
                          : 'status-badge--error'
                      }`}>
                        {entry.status}
                      </span>
                      {entry.error && <span className="error-text">{entry.error}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Operator actions */}
          {canOperate && (
            <div className="detail-section">
              <h2>操作</h2>
              <div className="btn-group">
                <button
                  className="btn btn--primary"
                  onClick={() => setConfirmAction('feedback_good')}
                  disabled={actionLoading}
                >
                  👍 好
                </button>
                <button
                  className="btn btn--warning"
                  onClick={() => setConfirmAction('feedback_bad')}
                  disabled={actionLoading}
                >
                  👎 差
                </button>
                <button
                  className="btn btn--secondary"
                  onClick={() => setConfirmAction('skip')}
                  disabled={actionLoading}
                >
                  跳过
                </button>
                <button
                  className="btn btn--secondary"
                  onClick={() => setConfirmAction('repush')}
                  disabled={actionLoading}
                >
                  重新推送
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      <ConfirmDialog
        open={confirmAction !== null}
        title={confirmCopy.title}
        message={confirmCopy.message}
        confirmLabel={confirmCopy.label}
        danger={confirmCopy.danger}
        loading={actionLoading}
        onConfirm={handleConfirmedAction}
        onCancel={() => setConfirmAction(null)}
      />
    </div>
  );
}
