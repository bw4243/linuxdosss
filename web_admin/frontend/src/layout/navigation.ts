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

export interface NavGroup {
  key: string;
  label: string;
  items: NavItem[];
}

export const navGroups: NavGroup[] = [
  {
    key: 'overview',
    label: '概览',
    items: [
      {
        key: 'dashboard',
        label: '总览',
        path: '/dashboard',
        icon: '📊',
        minRole: 'viewer',
      },
    ],
  },
  {
    key: 'watch',
    label: '监控',
    items: [
      {
        key: 'watch',
        label: '监控',
        path: '/watch',
        icon: '👁️',
        minRole: 'viewer',
        readOnlyForViewer: true,
      },
      {
        key: 'sources',
        label: '数据源',
        path: '/sources',
        icon: '📡',
        minRole: 'viewer',
        readOnlyForViewer: true,
      },
      {
        key: 'schedule',
        label: '调度',
        path: '/schedule',
        icon: '⏰',
        minRole: 'viewer',
        readOnlyForViewer: true,
      },
      {
        key: 'rules',
        label: '规则',
        path: '/rules',
        icon: '📋',
        minRole: 'viewer',
        readOnlyForViewer: true,
      },
    ],
  },
  {
    key: 'hits-policy',
    label: '命中与策略',
    items: [
      {
        key: 'hits',
        label: '命中',
        path: '/hits',
        icon: '🎯',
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
        key: 'cdkey',
        label: 'CDKey',
        path: '/cdkey',
        icon: '🔑',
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
    ],
  },
  {
    key: 'session-messages',
    label: '会话与消息',
    items: [
      {
        key: 'session',
        label: '登录状态',
        path: '/session',
        icon: '🔐',
        minRole: 'viewer',
      },
      {
        key: 'messages',
        label: '消息',
        path: '/messages',
        icon: '💬',
        minRole: 'operator',
      },
    ],
  },
  {
    key: 'system',
    label: '系统',
    items: [
      {
        key: 'notifier',
        label: '通知',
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
        label: '系统管理',
        path: '/admin',
        icon: '⚙️',
        minRole: 'admin',
      },
    ],
  },
];

/** Flat list for compatibility with existing tests and full-entry assertions */
export const navItems: NavItem[] = navGroups.flatMap((group) => group.items);
