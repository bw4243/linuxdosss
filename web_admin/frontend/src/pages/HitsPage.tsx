import { useNavigate } from 'react-router-dom';
import { useFetch } from '../hooks/useFetch';
import { api } from '../api/client';
import type { HitSummary } from '../types/hits';

function formatTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return '--';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

function JudgeStatusBadge({ status }: { status: string | null }) {
  if (!status) return <span className="td-muted">--</span>;
  const classMap: Record<string, string> = {
    approved: 'status-badge--running',
    rejected: 'status-badge--error',
    pending: 'status-badge--unknown',
    skipped: 'status-badge--stopped',
  };
  return (
    <span className={`status-badge ${classMap[status] || 'status-badge--unknown'}`}>
      {status}
    </span>
  );
}

export function HitsPage() {
  const navigate = useNavigate();
  const { data, loading, error, refetch } = useFetch<HitSummary[]>(
    () => api.get<HitSummary[]>('/watch/hits?limit=50'),
  );

  return (
    <div className="page">
      <h1>命中记录</h1>

      {loading ? (
        <div className="card-loading"><div className="loading-spinner" /></div>
      ) : error ? (
        <div className="error-alert">
          <p>{error}</p>
          <button className="btn-retry" onClick={refetch}>重试</button>
        </div>
      ) : !data || data.length === 0 ? (
        <p className="empty-state">暂无数据</p>
      ) : (
        <div className="table-wrapper">
          <table className="data-table data-table--clickable">
            <thead>
              <tr>
                <th>标题</th>
                <th>来源</th>
                <th>匹配规则</th>
                <th>分数</th>
                <th>判定状态</th>
                <th>时间</th>
              </tr>
            </thead>
            <tbody>
              {data.map((hit) => (
                <tr key={hit.id} onClick={() => navigate(`/hits/${hit.id}`)} className="tr-clickable">
                  <td className="td-bold td-title">{hit.title}</td>
                  <td>{hit.source}</td>
                  <td>
                    <div className="badge-group">
                      {hit.matched_rules.map((rule) => (
                        <span key={rule} className="badge">{rule}</span>
                      ))}
                    </div>
                  </td>
                  <td>{hit.score}</td>
                  <td><JudgeStatusBadge status={hit.judge_status} /></td>
                  <td className="td-nowrap">{formatTime(hit.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
