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
          claim_failure_cooldown_minutes: 60,
          daily_claim_limit: 5,
          dedup_cooldown_hours: 24,
          risk_acknowledged: false,
          configured_interval_minutes: 2,
          global_scan_interval_minutes: 10,
          effective_min_interval_minutes: 10,
          bounded_by_global_scan: true,
          cadence_note: 'CDKey 配置周期为 2 分钟，但当前由全局 watch 扫描周期 10 分钟触发，因此实际最短约 10 分钟。',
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
      if (url === '/watch/cdkey/runs') {
        return Promise.resolve([]);
      }
      if (url === '/watch/cdkey/summary') {
        return Promise.resolve({
          manual_claim_queue_count: 1,
          manual_claim_ready: false,
          manual_claim_blockers: ['risk_acknowledgement_required'],
          detections_total: 4,
          push_failed_count: 2,
          claim_failed_count: 1,
          risk_blocked_count: 1,
          latest_scan_error: 'scan boom',
          gate: {
            decision: 'no_go',
            has_live_har: false,
            auto_claim_default_enabled: false,
          },
          health: {
            severity: 'warning',
            warnings: ['cdkey_repeated_candidates_without_detection'],
          },
          latest_claim_event: {
            id: 1,
            event_at: '2026-06-09T01:10:00+00:00',
            detection_id: 1,
            event_type: 'risk_stop',
            source: 'system',
            status: 'blocked_by_risk_control',
            summary: 'stopped current claim run after risk-control block',
            receive_uuid: null,
            receive_url: null,
            topic_title: null,
            topic_url: null,
          },
        });
      }
      if (url === '/watch/cdkey/claim-events') {
        return Promise.resolve([{
          id: 2,
          event_at: '2026-06-09T01:11:00+00:00',
          detection_id: 1,
          event_type: 'claimed',
          source: 'auto',
          status: 'claimed',
          summary: '领取成功',
          receive_uuid: '11111111-2222-3333-4444-555555555555',
          receive_url: 'https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555',
          topic_title: '分享 CDKey',
          topic_url: 'https://linux.do/t/1',
        }]);
      }
      if (url.startsWith('/watch/operator/events')) {
        return Promise.resolve({
          items: [
            {
              id: 'cdkey_scan:2026-06-09T08:01:00+00:00:latest',
              at: '2026-06-09T08:01:00+00:00',
              kind: 'cdkey_scan',
              source_key: 'latest',
              status: 'ok',
              title: 'CDKey scan latest',
              detail: 'detected=1',
              target_type: 'cdkey_run',
              target_id: 'cdkey::latest',
              url: null,
            },
          ],
        });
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

  it('renders settings and history', async () => {
    renderPage();

    expect((await screen.findAllByText('分享 CDKey')).length).toBeGreaterThan(0);
    expect(screen.getByRole('heading', { name: 'CDKey 监控' })).toBeInTheDocument();
    expect(screen.getAllByText('只推送').length).toBeGreaterThan(0);
    expect(screen.getAllByText('已推送').length).toBeGreaterThan(0);
    expect(screen.getByText('我理解自动领取会产生站点侧动作')).toBeInTheDocument();
    expect(screen.getByText(/实际最短约 10 分钟/)).toBeInTheDocument();
    expect(screen.getByText('待处理领取')).toBeInTheDocument();
    expect(screen.getByText('1 个')).toBeInTheDocument();
    expect(screen.getByText('手动受阻')).toBeInTheDocument();
    expect(screen.getByText('风险确认未完成')).toBeInTheDocument();
    expect(screen.getAllByText('推送失败').length).toBeGreaterThan(0);
    expect(screen.getAllByText('领取失败').length).toBeGreaterThan(0);
    expect(screen.getByText('风控阻断')).toBeInTheDocument();
    expect(screen.getByText('scan boom')).toBeInTheDocument();
    expect(screen.getByText('连续候选未检测到领取链接')).toBeInTheDocument();
    expect(screen.getByText('最近扫描')).toBeInTheDocument();
    expect(screen.getAllByText('最近领取事件').length).toBeGreaterThan(0);
    expect(screen.getByText('领取成功')).toBeInTheDocument();
  });

  it('renders operator events, gate status, and keyword feedback summary', async () => {
    renderPage();

    expect(await screen.findByText('运行事件')).toBeInTheDocument();
    expect(screen.getByText('CDKey gate')).toBeInTheDocument();
    expect(screen.getByText('关键字反馈')).toBeInTheDocument();
    expect(screen.getAllByText('待反馈命中').length).toBeGreaterThan(0);
    expect(screen.getAllByText('疑似漏报').length).toBeGreaterThan(0);
    expect(screen.getByText('CDKey scan latest')).toBeInTheDocument();
  });

  it('applies keyword feedback filters through query parameters', async () => {
    renderPage();

    await screen.findByText('关键字反馈');
    await userEvent.type(screen.getByLabelText('规则名'), 'linuxdo-cdkey');
    await userEvent.type(screen.getByLabelText('关键字来源'), 'latest');
    await userEvent.selectOptions(screen.getByLabelText('判定状态'), 'approved');
    await userEvent.click(screen.getByRole('button', { name: '应用反馈筛选' }));

    await waitFor(() => expect(api.get).toHaveBeenCalledWith(
      expect.stringContaining('rule_name=linuxdo-cdkey'),
    ));
    expect(api.get).toHaveBeenCalledWith(expect.stringContaining('source_key=latest'));
    expect(api.get).toHaveBeenCalledWith(expect.stringContaining('judge_status=approved'));
  });

  it('applies cdkey history filters through query parameters', async () => {
    renderPage();

    expect((await screen.findAllByText('分享 CDKey')).length).toBeGreaterThan(0);
    await userEvent.selectOptions(screen.getByLabelText('推送状态'), 'push_failed');
    await userEvent.type(screen.getByLabelText('搜索 CDKey'), 'abc');
    await userEvent.click(screen.getByRole('button', { name: '应用筛选' }));

    await waitFor(() => expect(api.get).toHaveBeenCalledWith(
      expect.stringContaining('push_status=push_failed'),
    ));
    expect(api.get).toHaveBeenCalledWith(expect.stringContaining('q=abc'));
  });

  it('saves edited settings', async () => {
    vi.mocked(api.put).mockResolvedValue({
      enabled: true,
      sources: 'latest',
      scan_interval_minutes: 1,
      mode: 'push_only',
      claim_delay_seconds_min: 3,
      claim_delay_seconds_max: 9,
      claim_failure_cooldown_minutes: 60,
      daily_claim_limit: 5,
      dedup_cooldown_hours: 24,
      risk_acknowledged: false,
      configured_interval_minutes: 1,
      global_scan_interval_minutes: 10,
      effective_min_interval_minutes: 10,
      bounded_by_global_scan: true,
      cadence_note: 'CDKey 配置周期为 1 分钟，但当前由全局 watch 扫描周期 10 分钟触发，因此实际最短约 10 分钟。',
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

  it('does not expose manual claim actions from history', async () => {
    renderPage();

    expect((await screen.findAllByText('分享 CDKey')).length).toBeGreaterThan(0);
    expect(screen.queryByRole('button', { name: '领取' })).not.toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
  });

  it('shows cooldown setting and disables completed claims', async () => {
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url === '/watch/cdkey/settings') {
        return Promise.resolve({
          enabled: true,
          sources: 'latest',
          scan_interval_minutes: 2,
          mode: 'auto_claim',
          claim_delay_seconds_min: 3,
          claim_delay_seconds_max: 9,
          claim_failure_cooldown_minutes: 60,
          daily_claim_limit: 5,
          dedup_cooldown_hours: 24,
          risk_acknowledged: true,
          configured_interval_minutes: 2,
          global_scan_interval_minutes: 10,
          effective_min_interval_minutes: 10,
          bounded_by_global_scan: true,
          cadence_note: 'CDKey 配置周期为 2 分钟，但当前由全局 watch 扫描周期 10 分钟触发，因此实际最短约 10 分钟。',
        });
      }
      if (url === '/watch/cdkey/runs') {
        return Promise.resolve([]);
      }
      if (url === '/watch/cdkey/summary') {
        return Promise.resolve({
          manual_claim_queue_count: 0,
          manual_claim_ready: true,
          manual_claim_blockers: [],
          detections_total: 1,
          push_failed_count: 0,
          claim_failed_count: 0,
          risk_blocked_count: 0,
          latest_scan_error: null,
          latest_claim_event: null,
          gate: {
            decision: 'no_go',
            has_live_har: false,
            auto_claim_default_enabled: false,
          },
        });
      }
      if (url === '/watch/cdkey/claim-events') {
        return Promise.resolve([]);
      }
      if (url.startsWith('/watch/operator/events')) {
        return Promise.resolve({ items: [] });
      }
      if (url.startsWith('/watch/operator/keyword-feedback-summary')) {
        return Promise.resolve({
          good: 0,
          bad: 0,
          unreviewed: 0,
          unreviewed_hits: [],
          false_negative_candidates: [],
        });
      }
      return Promise.resolve({
        items: [{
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
          claim_status: 'claimed',
          claim_attempted_at: '2026-06-08T10:01:00+00:00',
          claim_result_summary: '领取成功',
          error: null,
        }],
        offset: 0,
        limit: 50,
      });
    });

    renderPage();

    expect(await screen.findByLabelText('失败冷却（分钟）')).toBeInTheDocument();
    expect(screen.getByText('手动就绪')).toBeInTheDocument();
    expect(screen.getAllByText('已领取').length).toBeGreaterThan(0);
    expect(screen.queryByRole('button', { name: '领取' })).not.toBeInTheDocument();
  });

  it('renders recent cdkey run counters', async () => {
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url === '/watch/cdkey/settings') {
        return Promise.resolve({
          enabled: true,
          sources: 'latest',
          scan_interval_minutes: 2,
          mode: 'auto_claim',
          claim_delay_seconds_min: 3,
          claim_delay_seconds_max: 9,
          claim_failure_cooldown_minutes: 60,
          daily_claim_limit: 5,
          dedup_cooldown_hours: 24,
          risk_acknowledged: true,
          configured_interval_minutes: 2,
          global_scan_interval_minutes: 10,
          effective_min_interval_minutes: 10,
          bounded_by_global_scan: true,
          cadence_note: 'CDKey 配置周期为 2 分钟，但当前由全局 watch 扫描周期 10 分钟触发，因此实际最短约 10 分钟。',
        });
      }
      if (url.startsWith('/watch/cdkey/history')) {
        return Promise.resolve({ items: [], offset: 0, limit: 50 });
      }
      if (url === '/watch/cdkey/runs') {
        return Promise.resolve([{
          run_at: '2026-06-08T10:00:00+00:00',
          task_key: 'cdkey::latest',
          source_key: 'latest',
          collector: 'api',
          fetched_count: 5,
          candidate_count: 2,
          detected_count: 1,
          pushed_count: 1,
          claimed_count: 1,
          error: null,
        }]);
      }
      if (url === '/watch/cdkey/summary') {
        return Promise.resolve({
          manual_claim_queue_count: 0,
          manual_claim_ready: false,
          manual_claim_blockers: ['claim_executor_unavailable'],
          detections_total: 0,
          push_failed_count: 0,
          claim_failed_count: 0,
          risk_blocked_count: 0,
          latest_scan_error: null,
          latest_claim_event: null,
          gate: {
            decision: 'no_go',
            has_live_har: false,
            auto_claim_default_enabled: false,
          },
        });
      }
      if (url === '/watch/cdkey/claim-events') {
        return Promise.resolve([]);
      }
      if (url.startsWith('/watch/operator/events')) {
        return Promise.resolve({ items: [] });
      }
      if (url.startsWith('/watch/operator/keyword-feedback-summary')) {
        return Promise.resolve({
          good: 0,
          bad: 0,
          unreviewed: 0,
          unreviewed_hits: [],
          false_negative_candidates: [],
        });
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    });

    renderPage();

    expect(await screen.findByText('最近领取')).toBeInTheDocument();
    expect(screen.getByText('1 次')).toBeInTheDocument();
    expect(screen.getByText('领取执行器不可用')).toBeInTheDocument();
  });
});
