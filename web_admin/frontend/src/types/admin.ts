/**
 * Admin types: settings, audit, notifier.
 */

// --- Settings ---

export interface SettingItem {
  key: string;
  value: string | null;
  source: 'db' | 'env' | 'default';
  sensitive: boolean;
}

// --- Audit ---

export interface AuditEntry {
  id: number;
  timestamp: string;
  user: string;
  action: string;
  target_kind: string;
  target_id: string;
  status_code: number;
  request_id: string;
  detail?: string;
}

// --- Notifier ---

export interface NotifierChannel {
  channel: string;
  enabled: boolean;
  config: Record<string, unknown>;
}

export interface NotifierStatus {
  channels: NotifierChannel[];
}
