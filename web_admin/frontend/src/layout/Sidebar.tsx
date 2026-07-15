import { NavLink } from 'react-router-dom';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth } from '../auth/AuthProvider';
import { hasMinRole } from '../auth/roles';
import { navGroups } from './navigation';
import { usePolling } from '../hooks/usePolling';
import { useSSE } from '../hooks/useSSE';
import { api } from '../api/client';
import { useToast } from '../components/Toast';
import type { InAppMessage, UnreadCountResponse } from '../types/messages';

interface SidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  isMobile: boolean;
  onToggle: () => void;
  onNavigate: () => void;
}

export function Sidebar({
  collapsed,
  mobileOpen,
  isMobile,
  onToggle,
  onNavigate,
}: SidebarProps) {
  const { user, logout } = useAuth();
  const { showToast } = useToast();
  const [unreadCount, setUnreadCount] = useState(0);
  const sidebarRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const element = sidebarRef.current;
    if (!element) return;
    // CSS transforms do not remove links/buttons from the tab sequence.
    // Use the native inert contract while the mobile drawer is off-canvas.
    if (isMobile && !mobileOpen) {
      element.setAttribute('inert', '');
    } else {
      element.removeAttribute('inert');
    }
  }, [isMobile, mobileOpen]);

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

  const visibleGroups = navGroups
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => hasMinRole(user.role, item.minRole)),
    }))
    .filter((group) => group.items.length > 0);

  const showLabels = isMobile || !collapsed;
  const sidebarClass = [
    'sidebar',
    !isMobile && collapsed ? 'sidebar--collapsed' : '',
    isMobile && mobileOpen ? 'sidebar--drawer-open' : '',
  ]
    .filter(Boolean)
    .join(' ');

  const toggleAriaLabel = isMobile
    ? (mobileOpen ? '关闭导航' : '打开导航')
    : (collapsed ? '展开侧边栏' : '收起侧边栏');

  return (
    <aside
      ref={sidebarRef}
      id="primary-sidebar"
      className={sidebarClass}
      data-testid="sidebar"
      aria-hidden={isMobile && !mobileOpen ? true : undefined}
    >
      <div className="sidebar__header">
        <button
          type="button"
          className="sidebar__toggle"
          onClick={onToggle}
          aria-label={toggleAriaLabel}
        >
          {isMobile ? '✕' : collapsed ? '☰' : '✕'}
        </button>
        {showLabels && <span className="sidebar__brand">Web Admin</span>}
      </div>

      <nav className="sidebar__nav" aria-label="主导航">
        {visibleGroups.map((group) => (
          <div key={group.key} className="sidebar__group">
            {showLabels ? (
              <div className="sidebar__group-label">{group.label}</div>
            ) : (
              <div className="sidebar__group-divider" aria-hidden="true" />
            )}
            <ul>
              {group.items.map((item) => (
                <li key={item.key}>
                  <NavLink
                    to={item.path}
                    className={({ isActive }) =>
                      `sidebar__link ${isActive ? 'sidebar__link--active' : ''}`
                    }
                    title={item.label}
                    onClick={onNavigate}
                  >
                    <span className="sidebar__icon">{item.icon}</span>
                    {showLabels && (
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
                    {!showLabels && item.key === 'messages' && unreadCount > 0 && (
                      <span className="sidebar__badge sidebar__badge--dot" aria-label="有未读消息" />
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      <div className="sidebar__footer">
        {showLabels && (
          <div className="sidebar__user">
            <span className="sidebar__username">{user.username}</span>
            <span className="sidebar__role">{user.role}</span>
          </div>
        )}
        <button className="sidebar__logout" onClick={logout} title="退出登录" data-testid="logout-button">
          {showLabels ? '退出登录' : '🚪'}
        </button>
      </div>
    </aside>
  );
}
