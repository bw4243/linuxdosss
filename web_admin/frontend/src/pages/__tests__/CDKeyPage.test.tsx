import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { CDKeyPage } from '../CDKeyPage';
import { api } from '../../api/client';

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { username: 'operator', role: 'operator' }, loading: false }),
}));

const showToast = vi.fn();
vi.mock('../../components/Toast', () => ({
  useToast: () => ({ showToast }),
}));

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
      put: vi.fn(),
      post: vi.fn(),
    },
  };
});

function renderPage() {
  return render(<CDKeyPage />);
}

describe('CDKeyPage', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    showToast.mockReset();
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url === '/watch/cdkey/settings') {
        return Promise.resolve({
          enabled: false,
          sources: 'latest',
          scan_interval_minutes: 2,
          mode: 'push_only',
          claim_delay_seconds_min: 3,
          claim_delay_seconds_max: 9,
          daily_claim_limit: 5,
          dedup_cooldown_hours: 24,
          risk_acknowledged: false,
        });
      }
      if (url.startsWith('/watch/cdkey/history')) {
        return Promise.resolve({
          items: [
            {
              id: 1,
              receive_uuid: '11111111-2222-3333-4444-555555555555',
              receive_url: 'https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555',
              topic_id: 1,
              topic_url: 'https://linux.do/t/1',
              topic_title: '分享 CDKey',
              source_key: 'latest',
              found_in: 'body',
              first_seen_at: '2026-06-08T10:00:00+00:00',
              last_seen_at: '2026-06-08T10:00:00+00:00',
              push_status: 'pushed',
              pushed_at: '2026-06-08T10:00:00+00:00',
              claim_status: 'not_attempted',
              claim_attempted_at: null,
              claim_result_summary: null,
              error: null,
            },
          ],
          offset: 0,
          limit: 50,
        });
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    });
  });

  it('renders settings and history', async () => {
    renderPage();

    expect(await screen.findByText('分享 CDKey')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'CDKey 监控' })).toBeInTheDocument();
    expect(screen.getAllByText('只推送').length).toBeGreaterThan(0);
    expect(screen.getByText('pushed')).toBeInTheDocument();
    expect(screen.getByText('我理解自动领取会产生站点侧动作')).toBeInTheDocument();
  });

  it('saves edited settings', async () => {
    vi.mocked(api.put).mockResolvedValue({
      enabled: true,
      sources: 'latest',
      scan_interval_minutes: 1,
      mode: 'push_only',
      claim_delay_seconds_min: 3,
      claim_delay_seconds_max: 9,
      daily_claim_limit: 5,
      dedup_cooldown_hours: 24,
      risk_acknowledged: false,
    });
    renderPage();

    const enable = await screen.findByLabelText('启用 CDKey 监控');
    await userEvent.click(enable);
    await userEvent.click(screen.getByRole('button', { name: '保存配置' }));

    await waitFor(() => expect(api.put).toHaveBeenCalledWith(
      '/watch/cdkey/settings',
      expect.objectContaining({ enabled: true }),
    ));
  });

  it('queues a manual claim from history', async () => {
    vi.mocked(api.post).mockResolvedValue({
      id: 1,
      status: 'queued',
      detail: 'manual claim queued',
    });
    renderPage();

    await screen.findByText('分享 CDKey');
    await userEvent.click(screen.getByRole('button', { name: '领取' }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/watch/cdkey/1/claim'));
    expect(showToast).toHaveBeenCalledWith('success', 'CDKey 领取已入队');
    expect(api.get).toHaveBeenCalledWith('/watch/cdkey/history?limit=50');
  });
});
