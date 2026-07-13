import { useState, useEffect, useCallback, useRef } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { Pagination } from '../components/Pagination';
import type { PaginatedHits } from '../types/hits';

const PAGE_SIZE_OPTIONS = [20, 50, 100];
const DEFAULT_PAGE_SIZE = 50;

function parseLimitParam(value: string | null): number {
  if (!value) return DEFAULT_PAGE_SIZE;
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed) || !PAGE_SIZE_OPTIONS.includes(parsed)) {
    return DEFAULT_PAGE_SIZE;
  }
  return parsed;
}

function parseOffsetParam(value: string | null, limit: number): number {
  if (!value) return 0;
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed) || parsed < 0) return 0;
  const safeLimit = Math.max(1, limit);
  return Math.floor(parsed / safeLimit) * safeLimit;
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
  const limit = parseLimitParam(searchParams.get('limit'));
  const offset = parseOffsetParam(searchParams.get('offset'), limit);
  const [data, setData] = useState<PaginatedHits | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const requestIdRef = useRef(0);

  const updateParams = useCallback((nextOffset: number, nextLimit: number, replace = false) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (nextOffset <= 0) {
        next.delete('offset');
      } else {
        next.set('offset', String(nextOffset));
      }
      if (nextLimit === DEFAULT_PAGE_SIZE) {
        next.delete('limit');
      } else {
        next.set('limit', String(nextLimit));
      }
      // Avoid redundant history updates that can re-trigger effects.
      if (next.toString() === prev.toString()) {
        return prev;
      }
      return next;
    }, { replace });
  }, [setSearchParams]);

  const fetchHits = useCallback(async (currentOffset: number, currentLimit: number) => {
    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    setLoading(true);
    setError(null);
    try {
      const result = await api.get<PaginatedHits>(
        `/watch/hits?limit=${currentLimit}&offset=${currentOffset}`,
      );
      if (requestId !== requestIdRef.current) return;
      const safeLimit = result.limit > 0 ? result.limit : currentLimit;
      if (result.total > 0 && result.offset >= result.total) {
        const lastPageOffset = Math.floor((result.total - 1) / safeLimit) * safeLimit;
        if (lastPageOffset !== currentOffset) {
          updateParams(lastPageOffset, safeLimit, true);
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
  }, [updateParams]);

  // Normalize invalid deep-link params once when search string changes.
  useEffect(() => {
    const rawOffset = searchParams.get('offset');
    const rawLimit = searchParams.get('limit');
    const normalizedLimit = parseLimitParam(rawLimit);
    const normalizedOffset = parseOffsetParam(rawOffset, normalizedLimit);
    const canonicalOffset = normalizedOffset > 0 ? String(normalizedOffset) : null;
    const canonicalLimit = normalizedLimit === DEFAULT_PAGE_SIZE ? null : String(normalizedLimit);
    if (rawOffset !== canonicalOffset || rawLimit !== canonicalLimit) {
      updateParams(normalizedOffset, normalizedLimit, true);
    }
  }, [searchParams, updateParams]);

  // Fetch only when page coordinates change (not when callback identity churns).
  useEffect(() => {
    void fetchHits(offset, limit);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- intentional: key on offset/limit only
  }, [offset, limit]);

  function handlePageChange(newOffset: number) {
    if (newOffset !== offset) {
      updateParams(newOffset, limit);
    }
  }

  function handleLimitChange(newLimit: number) {
    if (newLimit !== limit) {
      updateParams(0, newLimit);
    }
  }

  return (
    <div className="page">
      <h1>命中记录</h1>

      {loading ? (
        <div className="list-state list-state--loading">
          <div className="loading-spinner" />
        </div>
      ) : error ? (
        <div className="list-state list-state--error error-alert">
          <p>{error}</p>
          <button type="button" className="btn-retry" onClick={() => fetchHits(offset, limit)}>
            重试
          </button>
        </div>
      ) : !data || data.total === 0 ? (
        <p className="list-state list-state--empty empty-state">暂无数据</p>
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
                    <td colSpan={6} className="list-state list-state--empty empty-state">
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
            pageSizeOptions={PAGE_SIZE_OPTIONS}
            onLimitChange={handleLimitChange}
          />
        </>
      )}
    </div>
  );
}
