import { useState, useCallback } from 'react';
import { api, ApiRequestError } from '../../api/client';
import { useToast } from '../../components/Toast';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { useAuth } from '../../auth/AuthProvider';
import { isOperator } from '../../auth/roles';
import { useFetch } from '../../hooks/useFetch';
import type { AutotuneListResponse, AutotuneSuggestion } from '../../types/autotune';

function StatusBadge({ status }: { status: string }) {
  const classMap: Record<string, string> = {
    pending: 'status-badge--unknown',
    applied: 'status-badge--running',
    rejected: 'status-badge--stopped',
  };
  const labelMap: Record<string, string> = {
    pending: '待处理',
    applied: '已应用',
    rejected: '已拒绝',
  };
  return (
    <span className={`status-badge ${classMap[status] || 'status-badge--unknown'}`}>
      {labelMap[status] || status}
    </span>
  );
}

export function AutotunePage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canOperate = user ? isOperator(user.role) : false;

  const { data, loading, error, refetch } = useFetch<AutotuneListResponse>(
    () => api.get<AutotuneListResponse>('/admin/autotune/suggestions'),
  );

  const [generating, setGenerating] = useState(false);
  const [applyTarget, setApplyTarget] = useState<AutotuneSuggestion | null>(null);
  const [applying, setApplying] = useState(false);

  const handleGenerate = useCallback(async () => {
    setGenerating(true);
    try {
      await api.post('/admin/autotune/generate');
      showToast('success', '已生成新建议');
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '生成失败');
      }
    } finally {
      setGenerating(false);
    }
  }, [showToast, refetch]);

  const handleApply = useCallback(async () => {
    if (!applyTarget) return;
    setApplying(true);
    try {
      await api.post(`/admin/autotune/suggestions/${applyTarget.id}/apply`);
      showToast('success', '建议已应用');
      setApplyTarget(null);
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '应用失败');
      }
    } finally {
      setApplying(false);
    }
  }, [applyTarget, showToast, refetch]);

  const handleReject = useCallback(async (id: string) => {
    try {
      await api.post(`/admin/autotune/suggestions/${id}/reject`);
      showToast('success', '建议已拒绝');
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '操作失败');
      }
    }
  }, [showToast, refetch]);

  if (loading) {
    return (
      <div className="page">
        <h1>自动调优</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="page">
        <h1>自动调优</h1>
        <div className="error-state">{error}</div>
      </div>
    );
  }

  // Feature flag check
  if (data && !data.enabled) {
    return (
      <div className="page">
        <div className="page-header">
          <h1>自动调优</h1>
        </div>
        <div className="empty-state">
          <p>功能未启用</p>
          <p className="td-muted">请在系统设置中启用 autotune 功能。</p>
        </div>
      </div>
    );
  }

  const suggestions = data?.items ?? [];

  return (
    <div className="page">
      <div className="page-header">
        <h1>自动调优</h1>
        {canOperate && (
          <button className="btn btn--primary" onClick={handleGenerate} disabled={generating}>
            {generating ? '生成中...' : '生成建议'}
          </button>
        )}
      </div>

      <div className="section">
        {suggestions.length === 0 ? (
          <div className="empty-state">暂无调优建议</div>
        ) : (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>规则</th>
                  <th>描述</th>
                  <th>影响</th>
                  <th>状态</th>
                  <th>创建时间</th>
                  {canOperate && <th>操作</th>}
                </tr>
              </thead>
              <tbody>
                {suggestions.map((s) => (
                  <tr key={s.id}>
                    <td className="td-bold">{s.rule_name}</td>
                    <td>{s.action}: {s.current_value} → {s.suggested_value}</td>
                    <td className="td-muted">
                      precision={String(s.metrics.precision ?? '--')}, support={String(s.metrics.support ?? '--')}
                    </td>
                    <td><StatusBadge status={s.status} /></td>
                    <td className="td-nowrap">{new Date(s.created_at).toLocaleString('zh-CN')}</td>
                    {canOperate && (
                      <td>
                        {s.status === 'pending' && (
                          <div className="btn-group">
                            <button
                              className="btn btn--small btn--primary"
                              onClick={() => setApplyTarget(s)}
                            >
                              应用
                            </button>
                            <button
                              className="btn btn--small btn--danger"
                              onClick={() => handleReject(String(s.id))}
                            >
                              拒绝
                            </button>
                          </div>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ConfirmDialog
        open={applyTarget !== null}
        title="应用调优建议"
        message={applyTarget ? `确定应用此建议？\n\n规则: ${applyTarget.rule_name}\n动作: ${applyTarget.action}\n当前值: ${applyTarget.current_value}\n建议值: ${applyTarget.suggested_value}\n\n指标: ${JSON.stringify(applyTarget.metrics, null, 2)}` : ''}
        confirmLabel="应用"
        loading={applying}
        onConfirm={handleApply}
        onCancel={() => setApplyTarget(null)}
      />
    </div>
  );
}
