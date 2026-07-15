import { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { Pagination } from '../components/Pagination';
import { useToast } from '../components/Toast';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useSSE } from '../hooks/useSSE';
import { usePolling } from '../hooks/usePolling';
import type { InAppMessage, MessagesListResponse } from '../types/messages';

const PAGE_SIZE_OPTIONS = [20, 50, 100];
const DEFAULT_LIMIT = 50;

export function MessagesPage() {
  const [messages, setMessages] = useState<InAppMessage[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [limit, setLimit] = useState(DEFAULT_LIMIT);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const [actionLoading, setActionLoading] = useState(false);
  const { showToast } = useToast();
  const navigate = useNavigate();
  const requestIdRef = useRef(0);
  const showToastRef = useRef(showToast);
  const knownMessageIdsRef = useRef<Set<number>>(new Set());
  showToastRef.current = showToast;

  const buildQuery = useCallback((currentOffset: number, currentLimit: number, onlyUnread: boolean) => {
    const params = new URLSearchParams();
    if (onlyUnread) params.set('unread_only', 'true');
    params.set('limit', String(currentLimit));
    params.set('offset', String(currentOffset));
    return params.toString();
  }, []);

  const fetchMessages = useCallback(async (
    currentOffset: number,
    currentLimit: number,
    onlyUnread: boolean,
  ) => {
    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    setLoading(true);
    setError(null);
    try {
      const data = await api.get<MessagesListResponse>(
        `/me/messages?${buildQuery(currentOffset, currentLimit, onlyUnread)}`,
      );
      if (requestId !== requestIdRef.current) return;

      const safeLimit = data.limit > 0 ? data.limit : currentLimit;
      if (data.total === 0 && currentOffset !== 0) {
        setOffset(0);
        return;
      }
      if (data.total > 0 && data.offset >= data.total) {
        const lastPageOffset = Math.floor((data.total - 1) / safeLimit) * safeLimit;
        if (lastPageOffset !== currentOffset) {
          setOffset(lastPageOffset);
          return;
        }
      }
      setMessages(data.items);
      knownMessageIdsRef.current = new Set(data.items.map((item) => item.id));
      setTotal(data.total);
      setLimit(safeLimit);
      setOffset(data.offset);
    } catch (err) {
      if (requestId !== requestIdRef.current) return;
      const message = err instanceof Error ? err.message : '加载消息失败';
      setError(message);
      showToastRef.current('error', message);
    } finally {
      if (requestId === requestIdRef.current) {
        setLoading(false);
      }
    }
  }, [buildQuery]);

  useEffect(() => {
    void fetchMessages(offset, limit, unreadOnly);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- key on page/filter state only
  }, [offset, limit, unreadOnly]);

  // SSE for real-time updates (prepend only on first page; do not force page reset).
  // New messages are always unread, so unread_only filter still receives them.
  const handleSSEMessage = useCallback((data: unknown) => {
    const msg = data as InAppMessage;
    if (knownMessageIdsRef.current.has(msg.id)) return;
    knownMessageIdsRef.current.add(msg.id);
    // An SSE event is fresher than any in-flight list response.  Invalidate
    // it before changing local state so a late polling/initial response cannot
    // erase the new message or overwrite the updated total.
    requestIdRef.current += 1;
    setLoading(false);
    setError(null);
    if (offset !== 0) {
      setTotal((prev) => prev + 1);
      return;
    }
    setMessages((prev) => {
      if (prev.some((item) => item.id === msg.id)) return prev;
      const next = [
        {
          ...msg,
          is_read: false,
          read_at: null,
          created_at: msg.created_at || new Date().toISOString(),
        },
        ...prev,
      ];
      return next.slice(0, limit);
    });
    setTotal((prev) => prev + 1);
  }, [limit, offset]);

  const { connected } = useSSE('/me/messages/stream', {
    onMessage: handleSSEMessage,
  });

  const previousConnectedRef = useRef(connected);
  useEffect(() => {
    // Do not duplicate the mount request, but recover immediately when an
    // established SSE connection drops instead of waiting a full poll period.
    if (previousConnectedRef.current && !connected) {
      void fetchMessages(offset, limit, unreadOnly);
    }
    previousConnectedRef.current = connected;
  }, [connected, fetchMessages, limit, offset, unreadOnly]);

  // Fallback polling when SSE is not connected
  usePolling(
    () => fetchMessages(offset, limit, unreadOnly),
    30000,
    // The page-state effect owns the immediate request and stale-response
    // guard; polling only asks that same owner to refresh later.
    { enabled: !connected, immediate: false },
  );

  const clampOffsetForTotal = (nextTotal: number, currentOffset: number, currentLimit: number) => {
    if (nextTotal <= 0) return 0;
    const safeLimit = Math.max(1, currentLimit);
    if (currentOffset < nextTotal) return currentOffset;
    return Math.floor((nextTotal - 1) / safeLimit) * safeLimit;
  };

  const handleMarkRead = async (id: number) => {
    try {
      await api.post(`/me/messages/${id}/read`);
      if (unreadOnly) {
        const nextTotal = Math.max(0, total - 1);
        const nextOffset = clampOffsetForTotal(nextTotal, offset, limit);
        setTotal(nextTotal);
        if (nextOffset !== offset) {
          setOffset(nextOffset);
        } else {
          // Refill the removed row even when this page still has other rows.
          void fetchMessages(nextOffset, limit, true);
        }
        return;
      }
      setMessages((prev) =>
        prev.map((m) => (m.id === id ? { ...m, is_read: true, read_at: new Date().toISOString() } : m))
      );
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : '操作失败');
    }
  };

  const handleMarkAllRead = async () => {
    setActionLoading(true);
    try {
      await api.post('/me/messages/read-all');
      if (unreadOnly) {
        // Server is canonical: an SSE message can arrive while this mutation
        // is in flight, so re-query rather than assuming the result is empty.
        if (offset !== 0) {
          setOffset(0);
        } else {
          void fetchMessages(0, limit, true);
        }
      } else {
        setMessages((prev) =>
          prev.map((m) => ({ ...m, is_read: true, read_at: m.read_at || new Date().toISOString() }))
        );
      }
      showToast('success', '已全部标记为已读');
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : '操作失败');
    } finally {
      setActionLoading(false);
    }
  };

  const handleDelete = async () => {
    if (deleteTarget === null) return;
    setActionLoading(true);
    try {
      await api.delete(`/me/messages/${deleteTarget}`);
      const nextTotal = Math.max(0, total - 1);
      const nextOffset = clampOffsetForTotal(nextTotal, offset, limit);
      setTotal(nextTotal);
      if (nextOffset !== offset) {
        setOffset(nextOffset);
      } else {
        // Refill a partially emptied page and reconcile any concurrent SSE.
        void fetchMessages(nextOffset, limit, unreadOnly);
      }
      showToast('success', '消息已删除');
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : '删除失败');
    } finally {
      setActionLoading(false);
      setDeleteTarget(null);
    }
  };

  const handleMessageClick = (msg: InAppMessage) => {
    if (!msg.is_read) {
      void handleMarkRead(msg.id);
    }
    if (msg.link) {
      navigate(msg.link);
    }
  };

  const handleUnreadFilterChange = (checked: boolean) => {
    knownMessageIdsRef.current.clear();
    setUnreadOnly(checked);
    setOffset(0);
  };

  const handlePageChange = (newOffset: number) => {
    if (newOffset !== offset) {
      knownMessageIdsRef.current.clear();
      setOffset(newOffset);
    }
  };

  const handleLimitChange = (newLimit: number) => {
    if (newLimit === limit) return;
    knownMessageIdsRef.current.clear();
    setLimit(newLimit);
    setOffset(0);
  };

  const categoryLabel = (cat: string) => {
    switch (cat) {
      case 'hit': return '命中';
      case 'system': return '系统';
      case 'info': return '通知';
      default: return cat;
    }
  };

  const categoryClass = (cat: string) => {
    switch (cat) {
      case 'hit': return 'badge--hit';
      case 'system': return 'badge--system';
      case 'info': return 'badge--info';
      default: return '';
    }
  };

  const formatTime = (iso: string) => {
    try {
      const d = new Date(iso);
      const now = new Date();
      const diffMs = now.getTime() - d.getTime();
      const diffMin = Math.floor(diffMs / 60000);
      if (diffMin < 1) return '刚刚';
      if (diffMin < 60) return `${diffMin} 分钟前`;
      const diffHr = Math.floor(diffMin / 60);
      if (diffHr < 24) return `${diffHr} 小时前`;
      const diffDay = Math.floor(diffHr / 24);
      if (diffDay < 7) return `${diffDay} 天前`;
      return d.toLocaleDateString('zh-CN');
    } catch {
      return iso;
    }
  };

  return (
    <div className="messages-page">
      <div className="messages-page__header">
        <h1>消息中心</h1>
        <div className="messages-page__actions">
          <label className="messages-page__filter">
            <input
              type="checkbox"
              checked={unreadOnly}
              onChange={(e) => handleUnreadFilterChange(e.target.checked)}
            />
            仅显示未读
          </label>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={() => void handleMarkAllRead()}
            disabled={actionLoading}
          >
            全部已读
          </button>
          <span className={`messages-page__sse-status ${connected ? 'messages-page__sse-status--connected' : ''}`}>
            {connected ? '● 实时连接' : '○ 轮询模式'}
          </span>
        </div>
      </div>

      {loading ? (
        <div className="list-state list-state--loading messages-page__loading">加载中...</div>
      ) : error ? (
        <div className="list-state list-state--error error-alert">
          <p>{error}</p>
          <button
            type="button"
            className="btn-retry"
            onClick={() => {
              void fetchMessages(offset, limit, unreadOnly);
            }}
          >
            重试
          </button>
        </div>
      ) : messages.length === 0 ? (
        <div className="list-state list-state--empty messages-page__empty">暂无消息</div>
      ) : (
        <>
          <ul className="messages-list" role="list">
            {messages.map((msg) => (
              <li
                key={msg.id}
                className={`messages-list__item ${!msg.is_read ? 'messages-list__item--unread' : ''}`}
              >
                <div
                  className="messages-list__content"
                  onClick={() => handleMessageClick(msg)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => { if (e.key === 'Enter') handleMessageClick(msg); }}
                >
                  <div className="messages-list__top">
                    <span className={`messages-list__badge ${categoryClass(msg.category)}`}>
                      {categoryLabel(msg.category)}
                    </span>
                    <span className="messages-list__title">{msg.title}</span>
                    <span className="messages-list__time">{formatTime(msg.created_at)}</span>
                  </div>
                  <div className="messages-list__body">{msg.body}</div>
                </div>
                <div className="messages-list__actions">
                  {!msg.is_read && (
                    <button
                      type="button"
                      className="btn btn--small btn--secondary"
                      onClick={(e) => { e.stopPropagation(); void handleMarkRead(msg.id); }}
                      title="标记已读"
                    >
                      ✓
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn btn--small btn--danger"
                    onClick={(e) => { e.stopPropagation(); setDeleteTarget(msg.id); }}
                    title="删除"
                  >
                    ✕
                  </button>
                </div>
              </li>
            ))}
          </ul>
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

      <ConfirmDialog
        open={deleteTarget !== null}
        title="删除消息"
        message="确定要删除这条消息吗？"
        danger
        loading={actionLoading}
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
