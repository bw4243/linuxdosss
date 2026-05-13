import { useState, useEffect, useCallback } from 'react';
import { api, ApiRequestError } from '../api/client';
import { useToast } from '../components/Toast';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import type { WatchSchedule, ScheduleUpdateResponse } from '../types/schedule';

export function SchedulePage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canEdit = user ? isOperator(user.role) : false;

  const [schedule, setSchedule] = useState<WatchSchedule | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [restartStatus, setRestartStatus] = useState<string | null>(null);

  // Edit form state
  const [scanInterval, setScanInterval] = useState(5);
  const [batchPushInterval, setBatchPushInterval] = useState(10);

  const fetchSchedule = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get<WatchSchedule>('/watch/schedule');
      setSchedule(data);
      setScanInterval(data.scan_interval_minutes);
      setBatchPushInterval(data.batch_push_interval_minutes);
    } catch (err) {
      showToast('error', '加载调度配置失败', {
        detail: err instanceof ApiRequestError ? err.detail : undefined,
        requestId: err instanceof ApiRequestError ? err.requestId : undefined,
      });
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => { fetchSchedule(); }, [fetchSchedule]);

  const handleSave = async () => {
    if (scanInterval < 1 || batchPushInterval < 1) {
      showToast('error', '间隔必须大于 0');
      return;
    }
    setSaving(true);
    setRestartStatus(null);
    try {
      const resp = await api.put<ScheduleUpdateResponse>('/watch/schedule', {
        scan_interval_minutes: scanInterval,
        batch_push_interval_minutes: batchPushInterval,
      });
      showToast('success', '调度配置已保存');
      if (resp.restart_status) {
        setRestartStatus(resp.restart_status);
      }
      setEditMode(false);
      await fetchSchedule();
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

  if (loading) {
    return (
      <div className="page">
        <h1>调度配置</h1>
        <div className="card-loading"><div className="loading-spinner" /></div>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-header">
        <h1>调度配置</h1>
        {canEdit && !editMode && (
          <button className="btn btn--primary" onClick={() => setEditMode(true)}>编辑</button>
        )}
      </div>

      {restartStatus && (
        <div className="info-alert" style={{ marginBottom: '1rem' }}>
          <strong>重启状态：</strong>{restartStatus}
        </div>
      )}

      {!editMode ? (
        <div className="section">
          <div className="status-detail">
            <div className="status-detail__row">
              <span className="status-detail__label">扫描间隔</span>
              <span>{schedule?.scan_interval_minutes ?? '--'} 分钟</span>
            </div>
            <div className="status-detail__row">
              <span className="status-detail__label">批量推送间隔</span>
              <span>{schedule?.batch_push_interval_minutes ?? '--'} 分钟</span>
            </div>
            {/* Show any extra fields from the schedule */}
            {schedule && Object.entries(schedule)
              .filter(([k]) => !['scan_interval_minutes', 'batch_push_interval_minutes'].includes(k))
              .map(([key, value]) => (
                <div className="status-detail__row" key={key}>
                  <span className="status-detail__label">{key}</span>
                  <span>{typeof value === 'object' ? JSON.stringify(value) : String(value ?? '--')}</span>
                </div>
              ))
            }
          </div>
        </div>
      ) : (
        <div className="section">
          <div className="form-section">
            <div className="form-group">
              <label className="form-label">扫描间隔 (分钟)</label>
              <input
                type="number"
                className="form-input"
                value={scanInterval}
                onChange={(e) => setScanInterval(Number(e.target.value))}
                min={1}
              />
            </div>
            <div className="form-group">
              <label className="form-label">批量推送间隔 (分钟)</label>
              <input
                type="number"
                className="form-input"
                value={batchPushInterval}
                onChange={(e) => setBatchPushInterval(Number(e.target.value))}
                min={1}
              />
            </div>
            <div className="form-actions">
              <button className="btn btn--secondary" onClick={() => setEditMode(false)} disabled={saving}>
                取消
              </button>
              <button className="btn btn--primary" onClick={handleSave} disabled={saving}>
                {saving ? '保存中...' : '保存'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
