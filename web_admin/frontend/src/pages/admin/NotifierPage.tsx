import { useState, useCallback } from 'react';
import { api, ApiRequestError } from '../../api/client';
import { useToast } from '../../components/Toast';
import { useFetch } from '../../hooks/useFetch';
import type { NotifierStatus, NotifierChannel } from '../../types/admin';

const SENSITIVE_PATTERNS = /key|secret|password|token|webhook/i;

function isSensitiveField(name: string): boolean {
  return SENSITIVE_PATTERNS.test(name);
}

export function NotifierPage() {
  const { showToast } = useToast();
  const { data, loading, error, refetch } = useFetch<NotifierStatus>(
    () => api.get<NotifierStatus>('/admin/notifier'),
  );

  const [editChannel, setEditChannel] = useState<string | null>(null);
  const [editConfig, setEditConfig] = useState<Record<string, string>>({});
  const [changedFields, setChangedFields] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState<string | null>(null);

  const startEdit = (ch: NotifierChannel) => {
    setEditChannel(ch.name);
    const cfg: Record<string, string> = {};
    for (const [k, v] of Object.entries(ch.config_summary)) {
      cfg[k] = isSensitiveField(k) ? '' : String(v ?? '');
    }
    setEditConfig(cfg);
    setChangedFields(new Set());
  };

  const cancelEdit = () => {
    setEditChannel(null);
    setEditConfig({});
    setChangedFields(new Set());
  };

  const handleFieldChange = (field: string, value: string) => {
    setEditConfig((prev) => ({ ...prev, [field]: value }));
    setChangedFields((prev) => new Set(prev).add(field));
  };

  const handleSaveConfig = useCallback(async () => {
    if (!editChannel) return;
    setSaving(true);
    try {
      // Only send changed fields; skip sensitive fields that weren't touched
      const body: Record<string, string> = {};
      for (const field of changedFields) {
        body[field] = editConfig[field];
      }
      await api.put(`/admin/notifier/${encodeURIComponent(editChannel)}`, body);
      showToast('success', `渠道 "${editChannel}" 配置已保存`);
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
  }, [editChannel, editConfig, changedFields, showToast, refetch]);

  const handleToggle = useCallback(async (channel: string, enabled: boolean) => {
    try {
      const action = enabled ? 'disable' : 'enable';
      await api.post(`/admin/notifier/${encodeURIComponent(channel)}/${action}`);
      showToast('success', `渠道 "${channel}" 已${enabled ? '禁用' : '启用'}`);
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '操作失败');
      }
    }
  }, [showToast, refetch]);

  const handleTest = useCallback(async (channel: string) => {
    setTesting(channel);
    try {
      await api.post(`/admin/notifier/${encodeURIComponent(channel)}/test`);
      showToast('success', `测试推送已发送到 "${channel}"`);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '测试推送失败');
      }
    } finally {
      setTesting(null);
    }
  }, [showToast]);

  if (loading) {
    return (
      <div className="page">
        <h1>通知渠道管理</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="page">
        <h1>通知渠道管理</h1>
        <div className="error-state">{error}</div>
      </div>
    );
  }

  const channels = data?.channels ?? [];

  return (
    <div className="page">
      <div className="page-header">
        <h1>通知渠道管理</h1>
      </div>

      {channels.length === 0 ? (
        <div className="empty-state">暂无通知渠道配置</div>
      ) : (
        <div className="section">
          {channels.map((ch) => (
            <div key={ch.name} className="card" style={{ marginBottom: '1rem' }}>
              <div className="card__header">
                <h3>{ch.name}</h3>
                <div className="btn-group">
                  <span className={`status-badge ${ch.enabled ? 'status-badge--running' : 'status-badge--stopped'}`}>
                    {ch.enabled ? '已启用' : '已禁用'}
                  </span>
                  {!ch.available && (
                    <span className="status-badge status-badge--unknown">未配置</span>
                  )}
                  <button
                    className="btn btn--small btn--secondary"
                    onClick={() => handleToggle(ch.name, ch.enabled)}
                  >
                    {ch.enabled ? '禁用' : '启用'}
                  </button>
                  <button
                    className="btn btn--small btn--secondary"
                    onClick={() => handleTest(ch.name)}
                    disabled={testing === ch.name || !ch.enabled}
                  >
                    {testing === ch.name ? '发送中...' : '测试推送'}
                  </button>
                  {editChannel !== ch.name && (
                    <button className="btn btn--small btn--primary" onClick={() => startEdit(ch)}>
                      配置
                    </button>
                  )}
                </div>
              </div>

              {editChannel === ch.name && (
                <div className="card__body">
                  <div className="form-grid">
                    {Object.keys(ch.config_summary).map((field) => (
                      <div key={field} className="form-group">
                        <label className="form-label">{field}</label>
                        <input
                          type={isSensitiveField(field) ? 'password' : 'text'}
                          className="form-input"
                          value={editConfig[field] ?? ''}
                          onChange={(e) => handleFieldChange(field, e.target.value)}
                          placeholder={isSensitiveField(field) ? '(未修改则保持原值)' : ''}
                        />
                      </div>
                    ))}
                  </div>
                  <div className="form-actions" style={{ marginTop: '1rem' }}>
                    <button className="btn btn--secondary" onClick={cancelEdit} disabled={saving}>取消</button>
                    <button className="btn btn--primary" onClick={handleSaveConfig} disabled={saving || changedFields.size === 0}>
                      {saving ? '保存中...' : '保存配置'}
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
