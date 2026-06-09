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
});
