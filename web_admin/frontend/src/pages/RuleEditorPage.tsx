import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { api, ApiRequestError } from '../api/client';
import { useToast } from '../components/Toast';
import { TagInput } from '../components/TagInput';
import type { WatchRule, RuleCreateBody, RuleVersion, RuleVersionDiff } from '../types/rules';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';

const MATCHING_MODES = ['any', 'all', 'weighted', 'llm_first'];

interface FormState {
  name: string;
  enabled: boolean;
  matching_mode: string;
  include_keywords: string[];
  exclude_keywords: string[];
  regex_patterns: string[];
  author_blacklist: string[];
  threshold: number;
  description: string;
  source_expr: string;
  weight: number;
  llm_prompt: string;
  llm_must_match_keywords: boolean;
}

const emptyForm: FormState = {
  name: '',
  enabled: true,
  matching_mode: 'any',
  include_keywords: [],
  exclude_keywords: [],
  regex_patterns: [],
  author_blacklist: [],
  threshold: 0,
  description: '',
  source_expr: '',
  weight: 1,
  llm_prompt: '',
  llm_must_match_keywords: false,
};

export function RuleEditorPage() {
  const { name } = useParams<{ name: string }>();
  const navigate = useNavigate();
  const { showToast } = useToast();
  const { user } = useAuth();
  const isEdit = Boolean(name);

  const [form, setForm] = useState<FormState>(emptyForm);
  const [loading, setLoading] = useState(false);
  const [fetchLoading, setFetchLoading] = useState(isEdit);
  const [errors, setErrors] = useState<Record<string, string>>({});

  // Versions
  const [versions, setVersions] = useState<RuleVersion[]>([]);
  const [versionsLoading, setVersionsLoading] = useState(false);
  const [selectedDiff, setSelectedDiff] = useState<RuleVersionDiff | null>(null);
  const [rollbackTarget, setRollbackTarget] = useState<RuleVersion | null>(null);
  const [rollbackLoading, setRollbackLoading] = useState(false);

  const canEdit = user ? isOperator(user.role) : false;

  // Load existing rule for edit mode
  useEffect(() => {
    if (!isEdit || !name) return;
    setFetchLoading(true);
    api.get<WatchRule[]>('/watch/rules')
      .then((rules) => {
        const rule = rules.find((r) => r.name === name);
        if (rule) {
          setForm({
            name: rule.name,
            enabled: rule.enabled,
            matching_mode: rule.matching_mode,
            include_keywords: rule.include_keywords || [],
            exclude_keywords: rule.exclude_keywords || [],
            regex_patterns: rule.regex_patterns || [],
            author_blacklist: rule.author_blacklist || [],
            threshold: rule.threshold ?? 0,
            description: rule.description || '',
            source_expr: rule.source_expr || '',
            weight: rule.weight ?? 1,
            llm_prompt: rule.llm_prompt || '',
            llm_must_match_keywords: rule.llm_must_match_keywords ?? false,
          });
        } else {
          showToast('error', `规则 "${name}" 不存在`);
          navigate('/rules');
        }
      })
      .catch((err) => {
        showToast('error', '加载规则失败', {
          detail: err instanceof ApiRequestError ? err.detail : undefined,
          requestId: err instanceof ApiRequestError ? err.requestId : undefined,
        });
      })
      .finally(() => setFetchLoading(false));
  }, [isEdit, name, navigate, showToast]);

  // Load versions for edit mode
  useEffect(() => {
    if (!isEdit || !name) return;
    setVersionsLoading(true);
    api.get<RuleVersion[]>(`/watch/rules/${encodeURIComponent(name)}/versions`)
      .then(setVersions)
      .catch(() => { /* versions may not be available */ })
      .finally(() => setVersionsLoading(false));
  }, [isEdit, name]);

  const validate = (): boolean => {
    const errs: Record<string, string> = {};
    if (!form.name.trim()) errs.name = '规则名称不能为空';
    if (form.threshold < 0) errs.threshold = '阈值不能为负数';
    setErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleSave = async () => {
    if (!validate()) return;
    setLoading(true);
    try {
      if (isEdit) {
        const body: Record<string, unknown> = {
          enabled: form.enabled,
          matching_mode: form.matching_mode,
          include_keywords: form.include_keywords,
          exclude_keywords: form.exclude_keywords,
          regex_patterns: form.regex_patterns,
          author_blacklist: form.author_blacklist,
          threshold: form.threshold,
          description: form.description,
          source_expr: form.source_expr || undefined,
          weight: form.weight,
          llm_prompt: form.llm_prompt || undefined,
          llm_must_match_keywords: form.llm_must_match_keywords,
        };
        await api.put(`/watch/rules/${encodeURIComponent(name!)}`, body);
        showToast('success', '规则已更新');
      } else {
        const body: RuleCreateBody = {
          name: form.name.trim(),
          enabled: form.enabled,
          matching_mode: form.matching_mode,
          include_keywords: form.include_keywords,
          exclude_keywords: form.exclude_keywords,
          regex_patterns: form.regex_patterns,
          author_blacklist: form.author_blacklist,
          threshold: form.threshold,
          description: form.description,
          source_expr: form.source_expr || undefined,
          weight: form.weight,
          llm_prompt: form.llm_prompt || undefined,
          llm_must_match_keywords: form.llm_must_match_keywords,
        };
        await api.post('/watch/rules', body);
        showToast('success', '规则已创建');
      }
      navigate('/rules');
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '保存失败');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleViewDiff = async (version: RuleVersion) => {
    try {
      const diff = await api.get<RuleVersionDiff>(
        `/watch/rules/${encodeURIComponent(name!)}/versions/${version.id}/diff`,
      );
      setSelectedDiff(diff);
    } catch {
      showToast('error', '加载 diff 失败');
    }
  };

  const handleRollback = async () => {
    if (!rollbackTarget) return;
    setRollbackLoading(true);
    try {
      await api.post(`/watch/rules/${encodeURIComponent(name!)}/versions/${rollbackTarget.id}/rollback`);
      showToast('success', `已回滚到版本 ${rollbackTarget.version}`);
      setRollbackTarget(null);
      // Reload rule data
      navigate(0);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '回滚失败');
      }
    } finally {
      setRollbackLoading(false);
    }
  };

  const setField = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }));
    if (errors[key]) setErrors((prev) => { const next = { ...prev }; delete next[key]; return next; });
  };

  if (fetchLoading) {
    return (
      <div className="page">
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  return (
    <div className="page">
      <button className="btn-back" onClick={() => navigate('/rules')}>← 返回规则列表</button>
      <h1>{isEdit ? `编辑规则：${name}` : '新建规则'}</h1>

      <div className="form-section">
        {/* Name */}
        <div className="form-group">
          <label className="form-label">规则名称 *</label>
          <input
            type="text"
            className={`form-input ${errors.name ? 'form-input--error' : ''}`}
            value={form.name}
            onChange={(e) => setField('name', e.target.value)}
            disabled={isEdit}
            placeholder="唯一规则名称"
          />
          {errors.name && <span className="form-error">{errors.name}</span>}
        </div>

        {/* Enabled */}
        <div className="form-group form-group--inline">
          <label className="form-label">启用</label>
          <input
            type="checkbox"
            checked={form.enabled}
            onChange={(e) => setField('enabled', e.target.checked)}
            disabled={!canEdit}
          />
        </div>

        {/* Matching mode */}
        <div className="form-group">
          <label className="form-label">匹配模式</label>
          <select
            className="form-input"
            value={form.matching_mode}
            onChange={(e) => setField('matching_mode', e.target.value)}
            disabled={!canEdit}
          >
            {MATCHING_MODES.map((mode) => (
              <option key={mode} value={mode}>{mode}</option>
            ))}
          </select>
        </div>

        {/* Include keywords */}
        <div className="form-group">
          <label className="form-label">包含关键词</label>
          <TagInput
            value={form.include_keywords}
            onChange={(v) => setField('include_keywords', v)}
            placeholder="输入关键词，回车或逗号分隔"
            disabled={!canEdit}
          />
        </div>

        {/* Exclude keywords */}
        <div className="form-group">
          <label className="form-label">排除关键词</label>
          <TagInput
            value={form.exclude_keywords}
            onChange={(v) => setField('exclude_keywords', v)}
            placeholder="输入排除词，回车或逗号分隔"
            disabled={!canEdit}
          />
        </div>

        {/* Regex patterns */}
        <div className="form-group">
          <label className="form-label">正则表达式</label>
          <TagInput
            value={form.regex_patterns}
            onChange={(v) => setField('regex_patterns', v)}
            placeholder="输入正则，回车或逗号分隔"
            disabled={!canEdit}
          />
        </div>

        {/* Author blacklist */}
        <div className="form-group">
          <label className="form-label">作者黑名单</label>
          <TagInput
            value={form.author_blacklist}
            onChange={(v) => setField('author_blacklist', v)}
            placeholder="输入作者名，回车或逗号分隔"
            disabled={!canEdit}
          />
        </div>

        {/* Source expression */}
        <div className="form-group">
          <label className="form-label">源表达式 (source_expr)</label>
          <input
            type="text"
            className="form-input"
            value={form.source_expr}
            onChange={(e) => setField('source_expr', e.target.value)}
            disabled={!canEdit}
            placeholder="可选，限定匹配源"
          />
        </div>

        {/* Threshold */}
        <div className="form-group">
          <label className="form-label">阈值 (threshold)</label>
          <input
            type="number"
            className={`form-input ${errors.threshold ? 'form-input--error' : ''}`}
            value={form.threshold}
            onChange={(e) => setField('threshold', Number(e.target.value))}
            min={0}
            disabled={!canEdit}
          />
          {errors.threshold && <span className="form-error">{errors.threshold}</span>}
        </div>

        {/* Weight */}
        <div className="form-group">
          <label className="form-label">权重 (weight)</label>
          <input
            type="number"
            className="form-input"
            value={form.weight}
            onChange={(e) => setField('weight', Number(e.target.value))}
            min={0}
            disabled={!canEdit}
          />
        </div>

        {/* LLM prompt */}
        <div className="form-group">
          <label className="form-label">LLM Prompt</label>
          <textarea
            className="form-input form-textarea"
            value={form.llm_prompt}
            onChange={(e) => setField('llm_prompt', e.target.value)}
            disabled={!canEdit}
            rows={3}
            placeholder="可选，LLM 判定提示词"
          />
        </div>

        {/* LLM must match keywords */}
        <div className="form-group form-group--inline">
          <label className="form-label">LLM 必须匹配关键词</label>
          <input
            type="checkbox"
            checked={form.llm_must_match_keywords}
            onChange={(e) => setField('llm_must_match_keywords', e.target.checked)}
            disabled={!canEdit}
          />
        </div>

        {/* Description */}
        <div className="form-group">
          <label className="form-label">描述</label>
          <textarea
            className="form-input form-textarea"
            value={form.description}
            onChange={(e) => setField('description', e.target.value)}
            disabled={!canEdit}
            rows={2}
            placeholder="规则描述（可选）"
          />
        </div>

        {/* Actions */}
        {canEdit && (
          <div className="form-actions">
            <button className="btn btn--secondary" onClick={() => navigate('/rules')}>取消</button>
            <button className="btn btn--primary" onClick={handleSave} disabled={loading}>
              {loading ? '保存中...' : '保存'}
            </button>
          </div>
        )}
      </div>

      {/* Version history (edit mode only) */}
      {isEdit && (
        <div className="section" style={{ marginTop: '2rem' }}>
          <h2>版本历史</h2>
          {versionsLoading ? (
            <div className="card-loading"><div className="loading-spinner" /></div>
          ) : versions.length === 0 ? (
            <p className="empty-state">暂无版本记录</p>
          ) : (
            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>版本</th>
                    <th>时间</th>
                    <th>作者</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {versions.map((v) => (
                    <tr key={v.id}>
                      <td>v{v.version}</td>
                      <td className="td-nowrap">{v.created_at ? new Date(v.created_at).toLocaleString('zh-CN') : '--'}</td>
                      <td>{v.author || '--'}</td>
                      <td>
                        <button className="btn btn--small btn--secondary" onClick={() => handleViewDiff(v)}>
                          查看 Diff
                        </button>
                        {canEdit && (
                          <button
                            className="btn btn--small btn--danger"
                            style={{ marginLeft: '0.5rem' }}
                            onClick={() => setRollbackTarget(v)}
                          >
                            回滚
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Diff view */}
          {selectedDiff && (
            <div className="diff-view">
              <div className="diff-view__header">
                <h3>版本 Diff</h3>
                <button className="btn btn--small btn--secondary" onClick={() => setSelectedDiff(null)}>关闭</button>
              </div>
              <pre className="diff-view__content">{selectedDiff.diff}</pre>
            </div>
          )}
        </div>
      )}

      {/* Rollback confirmation */}
      <ConfirmDialog
        open={Boolean(rollbackTarget)}
        title="确认回滚"
        message={`确定要将规则 "${name}" 回滚到版本 ${rollbackTarget?.version} 吗？此操作不可撤销。`}
        confirmLabel="回滚"
        danger
        loading={rollbackLoading}
        onConfirm={handleRollback}
        onCancel={() => setRollbackTarget(null)}
      />
    </div>
  );
}
