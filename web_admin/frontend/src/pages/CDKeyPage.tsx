import { useCallback, useEffect, useState } from 'react';
import { api, ApiRequestError } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import { useToast } from '../components/Toast';
import {
  CDKEY_OPERATOR_EVENT_KINDS,
  fetchOperatorEventsByKinds,
} from '../api/watchOperator';
import type {
  CDKeyClaimEvent,
  CDKeyDetection,
  CDKeyHistoryResponse,
  CDKeyRun,
  CDKeySettings,
  CDKeySummary,
} from '../types/cdkey';
import type {
  OperatorEvent,
} from '../types/watchOperator';

interface CDKeyHistoryFilters {
  push_status: string;
  claim_status: string;
  source_key: string;
  q: string;
}

function formatTime(value: string | null | undefined): string {
  if (!value) return '--';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '--';
  return date.toLocaleString('zh-CN');
}

function modeLabel(mode: CDKeySettings['mode']): string {
  return mode === 'auto_claim' ? '自动领取' : '只推送';
}

function statusLabel(value: string | null | undefined): string {
  const labels: Record<string, string> = {
    not_attempted: '未领取',
    claim_pending: '领取中',
    claimed: '已领取',
    claim_failed: '领取失败',
    expired_or_unavailable: '已过期',
    duplicate_or_already_claimed: '已领过',
    blocked_by_risk_control: '风控拦截',
    pending: '待推送',
    pushed: '已推送',
    push_failed: '推送失败',
  };
  if (!value) return '--';
  return labels[value] || value;
}

function gateLabel(decision: CDKeySummary['gate']['decision']): string {
  return decision === 'go' ? 'GO' : 'NO-GO';
}

function manualClaimReadinessLabel(summary: CDKeySummary): string {
  return summary.manual_claim_ready ? '手动就绪' : '手动受阻';
}

function manualClaimBlockerLabel(value: string): string {
  const labels: Record<string, string> = {
    risk_acknowledgement_required: '风险确认未完成',
    claim_executor_unavailable: '领取执行器不可用',
  };
  return labels[value] || value;
}

function eventStatusLabel(value: OperatorEvent['status']): string {
  const labels: Record<OperatorEvent['status'], string> = {
    ok: '正常',
    warning: '注意',
    error: '错误',
    blocked: '已阻断',
    unknown: '未知',
  };
  return labels[value] || value;
}

function buildHistoryUrl(filters: CDKeyHistoryFilters): string {
  const params = new URLSearchParams({ limit: '50' });
  if (filters.push_status) params.set('push_status', filters.push_status);
  if (filters.claim_status) params.set('claim_status', filters.claim_status);
  if (filters.source_key.trim()) params.set('source_key', filters.source_key.trim());
  if (filters.q.trim()) params.set('q', filters.q.trim());
  return `/watch/cdkey/history?${params.toString()}`;
}

export function CDKeyPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canEdit = user ? isOperator(user.role) : false;

  const [settings, setSettings] = useState<CDKeySettings | null>(null);
  const [summary, setSummary] = useState<CDKeySummary | null>(null);
  const [history, setHistory] = useState<CDKeyDetection[]>([]);
  const [runs, setRuns] = useState<CDKeyRun[]>([]);
  const [claimEvents, setClaimEvents] = useState<CDKeyClaimEvent[]>([]);
  const [operatorEvents, setOperatorEvents] = useState<OperatorEvent[]>([]);
  const [filters, setFilters] = useState<CDKeyHistoryFilters>({
    push_status: '',
    claim_status: '',
    source_key: '',
    q: '',
  });
  const [appliedFilters, setAppliedFilters] = useState<CDKeyHistoryFilters>({
    push_status: '',
    claim_status: '',
    source_key: '',
    q: '',
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [
        settingsResp,
        historyResp,
        runsResp,
        summaryResp,
        claimEventsResp,
        cdkeyEventsResp,
      ] = await Promise.all([
        api.get<CDKeySettings>('/watch/cdkey/settings'),
        api.get<CDKeyHistoryResponse>(buildHistoryUrl(appliedFilters)),
        api.get<CDKeyRun[]>('/watch/cdkey/runs'),
        api.get<CDKeySummary>('/watch/cdkey/summary'),
        api.get<CDKeyClaimEvent[]>('/watch/cdkey/claim-events'),
        fetchOperatorEventsByKinds(CDKEY_OPERATOR_EVENT_KINDS),
      ]);
      setSettings(settingsResp);
      setHistory(historyResp.items);
      setRuns(runsResp);
      setSummary(summaryResp);
      setClaimEvents(claimEventsResp);
      setOperatorEvents(cdkeyEventsResp);
    } catch (err) {
      showToast('error', '加载 CDKey 监控失败', {
        detail: err instanceof ApiRequestError ? err.detail : undefined,
        requestId: err instanceof ApiRequestError ? err.requestId : undefined,
      });
    } finally {
      setLoading(false);
    }
  }, [appliedFilters, showToast]);

  useEffect(() => { load(); }, [load]);

  const update = <K extends keyof CDKeySettings>(key: K, value: CDKeySettings[K]) => {
    setSettings((prev) => prev ? { ...prev, [key]: value } : prev);
  };

  const updateNumber = <K extends keyof CDKeySettings>(key: K, value: string) => {
    update(key, Number(value) as CDKeySettings[K]);
  };

  const save = async () => {
    if (!settings) return;
    setSaving(true);
    try {
      const saved = await api.put<CDKeySettings>('/watch/cdkey/settings', settings);
      setSettings(saved);
      showToast('success', 'CDKey 配置已保存');
    } catch (err) {
      showToast('error', err instanceof ApiRequestError ? err.message : '保存失败', {
        detail: err instanceof ApiRequestError ? err.detail : undefined,
        requestId: err instanceof ApiRequestError ? err.requestId : undefined,
      });
    } finally {
      setSaving(false);
    }
  };

  const applyFilters = () => {
    setAppliedFilters({ ...filters });
  };

  if (loading || !settings || !summary) {
    return (
      <div className="page">
        <h1>CDKey 监控</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  const recentClaimed = runs.reduce((total, run) => total + run.claimed_count, 0);
  const manualClaimBlockers = summary.manual_claim_blockers || [];

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>CDKey 监控</h1>
          <p className="page-subtitle">独立监控 cdk.linux.do 领取链接，复用 Watch 采集与推送。</p>
        </div>
        <button className="btn btn--primary" onClick={save} disabled={!canEdit || saving}>
          {saving ? '保存中...' : '保存配置'}
        </button>
      </div>

      {!canEdit && (
        <div className="info-alert" style={{ marginBottom: '1rem' }}>
          当前账号为只读权限，无法修改 CDKey 配置。
        </div>
      )}

      <div className="section">
        <h2>状态</h2>
        <div className="status-detail">
          {summary.health?.warnings?.includes('cdkey_repeated_candidates_without_detection') && (
            <div className="status-detail__row">
              <span className="status-detail__label">检测告警</span>
              <span>连续候选未检测到领取链接</span>
            </div>
          )}
          <div className="status-detail__row">
            <span className="status-detail__label">运行状态</span>
            <span>{settings.enabled ? '已启用' : '已停用'}</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">模式</span>
            <span>{modeLabel(settings.mode)}</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">扫描周期</span>
            <span>{settings.scan_interval_minutes} 分钟</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">实际扫描下限</span>
            <span>{settings.effective_min_interval_minutes} 分钟</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">历史命中</span>
            <span>{summary.detections_total} 条</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">最近领取</span>
            <span>{recentClaimed} 次</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">待处理领取</span>
            <span>{summary.manual_claim_queue_count} 个</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">手动领取</span>
            <span>
              <span className={`status-badge ${summary.manual_claim_ready ? 'status-badge--running' : 'status-badge--error'}`}>
                {manualClaimReadinessLabel(summary)}
              </span>
              {!summary.manual_claim_ready && manualClaimBlockers.length > 0 && (
                <>
                  <span> / </span>
                  <span>{manualClaimBlockers.map(manualClaimBlockerLabel).join('、')}</span>
                </>
              )}
            </span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">推送失败</span>
            <span>{summary.push_failed_count} 条</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">领取失败</span>
            <span>{summary.claim_failed_count} 条</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">风控阻断</span>
            <span>{summary.risk_blocked_count} 条</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">最近扫描错误</span>
            <span>{summary.latest_scan_error || '--'}</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">最近领取事件</span>
            <span>
              {summary.latest_claim_event
                ? statusLabel(summary.latest_claim_event.status || summary.latest_claim_event.event_type)
                : '--'}
            </span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">CDKey gate</span>
            <span>
              {gateLabel(summary.gate.decision)}
              {summary.gate.has_live_har ? ' / live HAR 已验证' : ' / live HAR 未验证'}
            </span>
          </div>
        </div>
      </div>

      <div className="section">
        <h2>运行事件</h2>
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>类型</th>
                <th>来源</th>
                <th>状态</th>
                <th>标题</th>
                <th>详情</th>
              </tr>
            </thead>
            <tbody>
              {operatorEvents.map((event) => (
                <tr key={event.id}>
                  <td className="td-nowrap">{formatTime(event.at)}</td>
                  <td>{event.kind}</td>
                  <td>{event.source_key || '--'}</td>
                  <td>{eventStatusLabel(event.status)}</td>
                  <td>
                    {event.url ? (
                      <a href={event.url} target="_blank" rel="noreferrer">
                        {event.title}
                      </a>
                    ) : event.title}
                  </td>
                  <td>{event.detail || '--'}</td>
                </tr>
              ))}
              {operatorEvents.length === 0 && (
                <tr><td colSpan={6} className="td-muted">暂无运行事件</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="section">
        <h2>配置</h2>
        <div className="form-section">
          <label className="form-checkbox">
            <input
              type="checkbox"
              checked={settings.enabled}
              disabled={!canEdit}
              onChange={(e) => update('enabled', e.target.checked)}
            />
            启用 CDKey 监控
          </label>

          <div className="form-grid">
            <div className="form-group">
              <label className="form-label" htmlFor="cdkey-sources">扫描源</label>
              <input
                id="cdkey-sources"
                className="form-input"
                value={settings.sources}
                disabled={!canEdit}
                onChange={(e) => update('sources', e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="cdkey-scan-interval">扫描周期（分钟）</label>
              <input
                id="cdkey-scan-interval"
                type="number"
                min={1}
                className="form-input"
                value={settings.scan_interval_minutes}
                disabled={!canEdit}
                onChange={(e) => updateNumber('scan_interval_minutes', e.target.value)}
              />
              <span className="form-help">{settings.cadence_note}</span>
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="cdkey-mode">模式</label>
              <select
                id="cdkey-mode"
                className="form-input"
                value={settings.mode}
                disabled={!canEdit}
                onChange={(e) => update('mode', e.target.value as CDKeySettings['mode'])}
              >
                <option value="push_only">只推送</option>
                <option value="auto_claim">自动领取</option>
              </select>
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="cdkey-daily-limit">每日领取上限</label>
              <input
                id="cdkey-daily-limit"
                type="number"
                min={0}
                className="form-input"
                value={settings.daily_claim_limit}
                disabled={!canEdit}
                onChange={(e) => updateNumber('daily_claim_limit', e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="cdkey-delay-min">领取延迟下限（秒）</label>
              <input
                id="cdkey-delay-min"
                type="number"
                min={0}
                className="form-input"
                value={settings.claim_delay_seconds_min}
                disabled={!canEdit}
                onChange={(e) => updateNumber('claim_delay_seconds_min', e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="cdkey-delay-max">领取延迟上限（秒）</label>
              <input
                id="cdkey-delay-max"
                type="number"
                min={0}
                className="form-input"
                value={settings.claim_delay_seconds_max}
                disabled={!canEdit}
                onChange={(e) => updateNumber('claim_delay_seconds_max', e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="cdkey-dedup-hours">去重冷却（小时）</label>
              <input
                id="cdkey-dedup-hours"
                type="number"
                min={0}
                className="form-input"
                value={settings.dedup_cooldown_hours}
                disabled={!canEdit}
                onChange={(e) => updateNumber('dedup_cooldown_hours', e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="cdkey-failure-cooldown">失败冷却（分钟）</label>
              <input
                id="cdkey-failure-cooldown"
                type="number"
                min={0}
                className="form-input"
                value={settings.claim_failure_cooldown_minutes}
                disabled={!canEdit}
                onChange={(e) => updateNumber('claim_failure_cooldown_minutes', e.target.value)}
              />
            </div>
          </div>

          <label className="form-checkbox">
            <input
              type="checkbox"
              checked={settings.risk_acknowledged}
              disabled={!canEdit}
              onChange={(e) => update('risk_acknowledged', e.target.checked)}
            />
            我理解自动领取会产生站点侧动作
          </label>
        </div>
      </div>

      <div className="section">
        <h2>最近扫描</h2>
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>来源</th>
                <th>候选</th>
                <th>命中</th>
                <th>推送</th>
                <th>错误</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={`${run.task_key}-${run.run_at}`}>
                  <td className="td-nowrap">{formatTime(run.run_at)}</td>
                  <td>{run.source_key}</td>
                  <td>{run.candidate_count}</td>
                  <td>{run.detected_count}</td>
                  <td>{run.pushed_count}</td>
                  <td>{run.error || '--'}</td>
                </tr>
              ))}
              {runs.length === 0 && (
                <tr><td colSpan={6} className="td-muted">暂无扫描记录</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="section">
        <h2>最近领取事件</h2>
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>来源</th>
                <th>事件</th>
                <th>帖子</th>
                <th>摘要</th>
              </tr>
            </thead>
            <tbody>
              {claimEvents.map((event) => (
                <tr key={event.id}>
                  <td className="td-nowrap">{formatTime(event.event_at)}</td>
                  <td>{event.source}</td>
                  <td>{statusLabel(event.status || event.event_type)}</td>
                  <td>
                    {event.topic_url && event.topic_title ? (
                      <a href={event.topic_url} target="_blank" rel="noreferrer">
                        {event.topic_title}
                      </a>
                    ) : '--'}
                  </td>
                  <td>{event.summary || '--'}</td>
                </tr>
              ))}
              {claimEvents.length === 0 && (
                <tr><td colSpan={5} className="td-muted">暂无领取事件</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="section">
        <h2>历史</h2>
        <div className="form-grid" style={{ marginBottom: '1rem' }}>
          <div className="form-group">
            <label className="form-label" htmlFor="cdkey-filter-push-status">推送状态</label>
            <select
              id="cdkey-filter-push-status"
              className="form-input"
              value={filters.push_status}
              onChange={(e) => setFilters((prev) => ({ ...prev, push_status: e.target.value }))}
            >
              <option value="">全部</option>
              <option value="pending">待推送</option>
              <option value="pushed">已推送</option>
              <option value="push_failed">推送失败</option>
            </select>
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="cdkey-filter-claim-status">领取状态</label>
            <select
              id="cdkey-filter-claim-status"
              className="form-input"
              value={filters.claim_status}
              onChange={(e) => setFilters((prev) => ({ ...prev, claim_status: e.target.value }))}
            >
              <option value="">全部</option>
              <option value="not_attempted">未领取</option>
              <option value="claim_pending">领取中</option>
              <option value="claimed">已领取</option>
              <option value="claim_failed">领取失败</option>
              <option value="expired_or_unavailable">已过期</option>
              <option value="duplicate_or_already_claimed">已领过</option>
              <option value="blocked_by_risk_control">风控拦截</option>
            </select>
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="cdkey-filter-source">来源</label>
            <input
              id="cdkey-filter-source"
              className="form-input"
              value={filters.source_key}
              onChange={(e) => setFilters((prev) => ({ ...prev, source_key: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="cdkey-filter-query">搜索 CDKey</label>
            <input
              id="cdkey-filter-query"
              className="form-input"
              value={filters.q}
              onChange={(e) => setFilters((prev) => ({ ...prev, q: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <span className="form-label" aria-hidden="true">筛选</span>
            <button
              id="cdkey-filter-apply"
              type="button"
              className="btn"
              onClick={applyFilters}
            >
              应用筛选
            </button>
          </div>
        </div>
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>发现时间</th>
                <th>帖子</th>
                <th>领取链接</th>
                <th>来源</th>
                <th>位置</th>
                <th>推送</th>
                <th>领取</th>
              </tr>
            </thead>
            <tbody>
              {history.map((item) => (
                <tr key={item.id}>
                  <td className="td-nowrap">{formatTime(item.last_seen_at)}</td>
                  <td>
                    <a href={item.topic_url} target="_blank" rel="noreferrer">
                      {item.topic_title}
                    </a>
                  </td>
                  <td>
                    <a href={item.receive_url} target="_blank" rel="noreferrer">
                      {item.receive_uuid}
                    </a>
                  </td>
                  <td>{item.source_key}</td>
                  <td>{item.found_in}</td>
                  <td>{statusLabel(item.push_status)}</td>
                  <td title={item.claim_result_summary || undefined}>
                    {statusLabel(item.claim_status)}
                  </td>
                </tr>
              ))}
              {history.length === 0 && (
                <tr><td colSpan={7} className="td-muted">暂无 CDKey 命中</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
