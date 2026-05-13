import { useState, useEffect, useCallback } from 'react';
import { api, ApiRequestError } from '../api/client';
import { useToast } from '../components/Toast';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import type { SourceHealth } from '../types/dashboard';
import type { WatchSource, SourcesPayload, SourcePatchBody } from '../types/sources';

function formatTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return '--';
  return d.toLocaleString('zh-CN');
}

function HealthBadge({ status }: { status: string }) {
  const classMap: Record<string, string> = {
    ok: 'status-badge--running',
    error: 'status-badge--error',
    disabled: 'status-badge--stopped',
    never_run: 'status-badge--unknown',
  };
  const labelMap: Record<string, string> = {
    ok: '正常',
    error: '错误',
    disabled: '已禁用',
    never_run: '未运行',
  };
  return (
    <span className={`status-badge ${classMap[status] || 'status-badge--unknown'}`}>
      {labelMap[status] || status}
    </span>
  );
}

export function SourcesPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canEdit = user ? isOperator(user.role) : false;

  const [sources, setSources] = useState<WatchSource[]>([]);
  const [health, setHealth] = useState<SourceHealth[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [editSources, setEditSources] = useState<WatchSource[]>([]);
  const [newSourceRaw, setNewSourceRaw] = useState('');

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [srcData, healthData] = await Promise.all([
        api.get<SourcesPayload>('/watch/sources'),
        api.get<SourceHealth[]>('/watch/sources/health'),
      ]);
      setSources(srcData.sources);
      setHealth(healthData);
    } catch (err) {
      showToast('error', '加载源数据失败', {
        detail: err instanceof ApiRequestError ? err.detail : undefined,
        requestId: err instanceof ApiRequestError ? err.requestId : undefined,
      });
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const startEdit = () => {
    setEditSources(sources.map((s) => ({ ...s })));
    setNewSourceRaw('');
    setEditMode(true);
  };

  const cancelEdit = () => {
    setEditMode(false);
    setEditSources([]);
    setNewSourceRaw('');
  };

  const toggleSource = (idx: number) => {
    setEditSources((prev) => prev.map((s, i) => i === idx ? { ...s, enabled: !s.enabled } : s));
  };

  const updateInterval = (idx: number, value: number | null) => {
    setEditSources((prev) => prev.map((s, i) => i === idx ? { ...s, interval_minutes: value } : s));
  };

  const removeSource = (idx: number) => {
    setEditSources((prev) => prev.filter((_, i) => i !== idx));
  };

  const addSource = () => {
    const raw = newSourceRaw.trim();
    if (!raw) return;
    const newSrc: WatchSource = {
      raw,
      key: raw.replace(/[^a-zA-Z0-9_-]/g, '_'),
      type: 'unknown',
      value: raw,
      enabled: true,
      interval_minutes: null,
    };
    setEditSources((prev) => [...prev, newSrc]);
    setNewSourceRaw('');
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.put('/watch/sources', { sources: editSources });
      showToast('success', '源配置已保存');
      setEditMode(false);
      await fetchData();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '保存失败');
      }
    } finally {
      setSaving(false);
    }
  };

  const handleToggleSingle = async (source: WatchSource) => {
    try {
      const body: SourcePatchBody = { enabled: !source.enabled };
      await api.patch(`/watch/sources/${encodeURIComponent(source.key)}`, body);
      showToast('success', `源 "${source.key}" 已${source.enabled ? '禁用' : '启用'}`);
      await fetchData();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '操作失败');
      }
    }
  };

  const getHealth = (key: string): SourceHealth | undefined => {
    return health.find((h) => h.key === key);
  };

  if (loading) {
    return (
      <div className="page">
        <h1>监控源管理</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-header">
        <h1>监控源管理</h1>
        {canEdit && !editMode && (
          <button className="btn btn--primary" onClick={startEdit}>编辑源</button>
        )}
      </div>

      {editMode ? (
        <div className="section">
          <h2>编辑模式</h2>
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>源 (raw)</th>
                  <th>Key</th>
                  <th>启用</th>
                  <th>间隔(分钟)</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {editSources.map((src, idx) => (
                  <tr key={idx}>
                    <td className="td-bold">{src.raw}</td>
                    <td className="td-muted">{src.key}</td>
                    <td>
                      <input
                        type="checkbox"
                        checked={src.enabled}
                        onChange={() => toggleSource(idx)}
                      />
                    </td>
                    <td>
                      <input
                        type="number"
                        className="form-input form-input--small"
                        value={src.interval_minutes ?? ''}
                        onChange={(e) => updateInterval(
                          idx,
                          e.target.value === '' ? null : Number(e.target.value),
                        )}
                        min={1}
                        placeholder="默认"
                      />
                    </td>
                    <td>
                      <button className="btn btn--small btn--danger" onClick={() => removeSource(idx)}>
                        移除
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Add new source */}
          <div className="form-group form-group--row" style={{ marginTop: '1rem' }}>
            <input
              type="text"
              className="form-input"
              value={newSourceRaw}
              onChange={(e) => setNewSourceRaw(e.target.value)}
              placeholder="输入新源 (raw 字符串)"
              onKeyDown={(e) => { if (e.key === 'Enter') addSource(); }}
            />
            <button className="btn btn--secondary" onClick={addSource} disabled={!newSourceRaw.trim()}>
              添加
            </button>
          </div>

          <div className="form-actions" style={{ marginTop: '1rem' }}>
            <button className="btn btn--secondary" onClick={cancelEdit} disabled={saving}>取消</button>
            <button className="btn btn--primary" onClick={handleSave} disabled={saving}>
              {saving ? '保存中...' : '保存全部'}
            </button>
          </div>
        </div>
      ) : (
        <div className="section">
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>源名称</th>
                  <th>Key</th>
                  <th>状态</th>
                  <th>健康</th>
                  <th>间隔</th>
                  <th>最近运行</th>
                  <th>错误</th>
                  {canEdit && <th>操作</th>}
                </tr>
              </thead>
              <tbody>
                {sources.length === 0 ? (
                  <tr><td colSpan={canEdit ? 8 : 7} className="empty-state">暂无监控源</td></tr>
                ) : (
                  sources.map((src) => {
                    const h = getHealth(src.key);
                    return (
                      <tr key={src.key}>
                        <td className="td-bold">{src.value || src.raw}</td>
                        <td className="td-muted">{src.key}</td>
                        <td>
                          <span className={`status-badge ${src.enabled ? 'status-badge--running' : 'status-badge--stopped'}`}>
                            {src.enabled ? '启用' : '禁用'}
                          </span>
                        </td>
                        <td>{h ? <HealthBadge status={h.health_status} /> : '--'}</td>
                        <td>{src.interval_minutes ?? '默认'}</td>
                        <td className="td-nowrap">{formatTime(h?.last_run_at)}</td>
                        <td className="td-muted">{h?.last_error || '--'}</td>
                        {canEdit && (
                          <td>
                            <button
                              className="btn btn--small btn--secondary"
                              onClick={() => handleToggleSingle(src)}
                            >
                              {src.enabled ? '禁用' : '启用'}
                            </button>
                          </td>
                        )}
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
