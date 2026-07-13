import { useState, useCallback, useEffect, useRef } from 'react';
import { api, ApiRequestError } from '../../api/client';
import { Pagination } from '../../components/Pagination';
import { useToast } from '../../components/Toast';
import type { AuditEntry, AuditLogResponse } from '../../types/admin';

const PAGE_SIZE_OPTIONS = [20, 50, 100];
const DEFAULT_LIMIT = 50;

type AuditFilters = {
  user: string;
  action: string;
  targetKind: string;
  since: string;
  until: string;
};

export function AuditPage() {
  const { showToast } = useToast();
  const showToastRef = useRef(showToast);
  showToastRef.current = showToast;

  // Filters
  const [user, setUser] = useState('');
  const [action, setAction] = useState('');
  const [targetKind, setTargetKind] = useState('');
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');

  const [offset, setOffset] = useState(0);
  const [limit, setLimit] = useState(DEFAULT_LIMIT);
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestIdRef = useRef(0);
  // Snapshot of filters used for the active result set (search click / paging).
  const activeFiltersRef = useRef<AuditFilters>({
    user: '',
    action: '',
    targetKind: '',
    since: '',
    until: '',
  });
  const pagingEnabledRef = useRef(false);

  const fetchAudit = useCallback(async (
    currentOffset: number,
    currentLimit: number,
    filters: AuditFilters,
  ) => {
    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    setLoading(true);
    setSearched(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (filters.user) params.set('user', filters.user);
      if (filters.action) params.set('action', filters.action);
      if (filters.targetKind) params.set('target_kind', filters.targetKind);
      if (filters.since) params.set('since', filters.since);
      if (filters.until) params.set('until', filters.until);
      params.set('limit', String(currentLimit));
      params.set('offset', String(currentOffset));

      const data = await api.get<AuditLogResponse>(`/admin/audit-log?${params.toString()}`);
      if (requestId !== requestIdRef.current) return;

      const safeLimit = data.limit > 0 ? data.limit : currentLimit;
      if (data.total > 0 && data.offset >= data.total) {
        const lastPageOffset = Math.floor((data.total - 1) / safeLimit) * safeLimit;
        if (lastPageOffset !== currentOffset) {
          setOffset(lastPageOffset);
          return;
        }
      }

      setEntries(data.entries);
      setTotal(data.total);
      setLimit(safeLimit);
      setOffset(data.offset);
    } catch (err) {
      if (requestId !== requestIdRef.current) return;
      if (err instanceof ApiRequestError) {
        setError(err.message);
        showToastRef.current('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        setError('查询失败');
        showToastRef.current('error', '查询失败');
      }
      setEntries([]);
      setTotal(0);
    } finally {
      if (requestId === requestIdRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    if (!pagingEnabledRef.current) return;
    void fetchAudit(offset, limit, activeFiltersRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- page only; filters snapshotted on search
  }, [offset, limit]);

  const handleSearch = () => {
    const filters = { user, action, targetKind, since, until };
    activeFiltersRef.current = filters;
    pagingEnabledRef.current = true;
    if (offset !== 0) {
      setOffset(0);
      return;
    }
    void fetchAudit(0, limit, filters);
  };

  const handlePageChange = (newOffset: number) => {
    if (newOffset !== offset) {
      setOffset(newOffset);
    }
  };

  const handleLimitChange = (newLimit: number) => {
    if (newLimit === limit) return;
    setLimit(newLimit);
    setOffset(0);
  };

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
          <div className="form-group" style={{ alignSelf: 'flex-end' }}>
            <button type="button" className="btn btn--primary" onClick={handleSearch} disabled={loading}>
              {loading ? '查询中...' : '查询'}
            </button>
          </div>
        </div>
      </div>

      {/* Results */}
      <div className="section">
        {loading ? (
          <div className="list-state list-state--loading">
            <div className="loading-spinner" />
          </div>
        ) : error ? (
          <div className="list-state list-state--error error-alert">
            <p>{error}</p>
            <button
              type="button"
              className="btn-retry"
              onClick={() => fetchAudit(offset, limit, activeFiltersRef.current)}
            >
              重试
            </button>
          </div>
        ) : !searched ? (
          <div className="list-state list-state--empty empty-state">请设置筛选条件后点击查询</div>
        ) : entries.length === 0 ? (
          <div className="list-state list-state--empty empty-state">无匹配记录</div>
        ) : (
          <>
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
            <Pagination
              total={total}
              offset={offset}
              limit={limit}
              onChange={handlePageChange}
              pageSizeOptions={PAGE_SIZE_OPTIONS}
              onLimitChange={handleLimitChange}
            />
          </>
        )}
      </div>
    </div>
  );
}
