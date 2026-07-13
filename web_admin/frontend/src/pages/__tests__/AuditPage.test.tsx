import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AuditPage } from '../admin/AuditPage';
import { api } from '../../api/client';

vi.mock('../../components/Toast', () => ({
  useToast: () => ({ showToast: vi.fn() }),
}));

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
    },
  };
});

describe('AuditPage pagination', () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it('queries with offset/limit and pages using total', async () => {
    vi.mocked(api.get)
      .mockResolvedValueOnce({
        entries: [
          {
            id: 1,
            timestamp: '2026-07-01T00:00:00Z',
            user: 'admin',
            method: 'PUT',
            path: '/admin/settings/x',
            action: 'update',
            target_kind: 'setting',
            target_id: 'x',
            status_code: 200,
            request_id: 'r1',
          },
        ],
        total: 60,
        limit: 50,
        offset: 0,
      })
      .mockResolvedValueOnce({
        entries: [
          {
            id: 2,
            timestamp: '2026-07-01T01:00:00Z',
            user: 'admin',
            method: 'PUT',
            path: '/admin/settings/y',
            action: 'update',
            target_kind: 'setting',
            target_id: 'y',
            status_code: 200,
            request_id: 'r2',
          },
        ],
        total: 60,
        limit: 50,
        offset: 50,
      });

    render(<AuditPage />);

    fireEvent.click(screen.getByRole('button', { name: '查询' }));

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith(expect.stringContaining('/admin/audit-log?'));
    });
    expect(api.get).toHaveBeenCalledWith(expect.stringContaining('limit=50'));
    expect(api.get).toHaveBeenCalledWith(expect.stringContaining('offset=0'));
    expect(await screen.findByText('update')).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText('下一页'));

    await waitFor(() => {
      expect(api.get).toHaveBeenLastCalledWith(expect.stringContaining('offset=50'));
    });
    expect(await screen.findByText('r2')).toBeInTheDocument();
  });
});
