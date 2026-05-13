import { NavLink } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import { hasMinRole } from '../auth/roles';
import { navItems } from './navigation';

interface SidebarProps {
  collapsed: boolean;
  onToggle: () => void;
}

export function Sidebar({ collapsed, onToggle }: SidebarProps) {
  const { user, logout } = useAuth();

  if (!user) return null;

  const visibleItems = navItems.filter((item) => hasMinRole(user.role, item.minRole));

  return (
    <aside className={`sidebar ${collapsed ? 'sidebar--collapsed' : ''}`}>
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
                  </span>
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
        <button className="sidebar__logout" onClick={logout} title="退出登录">
          {collapsed ? '🚪' : '退出登录'}
        </button>
      </div>
    </aside>
  );
}
