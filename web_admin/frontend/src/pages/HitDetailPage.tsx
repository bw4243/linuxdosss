import { useParams, useNavigate } from 'react-router-dom';
import { useFetch } from '../hooks/useFetch';
import { api } from '../api/client';
import type { HitDetail } from '../types/hits';

function formatTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return '--';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

export function HitDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const { data, loading, error, refetch } = useFetch<HitDetail>(
    () => api.get<HitDetail>(`/watch/hits/${id}`),
  );

  return (
    <div className="page detail-page">
      <button className="btn-back" onClick={() => navigate('/hits')}>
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
              <a
                href={data.url}
                target="_blank"
                rel="noopener noreferrer"
                className="detail-meta__link"
              >
                {data.url}
              </a>
            </div>
            <div className="detail-meta__row">
              <span className="detail-meta__label">来源</span>
              <span>{data.source}</span>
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
              <span>{data.feedback || '--'}</span>
            </div>
            <div className="detail-meta__row">
              <span className="detail-meta__label">创建时间</span>
              <span>{formatTime(data.created_at)}</span>
            </div>
          </div>

          {/* Matched rules */}
          <div className="detail-section">
            <h2>匹配规则</h2>
            <div className="badge-group">
              {data.matched_rules.map((rule) => (
                <span key={rule} className="badge">{rule}</span>
              ))}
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
                      <span className="timeline__time">{formatTime(entry.pushed_at)}</span>
                      <span className="timeline__channel">{entry.channel}</span>
                      <span className={`status-badge ${
                        entry.status === 'success' ? 'status-badge--running' : 'status-badge--error'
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
        </div>
      )}
    </div>
  );
}
