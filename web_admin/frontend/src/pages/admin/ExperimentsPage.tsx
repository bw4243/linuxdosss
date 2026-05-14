import { useState, useCallback } from 'react';
import { api, ApiRequestError } from '../../api/client';
import { useToast } from '../../components/Toast';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { useAuth } from '../../auth/AuthProvider';
import { isOperator, isAdmin } from '../../auth/roles';
import { useFetch } from '../../hooks/useFetch';
import type {
  Experiment,
  ExperimentsListResponse,
  ExperimentSummary,
  AdoptPreview,
} from '../../types/experiments';

function StatusBadge({ status }: { status: string }) {
  const classMap: Record<string, string> = {
    draft: 'status-badge--unknown',
    running: 'status-badge--running',
    stopped: 'status-badge--stopped',
    adopted_a: 'status-badge--running',
    adopted_b: 'status-badge--running',
    discarded: 'status-badge--error',
  };
  const labelMap: Record<string, string> = {
    draft: '草稿',
    running: '运行中',
    stopped: '已停止',
    adopted_a: '已采纳 A',
    adopted_b: '已采纳 B',
    discarded: '已丢弃',
  };
  return (
    <span className={`status-badge ${classMap[status] || 'status-badge--unknown'}`}>
      {labelMap[status] || status}
    </span>
  );
}

export function ExperimentsPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canOperate = user ? isOperator(user.role) : false;
  const canAdmin = user ? isAdmin(user.role) : false;

  const { data, loading, error, refetch } = useFetch<ExperimentsListResponse>(
    () => api.get<ExperimentsListResponse>('/admin/experiments'),
  );

  const [detailId, setDetailId] = useState<number | null>(null);
  const [summary, setSummary] = useState<ExperimentSummary | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);

  // Adopt flow
  const [adoptTarget, setAdoptTarget] = useState<{ id: number; variant: 'a' | 'b' } | null>(null);
  const [adoptPreview, setAdoptPreview] = useState<AdoptPreview | null>(null);
  const [adoptLoading, setAdoptLoading] = useState(false);

  // Discard flow
  const [discardTarget, setDiscardTarget] = useState<number | null>(null);
  const [discardLoading, setDiscardLoading] = useState(false);

  const loadDetail = useCallback(async (id: number) => {
    setDetailId(id);
    setSummaryLoading(true);
    setSummary(null);
    try {
      const s = await api.get<ExperimentSummary>(`/admin/experiments/${id}/summary`);
      setSummary(s);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      }
    } finally {
      setSummaryLoading(false);
    }
  }, [showToast]);

  const closeDetail = () => {
    setDetailId(null);
    setSummary(null);
  };

  const handleStart = useCallback(async (id: number) => {
    try {
      await api.post(`/admin/experiments/${id}/start`);
      showToast('success', '实验已启动');
      refetch();
      if (detailId === id) loadDetail(id);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '启动失败');
      }
    }
  }, [showToast, refetch, detailId, loadDetail]);

  const handleStop = useCallback(async (id: number) => {
    try {
      await api.post(`/admin/experiments/${id}/stop`);
      showToast('success', '实验已停止');
      refetch();
      if (detailId === id) loadDetail(id);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '停止失败');
      }
    }
  }, [showToast, refetch, detailId, loadDetail]);

  const startAdopt = useCallback(async (id: number, variant: 'a' | 'b') => {
    setAdoptLoading(true);
    try {
      const preview = await api.get<AdoptPreview>(
        `/admin/experiments/${id}/adopt-preview?variant=${variant}`,
      );
      setAdoptTarget({ id, variant });
      setAdoptPreview(preview);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '获取预览失败');
      }
    } finally {
      setAdoptLoading(false);
    }
  }, [showToast]);

  const confirmAdopt = useCallback(async () => {
    if (!adoptTarget) return;
    setAdoptLoading(true);
    try {
      await api.post(`/admin/experiments/${adoptTarget.id}/adopt`, { variant: adoptTarget.variant });
      showToast('success', `已采纳变体 ${adoptTarget.variant.toUpperCase()}`);
      setAdoptTarget(null);
      setAdoptPreview(null);
      refetch();
      if (detailId === adoptTarget.id) loadDetail(adoptTarget.id);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '采纳失败');
      }
    } finally {
      setAdoptLoading(false);
    }
  }, [adoptTarget, showToast, refetch, detailId, loadDetail]);

  const confirmDiscard = useCallback(async () => {
    if (!discardTarget) return;
    setDiscardLoading(true);
    try {
      await api.post(`/admin/experiments/${discardTarget}/discard`);
      showToast('success', '实验已丢弃');
      setDiscardTarget(null);
      refetch();
      if (detailId === discardTarget) closeDetail();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '丢弃失败');
      }
    } finally {
      setDiscardLoading(false);
    }
  }, [discardTarget, showToast, refetch, detailId]);

  if (loading) {
    return (
      <div className="page">
        <h1>实验管理</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="page">
        <h1>实验管理</h1>
        <div className="error-state">{error}</div>
      </div>
    );
  }

  // Feature flag check
  if (data && !data.enabled) {
    return (
      <div className="page">
        <div className="page-header">
          <h1>实验管理</h1>
        </div>
        <div className="empty-state">
          <p>功能未启用</p>
          <p className="td-muted">请在系统设置中启用 experiments 功能。</p>
        </div>
      </div>
    );
  }

  const experiments = data?.items ?? [];

  return (
    <div className="page">
      <div className="page-header">
        <h1>实验管理</h1>
      </div>

      {/* Detail View */}
      {detailId && (
        <ExperimentDetail
          detailId={detailId}
          summary={summary}
          summaryLoading={summaryLoading}
          canOperate={canOperate}
          canAdmin={canAdmin}
          onClose={closeDetail}
          onStart={handleStart}
          onStop={handleStop}
          onAdopt={startAdopt}
          onDiscard={(id) => setDiscardTarget(id)}
          adoptLoading={adoptLoading}
        />
      )}

      {/* List */}
      {!detailId && (
        <div className="section">
          {experiments.length === 0 ? (
            <div className="empty-state">暂无实验</div>
          ) : (
            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>名称</th>
                    <th>规则</th>
                    <th>状态</th>
                    <th>流量 A</th>
                    <th>变体配置</th>
                    <th>创建时间</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {experiments.map((exp) => (
                    <tr key={exp.id}>
                      <td>
                        <button className="btn-link" onClick={() => loadDetail(exp.id)}>
                          {exp.name}
                        </button>
                      </td>
                      <td className="td-muted">{exp.rule_name}</td>
                      <td><StatusBadge status={exp.status} /></td>
                      <td>{(exp.traffic_split * 100).toFixed(0)}%</td>
                      <td className="td-muted">
                        A: {exp.variant_a_payload.slice(0, 48)}
                        <br />
                        B: {exp.variant_b_payload.slice(0, 48)}
                      </td>
                      <td className="td-nowrap">{new Date(exp.created_at).toLocaleString('zh-CN')}</td>
                      <td>
                        <ExperimentActions
                          exp={exp}
                          canOperate={canOperate}
                          canAdmin={canAdmin}
                          onStart={handleStart}
                          onStop={handleStop}
                          onAdopt={startAdopt}
                          onDiscard={(id) => setDiscardTarget(id)}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Adopt Confirmation */}
      <ConfirmDialog
        open={adoptTarget !== null && adoptPreview !== null}
        title={`采纳变体 ${adoptTarget?.variant.toUpperCase()}`}
        message={adoptPreview
          ? `以下字段将被修改：\n\n${Object.entries(adoptPreview.fields_that_will_change)
              .map(([k, v]) => `${k}: ${JSON.stringify(v.from)} → ${JSON.stringify(v.to)}`)
              .join('\n')}`
          : '加载中...'}
        confirmLabel="确认采纳"
        loading={adoptLoading}
        onConfirm={confirmAdopt}
        onCancel={() => { setAdoptTarget(null); setAdoptPreview(null); }}
      />

      {/* Discard Confirmation */}
      <ConfirmDialog
        open={discardTarget !== null}
        title="丢弃实验"
        message="确定丢弃此实验？此操作不可撤销。"
        confirmLabel="丢弃"
        danger
        loading={discardLoading}
        onConfirm={confirmDiscard}
        onCancel={() => setDiscardTarget(null)}
      />
    </div>
  );
}

// --- Sub-components ---

interface ExperimentActionsProps {
  exp: Experiment;
  canOperate: boolean;
  canAdmin: boolean;
  onStart: (id: number) => void;
  onStop: (id: number) => void;
  onAdopt: (id: number, variant: 'a' | 'b') => void;
  onDiscard: (id: number) => void;
}

function ExperimentActions({ exp, canOperate, canAdmin, onStart, onStop, onAdopt, onDiscard }: ExperimentActionsProps) {
  return (
    <div className="btn-group">
      {canOperate && exp.status === 'draft' && (
        <button className="btn btn--small btn--primary" onClick={() => onStart(exp.id)}>启动</button>
      )}
      {canOperate && exp.status === 'running' && (
        <button className="btn btn--small btn--secondary" onClick={() => onStop(exp.id)}>停止</button>
      )}
      {canAdmin && exp.status === 'stopped' && (
        <>
          <button className="btn btn--small btn--primary" onClick={() => onAdopt(exp.id, 'a')}>采纳 A</button>
          <button className="btn btn--small btn--primary" onClick={() => onAdopt(exp.id, 'b')}>采纳 B</button>
          <button className="btn btn--small btn--danger" onClick={() => onDiscard(exp.id)}>丢弃</button>
        </>
      )}
    </div>
  );
}

interface ExperimentDetailProps {
  detailId: number;
  summary: ExperimentSummary | null;
  summaryLoading: boolean;
  canOperate: boolean;
  canAdmin: boolean;
  onClose: () => void;
  onStart: (id: number) => void;
  onStop: (id: number) => void;
  onAdopt: (id: number, variant: 'a' | 'b') => void;
  onDiscard: (id: number) => void;
  adoptLoading: boolean;
}

function ExperimentDetail({
  detailId,
  summary,
  summaryLoading,
  canOperate,
  canAdmin,
  onClose,
  onStart,
  onStop,
  onAdopt,
  onDiscard,
}: ExperimentDetailProps) {
  if (summaryLoading) {
    return (
      <div className="section">
        <button className="btn btn--secondary" onClick={onClose}>← 返回列表</button>
        <div className="card-loading" style={{ marginTop: '1rem' }}><div className="loading-spinner" /></div>
      </div>
    );
  }

  if (!summary) {
    return (
      <div className="section">
        <button className="btn btn--secondary" onClick={onClose}>← 返回列表</button>
        <div className="empty-state">无法加载实验详情</div>
      </div>
    );
  }

  return (
    <div className="section">
      <div className="page-header">
        <button className="btn btn--secondary" onClick={onClose}>← 返回列表</button>
        <div className="btn-group">
          {canOperate && summary.status === 'draft' && (
            <button className="btn btn--primary" onClick={() => onStart(detailId)}>启动</button>
          )}
          {canOperate && summary.status === 'running' && (
            <button className="btn btn--secondary" onClick={() => onStop(detailId)}>停止</button>
          )}
          {canAdmin && summary.status === 'stopped' && (
            <>
              <button className="btn btn--primary" onClick={() => onAdopt(detailId, 'a')}>采纳 A</button>
              <button className="btn btn--primary" onClick={() => onAdopt(detailId, 'b')}>采纳 B</button>
              <button className="btn btn--danger" onClick={() => onDiscard(detailId)}>丢弃</button>
            </>
          )}
        </div>
      </div>

      <h2>{summary.name}</h2>
      <p>
        <StatusBadge status={summary.status} />
        {summary.winner && <span style={{ marginLeft: '0.5rem' }}>胜出: 变体 {summary.winner.toUpperCase()}</span>}
        {summary.leading_variant && <span className="td-muted" style={{ marginLeft: '0.5rem' }}>领先: {summary.leading_variant.toUpperCase()}（{summary.lead_reason}）</span>}
      </p>
      <p className="td-muted">
        规则: {summary.rule_name} · 样本充足: {summary.sample_size_sufficient ? '是' : '否'}
        {summary.warnings.length > 0 ? ` · 警告: ${summary.warnings.join(', ')}` : ''}
      </p>

      {/* Metrics comparison */}
      <div className="metrics-cards" style={{ marginTop: '1rem' }}>
        <div className="metric-card">
          <span className="metric-card__label">变体 A - 命中数</span>
          <span className="metric-card__value">{summary.variant_a.hits}</span>
        </div>
        <div className="metric-card">
          <span className="metric-card__label">变体 B - 命中数</span>
          <span className="metric-card__value">{summary.variant_b.hits}</span>
        </div>
        <div className="metric-card">
          <span className="metric-card__label">变体 A - 精确率</span>
          <span className="metric-card__value">{(summary.variant_a.precision * 100).toFixed(1)}%</span>
        </div>
        <div className="metric-card">
          <span className="metric-card__label">变体 B - 精确率</span>
          <span className="metric-card__value">{(summary.variant_b.precision * 100).toFixed(1)}%</span>
        </div>
        <div className="metric-card">
          <span className="metric-card__label">变体 A - 曝光</span>
          <span className="metric-card__value">{summary.variant_a.exposures}</span>
        </div>
        <div className="metric-card">
          <span className="metric-card__label">变体 B - 曝光</span>
          <span className="metric-card__value">{summary.variant_b.exposures}</span>
        </div>
        <div className="metric-card">
          <span className="metric-card__label">变体 A - 命中率</span>
          <span className="metric-card__value">{(summary.variant_a.hit_rate * 100).toFixed(1)}%</span>
        </div>
        <div className="metric-card">
          <span className="metric-card__label">变体 B - 命中率</span>
          <span className="metric-card__value">{(summary.variant_b.hit_rate * 100).toFixed(1)}%</span>
        </div>
        <div className="metric-card">
          <span className="metric-card__label">精确率差值</span>
          <span className="metric-card__value">{(summary.precision_delta * 100).toFixed(1)}%</span>
        </div>
        <div className="metric-card">
          <span className="metric-card__label">命中率差值</span>
          <span className="metric-card__value">{(summary.hit_rate_delta * 100).toFixed(1)}%</span>
        </div>
      </div>
    </div>
  );
}
