import { useState, useCallback } from 'react';
import { api, ApiRequestError } from '../../api/client';
import { useToast } from '../../components/Toast';
import { useFetch } from '../../hooks/useFetch';
import type { LLMMetricsResponse, LLMRecentResponse } from '../../types/admin';

const SENSITIVE_PATTERNS = /key|secret|password|token|webhook/i;

interface LLMConfig {
  backend: string;
  model: string;
  temperature: number;
  timeout_seconds: number;
  relevance_threshold: number;
  batch_size: number;
  interest_prompt: string;
  api_key: string;
  base_url?: string | null;
  [key: string]: unknown;
}

export function LLMPage() {
  const { showToast } = useToast();

  const { data: config, loading: configLoading, error: configError, refetch: refetchConfig } =
    useFetch<LLMConfig>(() => api.get<LLMConfig>('/admin/llm-config'));

  const { data: metrics, loading: metricsLoading } =
    useFetch<LLMMetricsResponse>(() => api.get<LLMMetricsResponse>('/watch/llm/metrics?granularity=day'));

  const { data: recent, loading: recentLoading } =
    useFetch<LLMRecentResponse>(() => api.get<LLMRecentResponse>('/watch/llm/recent'));

  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<Record<string, string>>({});
  const [changedFields, setChangedFields] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);

  const startEdit = () => {
    if (!config) return;
    const f: Record<string, string> = {};
    for (const [k, v] of Object.entries(config)) {
      f[k] = SENSITIVE_PATTERNS.test(k) ? '' : String(v ?? '');
    }
    setForm(f);
    setChangedFields(new Set());
    setEditing(true);
  };

  const cancelEdit = () => {
    setEditing(false);
    setForm({});
    setChangedFields(new Set());
  };

  const handleChange = (field: string, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
    setChangedFields((prev) => new Set(prev).add(field));
  };

  const handleSave = useCallback(async () => {
    setSaving(true);
    try {
      const body: Record<string, unknown> = {};
      for (const field of changedFields) {
        const val = form[field];
        // Try to parse numbers
        if (field === 'temperature' || field === 'timeout_seconds' || field === 'relevance_threshold') {
          body[field] = Number(val);
        } else if (field === 'batch_size') {
          body[field] = parseInt(val, 10);
        } else {
          body[field] = val;
        }
      }
      await api.put('/admin/llm-config', body);
      showToast('success', 'LLM 配置已保存');
      cancelEdit();
      refetchConfig();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '保存失败');
      }
    } finally {
      setSaving(false);
    }
  }, [form, changedFields, showToast, refetchConfig]);

  if (configLoading) {
    return (
      <div className="page">
        <h1>LLM 配置</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  if (configError) {
    return (
      <div className="page">
        <h1>LLM 配置</h1>
        <div className="error-state">{configError}</div>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-header">
        <h1>LLM 配置</h1>
        {!editing && (
          <button className="btn btn--primary" onClick={startEdit}>编辑配置</button>
        )}
      </div>

      {/* Config Section */}
      <div className="section">
        <h2>当前配置</h2>
        {editing ? (
          <div className="form-grid">
            {Object.keys(form).map((field) => (
              <div key={field} className="form-group">
                <label className="form-label">{field}</label>
                <input
                  type={SENSITIVE_PATTERNS.test(field) ? 'password' : 'text'}
                  className="form-input"
                  value={form[field]}
                  onChange={(e) => handleChange(field, e.target.value)}
                  placeholder={SENSITIVE_PATTERNS.test(field) ? '(未修改则保持原值)' : ''}
                />
              </div>
            ))}
            <div className="form-actions">
              <button className="btn btn--secondary" onClick={cancelEdit} disabled={saving}>取消</button>
              <button className="btn btn--primary" onClick={handleSave} disabled={saving || changedFields.size === 0}>
                {saving ? '保存中...' : '保存'}
              </button>
            </div>
          </div>
        ) : (
          <div className="table-wrapper">
            <table className="data-table">
              <tbody>
                {config && Object.entries(config).map(([k, v]) => (
                  <tr key={k}>
                    <td className="td-bold">{k}</td>
                    <td className="td-muted">{SENSITIVE_PATTERNS.test(k) ? '***' : String(v ?? '--')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Metrics Section */}
      <div className="section">
        <h2>用量指标（日）</h2>
        {metricsLoading ? (
          <div className="card-loading"><div className="loading-spinner" /></div>
        ) : metrics && metrics.buckets.length > 0 ? (
          <div className="metrics-cards">
            {(() => {
              const totals = metrics.buckets.reduce(
                (acc, bucket) => ({
                  calls: acc.calls + bucket.calls,
                  success: acc.success + bucket.success_count,
                  fail: acc.fail + bucket.fail_count,
                  tokens: acc.tokens + bucket.total_tokens,
                  latencyWeighted: acc.latencyWeighted + bucket.avg_latency_ms * bucket.calls,
                  judgeCount: acc.judgeCount + bucket.judge_count,
                }),
                { calls: 0, success: 0, fail: 0, tokens: 0, latencyWeighted: 0, judgeCount: 0 },
              );
              const avgLatency = totals.calls > 0 ? totals.latencyWeighted / totals.calls : 0;
              const successRate = totals.calls > 0 ? totals.success / totals.calls : 0;
              return (
                <>
            <div className="metric-card">
              <span className="metric-card__label">总 Token</span>
              <span className="metric-card__value">{totals.tokens.toLocaleString()}</span>
            </div>
            <div className="metric-card">
              <span className="metric-card__label">平均延迟</span>
              <span className="metric-card__value">{avgLatency.toFixed(0)} ms</span>
            </div>
            <div className="metric-card">
              <span className="metric-card__label">成功率</span>
              <span className="metric-card__value">{(successRate * 100).toFixed(1)}%</span>
            </div>
            <div className="metric-card">
              <span className="metric-card__label">失败调用</span>
              <span className="metric-card__value">{totals.fail}</span>
            </div>
            <div className="metric-card">
              <span className="metric-card__label">判定条目</span>
              <span className="metric-card__value">{totals.judgeCount}</span>
            </div>
            {metrics.budget_remaining != null && (
              <div className="metric-card">
                <span className="metric-card__label">剩余预算</span>
                <span className="metric-card__value">{metrics.budget_remaining.toLocaleString()}</span>
              </div>
            )}
                </>
              );
            })()}
          </div>
        ) : (
          <div className="empty-state">暂无指标数据</div>
        )}
      </div>

      {/* Recent Telemetry */}
      <div className="section">
        <h2>最近调用</h2>
        {recentLoading ? (
          <div className="card-loading"><div className="loading-spinner" /></div>
        ) : recent && recent.entries.length > 0 ? (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>模型</th>
                  <th>Token</th>
                  <th>延迟(ms)</th>
                  <th>状态</th>
                  <th>错误</th>
                </tr>
              </thead>
              <tbody>
                {recent.entries.map((entry) => (
                  <tr key={entry.id}>
                    <td className="td-nowrap">{new Date(entry.timestamp).toLocaleString('zh-CN')}</td>
                    <td>{entry.model}</td>
                    <td>{entry.total_tokens ?? '--'}</td>
                    <td>{entry.latency_ms ?? '--'}</td>
                    <td>
                      <span className={`status-badge ${entry.success ? 'status-badge--running' : 'status-badge--error'}`}>
                        {entry.success ? 'success' : 'failed'}
                      </span>
                    </td>
                    <td className="td-muted">{entry.error_kind || '--'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty-state">暂无调用记录</div>
        )}
      </div>
    </div>
  );
}
