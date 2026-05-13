/**
 * Schedule types for the schedule management page.
 */

export interface WatchSchedule {
  scan_interval_minutes: number;
  batch_push_interval_minutes: number;
  [key: string]: unknown;
}

export interface ScheduleUpdateResponse {
  scan_interval_minutes: number;
  batch_push_interval_minutes: number;
  restart_status?: string;
  [key: string]: unknown;
}
