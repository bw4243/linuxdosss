/** Linux.do session / login status types. */

export interface SessionStatus {
  logged_in: boolean;
  has_cf_clearance: boolean;
  cookie_sources: {
    browser: boolean;
    api: boolean;
    worker_profile?: boolean;
  };
  checked_at: string;
}

export interface VerifyResult {
  valid: boolean;
  username: string | null;
  user_id: number | null;
  message: string | null;
}

export interface RefreshResult {
  success: boolean;
  message: string | null;
}
