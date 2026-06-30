import { useMemo, useState } from 'react';
import { api, ApiRequestError } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useToast } from '../components/Toast';
import { useFetch } from '../hooks/useFetch';
import type {
  AuthorAllowlistCreateBody,
  AuthorAllowlistEntry,
  AuthorAllowlistResolveBody,
  AuthorAllowlistResolveResponse,
  AuthorAllowlistUpdateBody,
} from '../types/authorAllowlist';

interface FormState {
  id: number | null;
  username: string;
  user_id: string;
  enabled: boolean;
  note: string;
}

const emptyForm: FormState = {
  id: null,
  username: '',
  user_id: '',
  enabled: true,
  note: '',
};

function formatTime(value: string): string {
  if (!value) return '--';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '--';
  return date.toLocaleString('zh-CN');
}

function buildIdentityBody(username: string, userId: string): AuthorAllowlistResolveBody {
  const body: AuthorAllowlistResolveBody = {};
  const cleanUsername = username.trim();
  const cleanUserId = userId.trim();
  if (cleanUsername) body.username = cleanUsername;
  if (cleanUserId) body.user_id = Number(cleanUserId);
  return body;
}

function isIdentityBodyEmpty(body: AuthorAllowlistResolveBody): boolean {
  return !body.username && !body.user_id;
}

export function AuthorAllowlistPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canEdit = user ? isOperator(user.role) : false;
  const { data, loading, error, refetch } = useFetch<AuthorAllowlistEntry[]>(
    () => api.get<AuthorAllowlistEntry[]>('/watch/author-allowlist'),
  );

  const [search, setSearch] = useState('');
  const [form, setForm] = useState<FormState | null>(null);
  const [saving, setSaving] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<AuthorAllowlistEntry | null>(null);

  const filtered = useMemo(() => {
    const rows = data ?? [];
    const q = search.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((row) => (
      row.username.toLowerCase().includes(q)
      || String(row.user_id).includes(q)
      || row.note.toLowerCase().includes(q)
    ));
  }, [data, search]);

  const openCreate = () => setForm({ ...emptyForm });

  const openEdit = (entry: AuthorAllowlistEntry) => {
    setForm({
      id: entry.id,
      username: entry.username,
      user_id: String(entry.user_id),
      enabled: entry.enabled,
      note: entry.note,
    });
  };

  const resolveForm = async () => {
    if (!form) return;
    const body = buildIdentityBody(form.username, form.user_id);
    if (isIdentityBodyEmpty(body)) {
      showToast('error', '用户名和用户 ID 至少填写一个');
      return;
    }
    setResolving(true);
    try {
      const resolved = await api.post<AuthorAllowlistResolveResponse>(
        '/watch/author-allowlist/resolve',
        body,
      );
      setForm((prev) => (prev ? {
        ...prev,
        username: resolved.username,
        user_id: String(resolved.user_id),
      } : prev));
      showToast('success', '用户校验通过');
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '用户校验失败');
      }
    } finally {
      setResolving(false);
    }
  };

  const saveForm = async () => {
    if (!form) return;
    const identity = buildIdentityBody(form.username, form.user_id);
    if (isIdentityBodyEmpty(identity)) {
      showToast('error', '用户名和用户 ID 至少填写一个');
      return;
    }
    setSaving(true);
    try {
      if (form.id === null) {
        const body: AuthorAllowlistCreateBody = {
          ...identity,
          enabled: form.enabled,
          note: form.note.trim(),
        };
        await api.post('/watch/author-allowlist', body);
      } else {
        const body: AuthorAllowlistUpdateBody = {
          ...identity,
          enabled: form.enabled,
          note: form.note.trim(),
        };
        await api.patch(`/watch/author-allowlist/${form.id}`, body);
      }
      showToast('success', '关注作者已保存');
      setForm(null);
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
  };

  const deleteEntry = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/watch/author-allowlist/${deleteTarget.id}`);
      showToast('success', '关注作者已删除');
      setDeleteTarget(null);
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '删除失败');
      }
    }
  };

  return (
    <div className="page">
      <div className="page-header">
        <h1>关注作者</h1>
        {canEdit && (
          <button className="btn btn--primary" onClick={openCreate}>
            新增作者
          </button>
        )}
      </div>

      <div className="filter-bar">
        <input
          type="text"
          className="filter-input"
          placeholder="搜索用户名、用户 ID 或备注..."
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <button className="btn btn--secondary" onClick={refetch}>刷新</button>
      </div>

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
                <th>状态</th>
                <th>用户名</th>
                <th>用户 ID</th>
                <th>备注</th>
                <th>最近校验</th>
                <th>更新时间</th>
                {canEdit && <th>操作</th>}
              </tr>
            </thead>
            <tbody>
              {filtered.map((entry) => (
                <tr key={entry.id}>
                  <td>
                    <span className={`status-badge ${entry.enabled ? 'status-badge--running' : 'status-badge--stopped'}`}>
                      {entry.enabled ? '启用' : '停用'}
                    </span>
                  </td>
                  <td className="td-bold">{entry.username}</td>
                  <td>{entry.user_id}</td>
                  <td className="td-muted">{entry.note || '--'}</td>
                  <td className="td-nowrap">{formatTime(entry.last_verified_at)}</td>
                  <td className="td-nowrap">{formatTime(entry.updated_at)}</td>
                  {canEdit && (
                    <td className="td-actions">
                      <button
                        className="btn btn--small btn--secondary"
                        onClick={() => openEdit(entry)}
                      >
                        编辑
                      </button>
                      <button
                        className="btn btn--small btn--danger"
                        onClick={() => setDeleteTarget(entry)}
                      >
                        删除
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {form && (
        <div className="dialog-overlay" role="presentation" onClick={() => setForm(null)}>
          <div
            className="dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="author-allowlist-dialog-title"
            onClick={(event) => event.stopPropagation()}
          >
            <h2 id="author-allowlist-dialog-title" className="dialog__title">
              {form.id === null ? '新增关注作者' : '编辑关注作者'}
            </h2>
            <div className="form-group">
              <label className="form-label" htmlFor="allowlist-username">用户名</label>
              <input
                id="allowlist-username"
                className="form-input"
                value={form.username}
                onChange={(event) => setForm({ ...form, username: event.target.value })}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="allowlist-user-id">用户 ID</label>
              <input
                id="allowlist-user-id"
                className="form-input"
                inputMode="numeric"
                value={form.user_id}
                onChange={(event) => setForm({ ...form, user_id: event.target.value })}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="allowlist-note">备注</label>
              <input
                id="allowlist-note"
                className="form-input"
                value={form.note}
                onChange={(event) => setForm({ ...form, note: event.target.value })}
              />
            </div>
            <label className="filter-toggle" htmlFor="allowlist-enabled">
              <input
                id="allowlist-enabled"
                type="checkbox"
                checked={form.enabled}
                onChange={(event) => setForm({ ...form, enabled: event.target.checked })}
              />
              <span>启用</span>
            </label>
            <div className="dialog__actions">
              <button className="btn btn--secondary" onClick={() => setForm(null)}>
                取消
              </button>
              <button className="btn btn--secondary" onClick={resolveForm} disabled={resolving}>
                {resolving ? '校验中...' : '校验'}
              </button>
              <button className="btn btn--primary" onClick={saveForm} disabled={saving}>
                {saving ? '保存中...' : '保存'}
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="删除关注作者"
        message={`确定要删除 "${deleteTarget?.username}" 吗？`}
        confirmLabel="删除"
        danger
        onConfirm={deleteEntry}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
