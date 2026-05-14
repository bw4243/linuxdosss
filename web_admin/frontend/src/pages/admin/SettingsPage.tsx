import { useState, useCallback } from 'react';
import { api, ApiRequestError } from '../../api/client';
import { useToast } from '../../components/Toast';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { useFetch } from '../../hooks/useFetch';
import type { SettingItem, SettingsListResponse } from '../../types/admin';

const SENSITIVE_PATTERNS = /key|secret|password|token|webhook/i;

function isSensitiveKey(key: string): boolean {
  return SENSITIVE_PATTERNS.test(key);
}

export function SettingsPage() {
  const { showToast } = useToast();
  const { data, loading, error, refetch } = useFetch<SettingsListResponse>(
    () => api.get<SettingsListResponse>('/admin/settings'),
  );

  const [editKey, setEditKey] = useState<string | null>(null);
  const [editValue, setEditValue] = useState('');
  const [saving, setSaving] = useState(false);
  const [deleteKey, setDeleteKey] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const startEdit = (item: SettingItem) => {
    setEditKey(item.key);
    setEditValue(item.sensitive ? '' : String(item.value ?? ''));
  };

  const cancelEdit = () => {
    setEditKey(null);
    setEditValue('');
  };

  const handleSave = useCallback(async () => {
    if (!editKey) return;
    setSaving(true);
    try {
      await api.put(`/admin/settings/${encodeURIComponent(editKey)}`, { value: editValue });
      showToast('success', `设置 "${editKey}" 已保存`);
      cancelEdit();
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '保存失败');
      }
    } finally {
      setSaving(false);
    }
  }, [editKey, editValue, showToast, refetch]);

  const handleDelete = useCallback(async () => {
    if (!deleteKey) return;
    setDeleting(true);
    try {
      await api.delete(`/admin/settings/${encodeURIComponent(deleteKey)}`);
      showToast('success', `已删除 "${deleteKey}" 的数据库覆盖`);
      setDeleteKey(null);
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '删除失败');
      }
    } finally {
      setDeleting(false);
    }
  }, [deleteKey, showToast, refetch]);

  if (loading) {
    return (
      <div className="page">
        <h1>系统设置</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="page">
        <h1>系统设置</h1>
        <div className="error-state">{error}</div>
      </div>
    );
  }

  const settings = data?.items ?? [];

  return (
    <div className="page">
      <div className="page-header">
        <h1>系统设置</h1>
      </div>

      <div className="section">
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Key</th>
                <th>Value</th>
                <th>类型</th>
                <th>说明</th>
                <th>来源</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {(!settings || settings.length === 0) ? (
                <tr><td colSpan={6} className="empty-state">暂无设置项</td></tr>
              ) : (
                settings.map((item) => (
                  <tr key={item.key}>
                    <td className="td-bold">{item.key}</td>
                    <td>
                      {editKey === item.key ? (
                        <div className="form-group form-group--row">
                          <input
                            type={isSensitiveKey(item.key) ? 'password' : 'text'}
                            className="form-input form-input--small"
                            value={editValue}
                            onChange={(e) => setEditValue(e.target.value)}
                            placeholder={item.sensitive ? '输入新值' : ''}
                            autoFocus
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') handleSave();
                              if (e.key === 'Escape') cancelEdit();
                            }}
                          />
                          <button className="btn btn--small btn--primary" onClick={handleSave} disabled={saving}>
                            {saving ? '...' : '保存'}
                          </button>
                          <button className="btn btn--small btn--secondary" onClick={cancelEdit} disabled={saving}>
                            取消
                          </button>
                        </div>
                      ) : (
                        <span className="td-muted">
                          {item.sensitive ? '***' : String(item.value ?? '--')}
                        </span>
                      )}
                    </td>
                    <td className="td-muted">{item.value_type}</td>
                    <td className="td-muted">{item.description || '--'}</td>
                    <td>
                      <span className={`source-badge source-badge--${item.source}`}>
                        {item.source}
                      </span>
                    </td>
                    <td>
                      {editKey !== item.key && (
                        <div className="btn-group">
                          <button className="btn btn--small btn--secondary" onClick={() => startEdit(item)}>
                            编辑
                          </button>
                          {item.source === 'db' && (
                            <button className="btn btn--small btn--danger" onClick={() => setDeleteKey(item.key)}>
                              删除覆盖
                            </button>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <ConfirmDialog
        open={deleteKey !== null}
        title="删除数据库覆盖"
        message={`确定删除 "${deleteKey}" 的数据库覆盖？将回退到环境变量或默认值。`}
        confirmLabel="删除"
        danger
        loading={deleting}
        onConfirm={handleDelete}
        onCancel={() => setDeleteKey(null)}
      />
    </div>
  );
}
