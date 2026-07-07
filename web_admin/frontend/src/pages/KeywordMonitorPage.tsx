import { useCallback, useEffect, useState } from 'react';
import { api, ApiRequestError } from '../api/client';
import {
  fetchOperatorEventsByKinds,
  KEYWORD_OPERATOR_EVENT_KINDS,
} from '../api/watchOperator';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import { useToast } from '../components/Toast';
import type {
  KeywordFeedbackSummary,
  OperatorEvent,
} from '../types/watchOperator';

interface KeywordFeedbackFilters {
  rule_name: string;
  source_key: string;
  judge_status: string;
}

function formatTime(value: string | null | undefined): string {
  if (!value) return '--';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '--';
  return date.toLocaleString('zh-CN');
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

function buildKeywordFeedbackUrl(filters: KeywordFeedbackFilters): string {
  const params = new URLSearchParams();
  if (filters.rule_name.trim()) params.set('rule_name', filters.rule_name.trim());
  if (filters.source_key.trim()) params.set('source_key', filters.source_key.trim());
  if (filters.judge_status) params.set('judge_status', filters.judge_status);
  const query = params.toString();
  return query
    ? `/watch/operator/keyword-feedback-summary?${query}`
    : '/watch/operator/keyword-feedback-summary';
}

export function KeywordMonitorPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canSubmitFeedback = isOperator(user?.role ?? null);
  const [operatorEvents, setOperatorEvents] = useState<OperatorEvent[]>([]);
  const [keywordSummary, setKeywordSummary] = useState<KeywordFeedbackSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reviewingHitIds, setReviewingHitIds] = useState<Set<number>>(() => new Set());
  const [refreshToken, setRefreshToken] = useState(0);
  const [filters, setFilters] = useState<KeywordFeedbackFilters>({
    rule_name: '',
    source_key: '',
    judge_status: '',
  });
  const [appliedFilters, setAppliedFilters] = useState<KeywordFeedbackFilters>({
    rule_name: '',
    source_key: '',
    judge_status: '',
  });
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [operatorEventsResp, keywordSummaryResp] = await Promise.all([
        fetchOperatorEventsByKinds(KEYWORD_OPERATOR_EVENT_KINDS),
        api.get<KeywordFeedbackSummary>(buildKeywordFeedbackUrl(appliedFilters)),
      ]);
      setOperatorEvents(operatorEventsResp);
      setKeywordSummary(keywordSummaryResp);
    } catch (err) {
      setKeywordSummary(null);
      setOperatorEvents([]);
      setError('加载关键字监控失败');
      showToast('error', '加载关键字监控失败', {
        detail: err instanceof ApiRequestError ? err.detail : undefined,
        requestId: err instanceof ApiRequestError ? err.requestId : undefined,
      });
    } finally {
      setLoading(false);
    }
  }, [appliedFilters, showToast]);

  useEffect(() => { load(); }, [load, refreshToken]);

  const applyFilters = () => {
    setAppliedFilters({ ...filters });
  };

  const submitFeedback = async (hitId: number, label: 'good' | 'bad') => {
    setReviewingHitIds((prev) => {
      const next = new Set(prev);
      next.add(hitId);
      return next;
    });
    try {
      await api.post(`/watch/hits/${hitId}/feedback`, { label });
      showToast('success', `反馈已提交：${label === 'good' ? '有效' : '误报'}`);
      setRefreshToken((prev) => prev + 1);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, {
          detail: err.detail,
          requestId: err.requestId,
        });
      } else {
        showToast('error', '反馈提交失败');
      }
    } finally {
      setReviewingHitIds((prev) => {
        const next = new Set(prev);
        next.delete(hitId);
        return next;
      });
    }
  };

  if (loading) {
    return (
      <div className="page">
        <h1>关键字监控</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  if (error || !keywordSummary) {
    return (
      <div className="page">
        <h1>关键字监控</h1>
        <div className="error-alert">
          <p>{error || '暂无关键字监控数据'}</p>
          <button className="btn-retry" onClick={load}>重试</button>
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>关键字监控</h1>
          <p className="page-subtitle">查看 Watch 关键字运行事件、反馈队列和疑似漏报。</p>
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
        <h2>关键字反馈</h2>
        <div className="form-grid" style={{ marginBottom: '1rem' }}>
          <div className="form-group">
            <label className="form-label" htmlFor="keyword-feedback-rule">规则名</label>
            <input
              id="keyword-feedback-rule"
              className="form-input"
              value={filters.rule_name}
              onChange={(e) => setFilters((prev) => ({
                ...prev,
                rule_name: e.target.value,
              }))}
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="keyword-feedback-source">关键字来源</label>
            <input
              id="keyword-feedback-source"
              className="form-input"
              value={filters.source_key}
              onChange={(e) => setFilters((prev) => ({
                ...prev,
                source_key: e.target.value,
              }))}
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="keyword-feedback-judge">判定状态</label>
            <select
              id="keyword-feedback-judge"
              className="form-input"
              value={filters.judge_status}
              onChange={(e) => setFilters((prev) => ({
                ...prev,
                judge_status: e.target.value,
              }))}
            >
              <option value="">全部</option>
              <option value="approved">approved</option>
              <option value="rejected">rejected</option>
              <option value="skipped_no_content">skipped_no_content</option>
              <option value="fail_open_timeout">fail_open_timeout</option>
            </select>
          </div>
          <div className="form-group">
            <span className="form-label" aria-hidden="true">筛选</span>
            <button type="button" className="btn" onClick={applyFilters}>
              应用反馈筛选
            </button>
          </div>
        </div>

        <div className="status-detail" style={{ marginBottom: '1rem' }}>
          <div className="status-detail__row">
            <span className="status-detail__label">有效反馈</span>
            <span>{keywordSummary.good} 条</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">误报反馈</span>
            <span>{keywordSummary.bad} 条</span>
          </div>
          <div className="status-detail__row">
            <span className="status-detail__label">待反馈命中</span>
            <span>{keywordSummary.unreviewed} 条</span>
          </div>
        </div>

        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>规则</th>
                <th>来源</th>
                <th>命中</th>
                <th>判定</th>
                {canSubmitFeedback && <th>操作</th>}
              </tr>
            </thead>
            <tbody>
              {keywordSummary.unreviewed_hits.map((hit) => (
                <tr key={hit.id}>
                  <td className="td-nowrap">{formatTime(hit.last_seen_at)}</td>
                  <td>{hit.rule_name}</td>
                  <td>{hit.source_key}</td>
                  <td><a href={`/hits/${hit.id}`}>{hit.title}</a></td>
                  <td>{hit.judge_status || '--'}</td>
                  {canSubmitFeedback && (
                    <td>
                      <div className="btn-group">
                        <button
                          type="button"
                          className="btn btn--primary"
                          disabled={reviewingHitIds.has(hit.id)}
                          onClick={() => { void submitFeedback(hit.id, 'good'); }}
                        >
                          标为有效
                        </button>
                        <button
                          type="button"
                          className="btn btn--warning"
                          disabled={reviewingHitIds.has(hit.id)}
                          onClick={() => { void submitFeedback(hit.id, 'bad'); }}
                        >
                          标为误报
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
              {keywordSummary.unreviewed_hits.length === 0 && (
                <tr>
                  <td colSpan={canSubmitFeedback ? 6 : 5} className="td-muted">
                    暂无待反馈命中
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <h3 style={{ marginTop: '1rem' }}>疑似漏报</h3>
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>规则</th>
                <th>来源</th>
                <th>帖子</th>
                <th>阶段</th>
                <th>语义状态</th>
              </tr>
            </thead>
            <tbody>
              {keywordSummary.false_negative_candidates.map((item) => (
                <tr key={item.id}>
                  <td className="td-nowrap">{formatTime(item.created_at)}</td>
                  <td>{item.rule_name || '--'}</td>
                  <td>{item.source_key}</td>
                  <td>{item.title}</td>
                  <td>{item.stage} / {item.disposition}</td>
                  <td>{item.semantic_status || '--'}</td>
                </tr>
              ))}
              {keywordSummary.false_negative_candidates.length === 0 && (
                <tr><td colSpan={6} className="td-muted">暂无疑似漏报</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
