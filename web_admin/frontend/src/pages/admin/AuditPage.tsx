import { useState, useCallback } from 'react';
import { api, ApiRequestError } from '../../api/client';
import { useToast } from '../../components/Toast';
import type { AuditEntry, AuditLogResponse } from '../../types/admin';

export function AuditPage() {
  const { showToast } = useToast();

  // Filters
  const [user, setUser] = useState('');
  const [action, setAction] = useState('');
  const [targetKind, setTargetKind] = useState('');
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');
  const [limit, setLimit] = useState('50');

  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);

  const handleSearch = useCallback(async () => {
    setLoading(true);
    setSearched(true);
    try {
      const params = new URLSearchParams();
      if (user) params.set('user', user);
      if (action) params.set('action', action);
      if (targetKind) params.set('target_kind', targetKind);
      if (since) params.set('since', since);
      if (until) params.set('until', until);
      if (limit) params.set('limit', limit);

      const data = await api.get<AuditLogResponse>(`/admin/audit-log?${params.toString()}`);
      setEntries(data.entries);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '查询失败');
      }
      setEntries([]);
    } finally {
      setLoading(false);
    }
  }, [user, action, targetKind, since, until, limit, showToast]);

  return (
    <div className="page">
      <div className="page-header">
        <h1>审计日志</h1>
      </div>

      {/* Filter Bar */}
      <div className="section">
        <div className="filter-bar">
          <div className="form-group">
            <label className="form-label">用户</label>
            <input
              type="text"
              className="form-input form-input--small"
              value={user}
              onChange={(e) => setUser(e.target.value)}
              placeholder="用户名"
            />
          </div>
          <div className="form-group">
            <label className="form-label">操作</label>
            <input
              type="text"
              className="form-input form-input--small"
              value={action}
              onChange={(e) => setAction(e.target.value)}
              placeholder="action"
            />
          </div>
          <div className="form-group">
            <label className="form-label">目标类型</label>
            <input
              type="text"
              className="form-input form-input--small"
              value={targetKind}
              onChange={(e) => setTargetKind(e.target.value)}
              placeholder="target_kind"
            />
          </div>
          <div className="form-group">
            <label className="form-label">开始时间</label>
            <input
              type="datetime-local"
              className="form-input form-input--small"
              value={since}
              onChange={(e) => setSince(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label className="form-label">结束时间</label>
            <input
              type="datetime-local"
              className="form-input form-input--small"
              value={until}
              onChange={(e) => setUntil(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label className="form-label">条数</label>
            <input
              type="number"
              className="form-input form-input--small"
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
              min={1}
              max={500}
              style={{ width: '80px' }}
            />
          </div>
          <div className="form-group" style={{ alignSelf: 'flex-end' }}>
            <button className="btn btn--primary" onClick={handleSearch} disabled={loading}>
              {loading ? '查询中...' : '查询'}
            </button>
          </div>
        </div>
      </div>

      {/* Results */}
      <div className="section">
        {loading ? (
          <div className="card-loading"><div className="loading-spinner" /></div>
        ) : !searched ? (
          <div className="empty-state">请设置筛选条件后点击查询</div>
        ) : entries.length === 0 ? (
          <div className="empty-state">无匹配记录</div>
        ) : (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>用户</th>
                  <th>操作</th>
                  <th>目标</th>
                  <th>状态码</th>
                  <th>Request ID</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => (
                  <tr key={entry.id}>
                    <td className="td-nowrap">{new Date(entry.timestamp).toLocaleString('zh-CN')}</td>
                    <td>{entry.user || '--'}</td>
                    <td>{entry.action || `${entry.method} ${entry.path}`}</td>
                    <td className="td-muted">{entry.target_kind || '--'}/{entry.target_id || '--'}</td>
                    <td>
                      <span className={`status-badge ${entry.status_code < 400 ? 'status-badge--running' : 'status-badge--error'}`}>
                        {entry.status_code}
                      </span>
                    </td>
                    <td className="td-muted td-nowrap">{entry.request_id || '--'}</td>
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
