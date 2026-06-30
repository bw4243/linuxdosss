import { describe, expect, it } from 'vitest';
import { navItems } from '../navigation';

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
});
