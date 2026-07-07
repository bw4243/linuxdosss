import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { KeywordMonitorPage } from '../KeywordMonitorPage';
import { api, ApiRequestError } from '../../api/client';

let currentRole = 'operator';

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { username: currentRole, role: currentRole }, loading: false }),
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
      post: vi.fn(),
    },
  };
});

function renderPage() {
  return render(<KeywordMonitorPage />);
}

function deferred<T = unknown>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });
  return { promise, resolve, reject };
}

describe('KeywordMonitorPage', () => {
  beforeEach(() => {
    currentRole = 'operator';
    vi.resetAllMocks();
    showToast.mockReset();
    vi.mocked(api.post).mockResolvedValue({});
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url.startsWith('/watch/operator/events?kind=keyword_scan')) {
        return Promise.resolve({
          items: [
            {
              id: 'keyword_scan:2026-06-09T08:00:00+00:00:latest',
              at: '2026-06-09T08:00:00+00:00',
              kind: 'keyword_scan',
              source_key: 'latest',
              status: 'ok',
              title: 'Keyword scan latest',
              detail: 'hits=2',
              target_type: 'none',
              target_id: null,
              url: null,
            },
          ],
        });
      }
      if (url.startsWith('/watch/operator/events?kind=keyword_')) {
        return Promise.resolve({ items: [] });
      }
      if (url.startsWith('/watch/operator/keyword-feedback-summary')) {
        return Promise.resolve({
          good: 2,
          bad: 1,
          unreviewed: 1,
          unreviewed_hits: [
            {
              id: 9,
              rule_name: 'linuxdo-cdkey',
              topic_id: 2331323,
              source_key: 'latest',
              title: '待反馈命中',
              last_seen_at: '2026-06-09T08:00:00+00:00',
              judge_status: 'approved',
            },
          ],
          false_negative_candidates: [
            {
              id: 20,
              created_at: '2026-06-09T07:00:00+00:00',
              source_key: 'latest',
              topic_id: 2331324,
              title: '疑似漏报',
              stage: 'unmatched_sample',
              disposition: 'unmatched',
              rule_name: 'linuxdo-cdkey',
              semantic_status: 'rejected',
            },
          ],
        });
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    });
  });

  it('renders keyword events and feedback summary independently', async () => {
    renderPage();

    expect(await screen.findByText('Keyword scan latest')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '关键字监控' })).toBeInTheDocument();
    expect(screen.queryByText('CDKey scan latest')).not.toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith('/watch/operator/events?kind=keyword_scan&limit=30');
    expect(api.get).toHaveBeenCalledWith('/watch/operator/events?kind=keyword_push&limit=30');
    expect(screen.getByText('有效反馈')).toBeInTheDocument();
    expect(screen.getByText('2 条')).toBeInTheDocument();
    expect(screen.getByText('误报反馈')).toBeInTheDocument();
    expect(screen.getAllByText('1 条').length).toBeGreaterThan(0);
    expect(screen.getAllByText('待反馈命中').length).toBeGreaterThan(0);
    expect(screen.getAllByText('疑似漏报').length).toBeGreaterThan(0);
  });

  it('does not expose feedback write actions to viewers', async () => {
    currentRole = 'viewer';

    renderPage();

    expect(await screen.findByText('有效反馈')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '标为有效' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '标为误报' })).not.toBeInTheDocument();
  });

  it('applies keyword feedback filters through query parameters', async () => {
    renderPage();

    await screen.findByText('有效反馈');
    await userEvent.type(screen.getByLabelText('规则名'), 'linuxdo-cdkey');
    await userEvent.type(screen.getByLabelText('关键字来源'), 'latest');
    await userEvent.selectOptions(screen.getByLabelText('判定状态'), 'approved');
    await userEvent.click(screen.getByRole('button', { name: '应用反馈筛选' }));

    await waitFor(() => {
      const call = [...vi.mocked(api.get).mock.calls].reverse()
        .find(([url]) => url.startsWith('/watch/operator/keyword-feedback-summary?'));
      if (!call) throw new Error('missing filtered keyword feedback request');
      const params = new URL(call[0], 'http://example.test').searchParams;
      expect(params.get('rule_name')).toBe('linuxdo-cdkey');
      expect(params.get('source_key')).toBe('latest');
      expect(params.get('judge_status')).toBe('approved');
    });
  });

  it('renders an error state when initial loading fails', async () => {
    vi.mocked(api.get).mockRejectedValue(new Error('network down'));

    renderPage();

    expect(await screen.findByText('加载关键字监控失败')).toBeInTheDocument();
    expect(screen.queryByText('loading-spinner')).not.toBeInTheDocument();
  });

  it('submits good feedback from an unreviewed hit row and refreshes summary', async () => {
    renderPage();

    await screen.findByText('有效反馈');
    const initialSummaryCalls = vi.mocked(api.get).mock.calls.filter(([url]) => (
      url.startsWith('/watch/operator/keyword-feedback-summary')
    )).length;

    await userEvent.click(screen.getByRole('button', { name: '标为有效' }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      '/watch/hits/9/feedback',
      { label: 'good' },
    ));
    await waitFor(() => {
      const summaryCalls = vi.mocked(api.get).mock.calls.filter(([url]) => (
        url.startsWith('/watch/operator/keyword-feedback-summary')
      )).length;
      expect(summaryCalls).toBeGreaterThan(initialSummaryCalls);
    });
    expect(showToast).toHaveBeenCalledWith('success', '反馈已提交：有效');
  });

  it('submits bad feedback from an unreviewed hit row', async () => {
    renderPage();

    await screen.findByText('有效反馈');
    await userEvent.click(screen.getByRole('button', { name: '标为误报' }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      '/watch/hits/9/feedback',
      { label: 'bad' },
    ));
    await waitFor(() => expect(showToast).toHaveBeenCalledWith('success', '反馈已提交：误报'));
  });

  it('refreshes feedback after review using the latest applied filters', async () => {
    const feedback = deferred();
    vi.mocked(api.post).mockReturnValue(feedback.promise);

    renderPage();

    await screen.findByText('有效反馈');
    await userEvent.click(screen.getByRole('button', { name: '标为有效' }));
    await userEvent.type(screen.getByLabelText('规则名'), 'linuxdo-cdkey');
    await userEvent.click(screen.getByRole('button', { name: '应用反馈筛选' }));

    await waitFor(() => {
      const filteredCall = vi.mocked(api.get).mock.calls.find(([url]) => (
        url.includes('/watch/operator/keyword-feedback-summary?')
        && url.includes('rule_name=linuxdo-cdkey')
      ));
      expect(filteredCall).toBeTruthy();
    });

    feedback.resolve({});

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      '/watch/hits/9/feedback',
      { label: 'good' },
    ));
    await waitFor(() => {
      const summaryCalls = vi.mocked(api.get).mock.calls.filter(([url]) => (
        url.startsWith('/watch/operator/keyword-feedback-summary')
      ));
      const latestSummaryUrl = summaryCalls.at(-1)?.[0];
      expect(latestSummaryUrl).toContain('rule_name=linuxdo-cdkey');
    });
  });

  it('surfaces API feedback errors and restores the action button', async () => {
    vi.mocked(api.post).mockRejectedValue(new ApiRequestError({
      status: 409,
      message: '反馈已存在',
      detail: 'duplicate feedback',
      requestId: 'req-feedback',
    }));

    renderPage();

    await screen.findByText('有效反馈');
    const goodButton = screen.getByRole('button', { name: '标为有效' });
    await userEvent.click(goodButton);

    await waitFor(() => expect(showToast).toHaveBeenCalledWith('error', '反馈已存在', {
      detail: 'duplicate feedback',
      requestId: 'req-feedback',
    }));
    await waitFor(() => expect(goodButton).toBeEnabled());
  });
});
