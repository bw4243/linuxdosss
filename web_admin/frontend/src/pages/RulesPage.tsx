import { useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useFetch } from '../hooks/useFetch';
import { useAuth } from '../auth/AuthProvider';
import { isOperator, isAdmin } from '../auth/roles';
import { api, ApiRequestError } from '../api/client';
import { useToast } from '../components/Toast';
import { ConfirmDialog } from '../components/ConfirmDialog';
import type { WatchRule } from '../types/rules';

function truncateKeywords(keywords: string[], maxLen: number = 40): string {
  if (!keywords || keywords.length === 0) return '--';
  const joined = keywords.join(', ');
  if (joined.length <= maxLen) return joined;
  return joined.slice(0, maxLen) + '…';
}

export function RulesPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const { showToast } = useToast();
  const { data, loading, error, refetch } = useFetch<WatchRule[]>(
    () => api.get<WatchRule[]>('/watch/rules'),
  );

  const [search, setSearch] = useState('');
  const [enabledOnly, setEnabledOnly] = useState(false);
  const [matchingMode, setMatchingMode] = useState('');
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);
  const [deleteLoading, setDeleteLoading] = useState(false);

  const canEdit = user ? isOperator(user.role) : false;
  const canDelete = user ? isAdmin(user.role) : false;

  const filtered = useMemo(() => {
    if (!data) return [];
    return data.filter((rule) => {
      if (enabledOnly && !rule.enabled) return false;
      if (matchingMode && rule.matching_mode !== matchingMode) return false;
      if (search) {
        const q = search.toLowerCase();
        const nameMatch = rule.name.toLowerCase().includes(q);
        const kwMatch = [
          ...rule.include_keywords,
          ...rule.exclude_keywords,
          ...rule.regex_patterns,
          ...rule.author_blacklist,
        ]
          .some((kw) => kw.toLowerCase().includes(q));
        if (!nameMatch && !kwMatch) return false;
      }
      return true;
    });
  }, [data, search, enabledOnly, matchingMode]);

  const matchingModes = useMemo(() => {
    if (!data) return [];
    return Array.from(new Set(data.map((rule) => rule.matching_mode).filter(Boolean))).sort();
  }, [data]);

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleteLoading(true);
    try {
      await api.delete(`/watch/rules/${encodeURIComponent(deleteTarget)}`);
      showToast('success', `规则 "${deleteTarget}" 已删除`);
      setDeleteTarget(null);
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '删除失败');
      }
    } finally {
      setDeleteLoading(false);
    }
  };

  return (
    <div className="page">
      <div className="page-header">
        <h1>规则列表</h1>
        {canEdit && (
          <button className="btn btn--primary" onClick={() => navigate('/rules/new')}>
            新建规则
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="filter-bar">
        <input
          type="text"
          className="filter-input"
          placeholder="搜索规则名称或关键词..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <label className="filter-toggle">
          <input
            type="checkbox"
            checked={enabledOnly}
            onChange={(e) => setEnabledOnly(e.target.checked)}
          />
          <span>仅显示启用</span>
        </label>
        <select
          className="filter-input"
          value={matchingMode}
          onChange={(e) => setMatchingMode(e.target.value)}
          aria-label="按匹配模式过滤"
        >
          <option value="">全部匹配模式</option>
          {matchingModes.map((mode) => (
            <option key={mode} value={mode}>{mode}</option>
          ))}
        </select>
      </div>

      {/* Content */}
      {loading ? (
        <div className="card-loading"><div className="loading-spinner" /></div>
      ) : error ? (
        <div className="error-alert">
          <p>{error}</p>
          <button className="btn-retry" onClick={refetch}>重试</button>
        </div>
      ) : filtered.length === 0 ? (
        <p className="empty-state">暂无数据</p>
      ) : (
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>名称</th>
                <th>状态</th>
                <th>匹配模式</th>
                <th>包含关键词</th>
                <th>排除关键词</th>
                <th>正则</th>
                <th>黑名单</th>
                <th>阈值</th>
                {(canEdit || canDelete) && <th>操作</th>}
              </tr>
            </thead>
            <tbody>
              {filtered.map((rule) => (
                <tr key={rule.name}>
                  <td className="td-bold">{rule.name}</td>
                  <td>
                    <span className={`status-badge ${rule.enabled ? 'status-badge--running' : 'status-badge--stopped'}`}>
                      {rule.enabled ? '启用' : '禁用'}
                    </span>
                  </td>
                  <td>{rule.matching_mode}</td>
                  <td className="td-muted">{truncateKeywords(rule.include_keywords)}</td>
                  <td className="td-muted">{truncateKeywords(rule.exclude_keywords)}</td>
                  <td className="td-muted">{truncateKeywords(rule.regex_patterns)}</td>
                  <td className="td-muted">{truncateKeywords(rule.author_blacklist)}</td>
                  <td>{rule.threshold ?? '--'}</td>
                  {(canEdit || canDelete) && (
                    <td className="td-actions">
                      {canEdit && (
                        <button
                          className="btn btn--small btn--secondary"
                          onClick={() => navigate(`/rules/${encodeURIComponent(rule.name)}/edit`)}
                        >
                          编辑
                        </button>
                      )}
                      {canDelete && (
                        <button
                          className="btn btn--small btn--danger"
                          onClick={() => setDeleteTarget(rule.name)}
                        >
                          删除
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="确认删除"
        message={`确定要删除规则 "${deleteTarget}" 吗？此操作不可撤销。`}
        confirmLabel="删除"
        danger
        loading={deleteLoading}
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
