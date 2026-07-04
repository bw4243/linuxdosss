import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { WatchStatusPage } from '../WatchStatusPage';
import { api } from '../../api/client';

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { username: 'operator', role: 'operator' }, loading: false }),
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

describe('WatchStatusPage health summary', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url === '/watch/status') {
        return Promise.resolve({
          running: true,
          current_source: 'latest',
          hits_total: 10,
          pending_count: 0,
          last_scan_at: '2026-06-29T14:55:36+00:00',
          last_error: "source fetch failed for 'latest' [cloudflare_challenge status=403] Cloudflare challenge response",
          health: {
            overall_status: 'degraded',
            sources: {},
            cookie: {
              has_cf_clearance: true,
              last_probe: {
                ok: false,
                category: 'cloudflare_challenge',
                detail: 'Cloudflare challenge response',
                status_code: 403,
              },
            },
            notifiers: {},
            scheduler: {},
          },
        });
      }
      if (url === '/watch/sources/health') {
        return Promise.resolve([
          {
            raw: 'latest',
            key: 'latest',
            type: 'latest',
            value: null,
            enabled: true,
            interval_minutes: null,
            last_run_at: '2026-06-29T14:55:36+00:00',
            last_error: "source fetch failed for 'latest' [cloudflare_challenge status=403] Cloudflare challenge response",
            health_status: 'degraded',
            consecutive_failures: 3,
            last_error_category: 'cloudflare_challenge',
            last_success_at: '2026-06-29T08:17:17+00:00',
            last_failure_at: '2026-06-29T14:55:36+00:00',
          },
        ]);
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    });
  });

  it('renders degraded health and cookie probe details', async () => {
    render(<WatchStatusPage />);

    expect(await screen.findByText('总体健康')).toBeInTheDocument();
    expect(screen.getAllByText('degraded').length).toBeGreaterThan(0);
    expect(screen.getAllByText('cloudflare_challenge').length).toBeGreaterThan(0);
    expect(screen.getByText('连续失败 3 次')).toBeInTheDocument();
  });

  it('runs a safe dry-run scan from lifecycle controls', async () => {
    vi.mocked(api.post).mockResolvedValueOnce({
      dry_run: true,
      runs: [{
        source_key: 'latest',
        collector: 'api',
        fetched_count: 30,
        hit_count: 2,
        notify_count: 0,
        error: null,
      }],
      hit_count: 2,
      notify_count: 0,
      eval_observation_count: 3,
    });

    render(<WatchStatusPage />);

    fireEvent.click(await screen.findByRole('button', { name: '安全试扫' }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/watch/scan/dry-run'));
    expect(await screen.findByText('试扫结果')).toBeInTheDocument();
    expect(screen.getByText('命中 2，通知 0')).toBeInTheDocument();
    expect(screen.getByText('latest：抓取 30，命中 2')).toBeInTheDocument();
  });
});
