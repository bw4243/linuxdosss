import { useState, useCallback } from 'react';
import { api, ApiRequestError } from '../../api/client';
import { useToast } from '../../components/Toast';
import { useAuth } from '../../auth/AuthProvider';
import { isOperator, isAdmin } from '../../auth/roles';
import { useFetch } from '../../hooks/useFetch';
import type { RecommendationsListResponse } from '../../types/recommendations';

function safeParseJson(raw: string): unknown {
  try {
    return JSON.parse(raw);
  } catch {
    return raw;
  }
}

function StatusBadge({ status }: { status: string }) {
  const classMap: Record<string, string> = {
    pending: 'status-badge--unknown',
    accepted: 'status-badge--running',
    dismissed: 'status-badge--stopped',
  };
  const labelMap: Record<string, string> = {
    pending: '待处理',
    accepted: '已采纳',
    dismissed: '已忽略',
  };
  return (
    <span className={`status-badge ${classMap[status] || 'status-badge--unknown'}`}>
      {labelMap[status] || status}
    </span>
  );
}

export function RecommendationsPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canOperate = user ? isOperator(user.role) : false;
  const canAdmin = user ? isAdmin(user.role) : false;

  const { data, loading, error, refetch } = useFetch<RecommendationsListResponse>(
    () => api.get<RecommendationsListResponse>('/admin/recommendations?status=pending&limit=50'),
  );

  const [refreshing, setRefreshing] = useState(false);

  const handleRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await api.post('/admin/recommendations/refresh');
      showToast('success', '推荐已刷新');
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '刷新失败');
      }
    } finally {
      setRefreshing(false);
    }
  }, [showToast, refetch]);

  const handleAccept = useCallback(async (id: string) => {
    try {
      await api.post(`/admin/recommendations/${id}/accept`);
      showToast('success', '推荐已采纳');
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '操作失败');
      }
    }
  }, [showToast, refetch]);

  const handleDismiss = useCallback(async (id: string) => {
    try {
      await api.post(`/admin/recommendations/${id}/dismiss`);
      showToast('success', '推荐已忽略');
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
        <h1>智能推荐</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="page">
        <h1>智能推荐</h1>
        <div className="error-state">{error}</div>
      </div>
    );
  }

  // Feature flag check
  if (data && !data.enabled) {
    return (
      <div className="page">
        <div className="page-header">
          <h1>智能推荐</h1>
        </div>
        <div className="empty-state">
          <p>功能未启用</p>
          <p className="td-muted">请在系统设置中启用 recommendations 功能。</p>
        </div>
      </div>
    );
  }

  const recommendations = data?.items ?? [];

  return (
    <div className="page">
      <div className="page-header">
        <h1>智能推荐</h1>
        {canAdmin && (
          <button className="btn btn--primary" onClick={handleRefresh} disabled={refreshing}>
            {refreshing ? '刷新中...' : '刷新推荐'}
          </button>
        )}
      </div>

      <div className="section">
        {recommendations.length === 0 ? (
          <div className="empty-state">暂无推荐</div>
        ) : (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>标题</th>
                  <th>理由</th>
                  <th>配置</th>
                  <th>证据</th>
                  <th>状态</th>
                  <th>创建时间</th>
                  {canOperate && <th>操作</th>}
                </tr>
              </thead>
              <tbody>
                {recommendations.map((r) => (
                  <tr key={r.id}>
                    <td className="td-bold">{r.suggested_name}</td>
                    <td>{r.rationale}</td>
                    <td className="td-muted">{JSON.stringify(safeParseJson(r.payload_json))}</td>
                    <td className="td-muted">{JSON.stringify(safeParseJson(r.evidence_json))}</td>
                    <td><StatusBadge status={r.status} /></td>
                    <td className="td-nowrap">{new Date(r.created_at).toLocaleString('zh-CN')}</td>
                    {canOperate && (
                      <td>
                        {r.status === 'pending' && (
                          <div className="btn-group">
                            <button
                              className="btn btn--small btn--primary"
                              onClick={() => handleAccept(String(r.id))}
                            >
                              采纳
                            </button>
                            <button
                              className="btn btn--small btn--secondary"
                              onClick={() => handleDismiss(String(r.id))}
                            >
                              忽略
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
    </div>
  );
}
