import { useState, useEffect, useCallback, useRef } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { Pagination } from '../components/Pagination';
import type { PaginatedHits } from '../types/hits';

const PAGE_SIZE = 50;

function parseOffsetParam(value: string | null): number {
  if (!value) return 0;
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed) || parsed < 0) return 0;
  return Math.floor(parsed / PAGE_SIZE) * PAGE_SIZE;
}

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
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const offset = parseOffsetParam(searchParams.get('offset'));
  const [data, setData] = useState<PaginatedHits | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const requestIdRef = useRef(0);

  const updateOffset = useCallback((newOffset: number, replace = false) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (newOffset <= 0) {
        next.delete('offset');
      } else {
        next.set('offset', String(newOffset));
      }
      return next;
    }, { replace });
  }, [setSearchParams]);

  const fetchHits = useCallback(async (currentOffset: number) => {
    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    setLoading(true);
    setError(null);
    try {
      const result = await api.get<PaginatedHits>(
        `/watch/hits?limit=${PAGE_SIZE}&offset=${currentOffset}`,
      );
      if (requestId !== requestIdRef.current) return;
      const safeLimit = result.limit > 0 ? result.limit : PAGE_SIZE;
      if (result.total > 0 && result.offset >= result.total) {
        const lastPageOffset = Math.floor((result.total - 1) / safeLimit) * safeLimit;
        if (lastPageOffset !== currentOffset) {
          updateOffset(lastPageOffset, true);
          return;
        }
      }
      setData({ ...result, limit: safeLimit });
    } catch (err) {
      if (requestId !== requestIdRef.current) return;
      setError(err instanceof Error ? err.message : '请求失败');
    } finally {
      if (requestId === requestIdRef.current) {
        setLoading(false);
      }
    }
  }, [updateOffset]);

  useEffect(() => {
    const rawOffset = searchParams.get('offset');
    const normalizedOffset = parseOffsetParam(rawOffset);
    const canonicalOffset = normalizedOffset > 0 ? String(normalizedOffset) : null;
    if (rawOffset !== canonicalOffset) {
      updateOffset(normalizedOffset, true);
    }
  }, [searchParams, updateOffset]);

  useEffect(() => {
    void fetchHits(offset);
  }, [offset, fetchHits]);

  function handlePageChange(newOffset: number) {
    if (newOffset !== offset) {
      updateOffset(newOffset);
    }
  }

  return (
    <div className="page">
      <h1>命中记录</h1>

      {loading ? (
        <div className="card-loading"><div className="loading-spinner" /></div>
      ) : error ? (
        <div className="error-alert">
          <p>{error}</p>
          <button className="btn-retry" onClick={() => fetchHits(offset)}>重试</button>
        </div>
      ) : !data || data.total === 0 ? (
        <p className="empty-state">暂无数据</p>
      ) : (
        <>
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
                {data.items.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="empty-state">
                      当前页暂无数据
                    </td>
                  </tr>
                ) : (
                  data.items.map((hit) => (
                    <tr
                      key={hit.id}
                      onClick={() => navigate({
                        pathname: `/hits/${hit.id}`,
                        search: location.search,
                      })}
                      className="tr-clickable"
                    >
                      <td className="td-bold td-title">{hit.title}</td>
                      <td>{hit.source_key}</td>
                      <td>
                        <div className="badge-group">
                          <span className="badge">{hit.rule_name || '--'}</span>
                        </div>
                      </td>
                      <td>{hit.score}</td>
                      <td><JudgeStatusBadge status={hit.judge_status} /></td>
                      <td className="td-nowrap">{formatTime(hit.last_seen_at)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <Pagination
            total={data.total}
            offset={data.offset}
            limit={data.limit}
            onChange={handlePageChange}
          />
        </>
      )}
    </div>
  );
}
