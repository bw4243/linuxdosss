import { NavLink } from 'react-router-dom';
import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthProvider';
import { hasMinRole } from '../auth/roles';
import { navItems } from './navigation';
import { usePolling } from '../hooks/usePolling';
import { useSSE } from '../hooks/useSSE';
import { api } from '../api/client';
import { useToast } from '../components/Toast';
import type { InAppMessage, UnreadCountResponse } from '../types/messages';

interface SidebarProps {
  collapsed: boolean;
  onToggle: () => void;
}

export function Sidebar({ collapsed, onToggle }: SidebarProps) {
  const { user, logout } = useAuth();
  const { showToast } = useToast();
  const [unreadCount, setUnreadCount] = useState(0);

  const { data: unreadData } = usePolling<UnreadCountResponse>(
    () => api.get<UnreadCountResponse>('/me/messages/unread-count'),
    30000,
    { enabled: !!user },
  );

  useEffect(() => {
    if (unreadData) {
      setUnreadCount(unreadData.count);
    }
  }, [unreadData]);

  const handleSSEMessage = useCallback((data: unknown) => {
    const msg = data as InAppMessage;
    setUnreadCount((count) => count + 1);
    showToast('info', msg.title || '新消息');

    if ('Notification' in window && Notification.permission === 'granted') {
      try {
        new Notification(msg.title || '新消息', { body: msg.body || '' });
      } catch {
        // Notification API may be blocked by browser policy.
      }
    }
  }, [showToast]);

  useSSE('/me/messages/stream', {
    enabled: !!user,
    onMessage: handleSSEMessage,
  });

  useEffect(() => {
    if ('Notification' in window && Notification.permission === 'default') {
      Notification.requestPermission().catch(() => {
        // Permission prompts can be denied or blocked; in-app toast still works.
      });
    }
  }, []);

  if (!user) return null;

  const visibleItems = navItems.filter((item) => hasMinRole(user.role, item.minRole));

  return (
    <aside className={`sidebar ${collapsed ? 'sidebar--collapsed' : ''}`} data-testid="sidebar">
      <div className="sidebar__header">
        <button
          className="sidebar__toggle"
          onClick={onToggle}
          aria-label={collapsed ? '展开侧边栏' : '收起侧边栏'}
        >
          {collapsed ? '☰' : '✕'}
        </button>
        {!collapsed && <span className="sidebar__brand">Web Admin</span>}
      </div>

      <nav className="sidebar__nav" aria-label="主导航">
        <ul>
          {visibleItems.map((item) => (
            <li key={item.key}>
              <NavLink
                to={item.path}
                className={({ isActive }) =>
                  `sidebar__link ${isActive ? 'sidebar__link--active' : ''}`
                }
                title={item.label}
              >
                <span className="sidebar__icon">{item.icon}</span>
                {!collapsed && (
                  <span className="sidebar__label">
                    {item.label}
                    {item.readOnlyForViewer && user.role === 'viewer' && (
                      <span className="sidebar__readonly" title="只读">🔒</span>
                    )}
                    {item.key === 'messages' && unreadCount > 0 && (
                      <span className="sidebar__badge" aria-label={`${unreadCount} 条未读消息`}>
                        {unreadCount > 99 ? '99+' : unreadCount}
                      </span>
                    )}
                  </span>
                )}
                {collapsed && item.key === 'messages' && unreadCount > 0 && (
                  <span className="sidebar__badge sidebar__badge--dot" aria-label="有未读消息" />
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <div className="sidebar__footer">
        {!collapsed && (
          <div className="sidebar__user">
            <span className="sidebar__username">{user.username}</span>
            <span className="sidebar__role">{user.role}</span>
          </div>
        )}
        <button className="sidebar__logout" onClick={logout} title="退出登录" data-testid="logout-button">
          {collapsed ? '🚪' : '退出登录'}
        </button>
      </div>
    </aside>
  );
}
