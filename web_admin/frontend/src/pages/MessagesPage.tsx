import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { useToast } from '../components/Toast';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useSSE } from '../hooks/useSSE';
import { usePolling } from '../hooks/usePolling';
import type { InAppMessage } from '../types/messages';

export function MessagesPage() {
  const [messages, setMessages] = useState<InAppMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const [actionLoading, setActionLoading] = useState(false);
  const { showToast } = useToast();
  const navigate = useNavigate();

  const fetchMessages = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (unreadOnly) params.set('unread_only', 'true');
      const data = await api.get<InAppMessage[]>(`/me/messages?${params}`);
      setMessages(data);
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : '加载消息失败');
    } finally {
      setLoading(false);
    }
  }, [unreadOnly, showToast]);

  useEffect(() => {
    setLoading(true);
    fetchMessages();
  }, [fetchMessages]);

  // SSE for real-time updates
  const handleSSEMessage = useCallback((data: unknown) => {
    const msg = data as InAppMessage;
    setMessages((prev) => [{ ...msg, is_read: false, read_at: null, created_at: new Date().toISOString() }, ...prev]);
    showToast('info', msg.title || '新消息');

    // Browser notification
    if (Notification.permission === 'granted') {
      try {
        new Notification(msg.title || '新消息', { body: msg.body || '' });
      } catch {
        // Notification API not available
      }
    }
  }, [showToast]);

  const { connected } = useSSE('/me/messages/stream', {
    onMessage: handleSSEMessage,
  });

  // Fallback polling when SSE is not connected
  usePolling(
    () => api.get<InAppMessage[]>(`/me/messages?${unreadOnly ? 'unread_only=true' : ''}`).then((data) => {
      setMessages(data);
      return data;
    }),
    30000,
    { enabled: !connected },
  );

  // Request notification permission on first visit
  useEffect(() => {
    if ('Notification' in window && Notification.permission === 'default') {
      Notification.requestPermission();
    }
  }, []);

  const handleMarkRead = async (id: number) => {
    try {
      await api.post(`/me/messages/${id}/read`);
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
      setMessages((prev) =>
        prev.map((m) => ({ ...m, is_read: true, read_at: m.read_at || new Date().toISOString() }))
      );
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
      setMessages((prev) => prev.filter((m) => m.id !== deleteTarget));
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
      handleMarkRead(msg.id);
    }
    if (msg.link) {
      navigate(msg.link);
    }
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
              onChange={(e) => setUnreadOnly(e.target.checked)}
            />
            仅显示未读
          </label>
          <button
            className="btn btn--secondary"
            onClick={handleMarkAllRead}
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
        <div className="messages-page__loading">加载中...</div>
      ) : messages.length === 0 ? (
        <div className="messages-page__empty">暂无消息</div>
      ) : (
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
                    className="btn btn--small btn--secondary"
                    onClick={(e) => { e.stopPropagation(); handleMarkRead(msg.id); }}
                    title="标记已读"
                  >
                    ✓
                  </button>
                )}
                <button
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
