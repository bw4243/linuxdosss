import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { SessionStatusPage } from '../SessionStatusPage';
import { api } from '../../api/client';

let currentRole: 'viewer' | 'operator' | 'admin' = 'viewer';

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { username: currentRole, role: currentRole }, loading: false }),
}));

vi.mock('../../components/Toast', () => ({
  useToast: () => ({ showToast: vi.fn() }),
}));

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
      post: vi.fn(),
    },
  };
});

function mockStatus() {
  vi.mocked(api.get).mockImplementation((url: string) => {
    if (url === '/session/status') {
      return Promise.resolve({
        logged_in: true,
        has_cf_clearance: true,
        cookie_sources: { browser: true, api: true },
        checked_at: '2026-07-07T00:00:00+00:00',
      });
    }
    if (url === '/session/verify') {
      return Promise.resolve({ valid: true, username: 'linuxdo', user_id: 42 });
    }
    return Promise.reject(new Error(`unexpected ${url}`));
  });
}

describe('SessionStatusPage', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    currentRole = 'viewer';
    mockStatus();
  });

  it('does not expose cookie refresh to viewers', async () => {
    render(<SessionStatusPage />);

    expect(await screen.findByText('Linux.do 登录')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '刷新 Cookie' })).not.toBeInTheDocument();
  });

  it('allows operators to refresh cookies', async () => {
    currentRole = 'operator';
    vi.mocked(api.post).mockResolvedValueOnce({ success: true });

    render(<SessionStatusPage />);

    await userEvent.click(await screen.findByRole('button', { name: '刷新 Cookie' }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/session/refresh'));
  });

  it('shows recovery actions when online verify fails while local status is logged in', async () => {
    currentRole = 'operator';
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url === '/session/status') {
        return Promise.resolve({
          logged_in: true,
          has_cf_clearance: true,
          cookie_sources: { browser: false, api: true },
          checked_at: '2026-07-13T00:00:00+00:00',
        });
      }
      if (url === '/session/verify') {
        return Promise.resolve({
          valid: false,
          message: 'cookie 已过期，请重新登录',
        });
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    });

    render(<SessionStatusPage />);
    await userEvent.click(await screen.findByRole('button', { name: '在线验证' }));

    expect(await screen.findByText(/cookie 已过期，请重新登录/)).toBeInTheDocument();
    expect(await screen.findByText(/恢复登录/)).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: '刷新 Cookie' }).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/bootstrap_login_profile\.py/)).toBeInTheDocument();
  });
});
