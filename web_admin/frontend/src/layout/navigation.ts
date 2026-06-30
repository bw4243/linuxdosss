import type { Role } from '../auth/roles';

export interface NavItem {
  key: string;
  label: string;
  path: string;
  icon: string;
  /** Minimum role required to see this item */
  minRole: Role;
  /** If true, show a read-only indicator for viewers */
  readOnlyForViewer?: boolean;
}

export const navItems: NavItem[] = [
  {
    key: 'dashboard',
    label: 'Dashboard',
    path: '/dashboard',
    icon: '📊',
    minRole: 'viewer',
  },
  {
    key: 'watch',
    label: 'Watch',
    path: '/watch',
    icon: '👁️',
    minRole: 'viewer',
    readOnlyForViewer: true,
  },
  {
    key: 'cdkey',
    label: 'CDKey',
    path: '/cdkey',
    icon: '🔑',
    minRole: 'viewer',
    readOnlyForViewer: true,
  },
  {
    key: 'keyword',
    label: '关键字',
    path: '/keyword',
    icon: '🔎',
    minRole: 'viewer',
    readOnlyForViewer: true,
  },
  {
    key: 'rules',
    label: 'Rules',
    path: '/rules',
    icon: '📋',
    minRole: 'viewer',
    readOnlyForViewer: true,
  },
  {
    key: 'author-allowlist',
    label: '关注作者',
    path: '/author-allowlist',
    icon: '👤',
    minRole: 'viewer',
    readOnlyForViewer: true,
  },
  {
    key: 'hits',
    label: 'Hits',
    path: '/hits',
    icon: '🎯',
    minRole: 'viewer',
    readOnlyForViewer: true,
  },
  {
    key: 'sources',
    label: 'Sources',
    path: '/sources',
    icon: '📡',
    minRole: 'viewer',
    readOnlyForViewer: true,
  },
  {
    key: 'schedule',
    label: 'Schedule',
    path: '/schedule',
    icon: '⏰',
    minRole: 'viewer',
    readOnlyForViewer: true,
  },
  {
    key: 'session',
    label: '登录状态',
    path: '/session',
    icon: '🔐',
    minRole: 'viewer',
  },
  {
    key: 'notifier',
    label: 'Notifier',
    path: '/admin/notifier',
    icon: '🔔',
    minRole: 'admin',
  },
  {
    key: 'llm',
    label: 'LLM',
    path: '/admin/llm',
    icon: '🤖',
    minRole: 'admin',
  },
  {
    key: 'admin',
    label: 'Admin',
    path: '/admin',
    icon: '⚙️',
    minRole: 'admin',
  },
  {
    key: 'messages',
    label: '消息',
    path: '/messages',
    icon: '💬',
    minRole: 'operator',
  },
];
