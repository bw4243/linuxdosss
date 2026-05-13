import { useState, useMemo } from 'react';
import { useFetch } from '../hooks/useFetch';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import { api } from '../api/client';
import type { WatchRule } from '../types/rules';

function truncateKeywords(keywords: string[], maxLen: number = 40): string {
  if (!keywords || keywords.length === 0) return '--';
  const joined = keywords.join(', ');
  if (joined.length <= maxLen) return joined;
  return joined.slice(0, maxLen) + '…';
}

export function RulesPage() {
  const { user } = useAuth();
  const { data, loading, error, refetch } = useFetch<WatchRule[]>(
    () => api.get<WatchRule[]>('/watch/rules'),
  );

  const [search, setSearch] = useState('');
  const [enabledOnly, setEnabledOnly] = useState(false);

  const canEdit = user ? isOperator(user.role) : false;
  // Suppress unused variable warning — canEdit reserved for future write buttons
  void canEdit;

  const filtered = useMemo(() => {
    if (!data) return [];
    return data.filter((rule) => {
      if (enabledOnly && !rule.enabled) return false;
      if (search) {
        const q = search.toLowerCase();
        const nameMatch = rule.name.toLowerCase().includes(q);
        const kwMatch = [...rule.include_keywords, ...rule.exclude_keywords]
          .some((kw) => kw.toLowerCase().includes(q));
        if (!nameMatch && !kwMatch) return false;
      }
      return true;
    });
  }, [data, search, enabledOnly]);

  return (
    <div className="page">
      <h1>规则列表</h1>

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
                <th>阈值</th>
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
                  <td>{rule.threshold ?? '--'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
