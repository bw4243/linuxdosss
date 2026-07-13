import { describe, expect, it } from 'vitest';
import { navGroups, navItems } from '../navigation';

describe('navigation', () => {
  it('exposes the keyword monitor page to viewers', () => {
    expect(navItems).toEqual(expect.arrayContaining([
      expect.objectContaining({
        key: 'keyword',
        label: '关键字',
        path: '/keyword',
        minRole: 'viewer',
        readOnlyForViewer: true,
      }),
    ]));
  });

  it('exposes author allowlist to viewers as read-only', () => {
    expect(navItems).toEqual(expect.arrayContaining([
      expect.objectContaining({
        key: 'author-allowlist',
        label: '关注作者',
        path: '/author-allowlist',
        minRole: 'viewer',
        readOnlyForViewer: true,
      }),
    ]));
  });

  it('exports five groups in R1 order', () => {
    expect(navGroups.map((g) => g.key)).toEqual([
      'overview',
      'watch',
      'hits-policy',
      'session-messages',
      'system',
    ]);
    expect(navGroups.map((g) => g.label)).toEqual([
      '概览',
      '监控',
      '命中与策略',
      '会话与消息',
      '系统',
    ]);
  });

  it('keeps item keys ordered within each group', () => {
    expect(navGroups.find((g) => g.key === 'overview')?.items.map((i) => i.key)).toEqual([
      'dashboard',
    ]);
    expect(navGroups.find((g) => g.key === 'watch')?.items.map((i) => i.key)).toEqual([
      'watch',
      'sources',
      'schedule',
      'rules',
    ]);
    expect(navGroups.find((g) => g.key === 'hits-policy')?.items.map((i) => i.key)).toEqual([
      'hits',
      'keyword',
      'cdkey',
      'author-allowlist',
    ]);
    expect(navGroups.find((g) => g.key === 'session-messages')?.items.map((i) => i.key)).toEqual([
      'session',
      'messages',
    ]);
    expect(navGroups.find((g) => g.key === 'system')?.items.map((i) => i.key)).toEqual([
      'notifier',
      'llm',
      'admin',
    ]);
  });

  it('preserves the full path set and flattens from groups', () => {
    expect(navItems).toEqual(navGroups.flatMap((g) => g.items));
    expect(new Set(navItems.map((i) => i.path))).toEqual(new Set([
      '/dashboard',
      '/watch',
      '/cdkey',
      '/keyword',
      '/rules',
      '/author-allowlist',
      '/hits',
      '/sources',
      '/schedule',
      '/session',
      '/admin/notifier',
      '/admin/llm',
      '/admin',
      '/messages',
    ]));
    expect(navItems).toHaveLength(14);
  });

  it('uses Chinese labels with proper-noun exceptions', () => {
    const byKey = Object.fromEntries(navItems.map((i) => [i.key, i.label]));
    expect(byKey.dashboard).toBe('总览');
    expect(byKey.watch).toBe('监控');
    expect(byKey.sources).toBe('数据源');
    expect(byKey.schedule).toBe('调度');
    expect(byKey.rules).toBe('规则');
    expect(byKey.hits).toBe('命中');
    expect(byKey.cdkey).toBe('CDKey');
    expect(byKey.notifier).toBe('通知');
    expect(byKey.llm).toBe('LLM');
    expect(byKey.admin).toBe('系统管理');
  });

  it('preserves minRole and readOnlyForViewer semantics', () => {
    const byKey = Object.fromEntries(navItems.map((i) => [i.key, i]));
    expect(byKey.watch.readOnlyForViewer).toBe(true);
    expect(byKey.messages.minRole).toBe('operator');
    expect(byKey.notifier.minRole).toBe('admin');
    expect(byKey.llm.minRole).toBe('admin');
    expect(byKey.admin.minRole).toBe('admin');
    expect(byKey.dashboard.minRole).toBe('viewer');
    expect(byKey.session.readOnlyForViewer).toBeUndefined();
  });
});
