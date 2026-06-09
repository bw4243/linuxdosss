import { api } from './client';
import type { OperatorEvent, OperatorEventsResponse } from '../types/watchOperator';

export const CDKEY_OPERATOR_EVENT_KINDS = [
  'cdkey_scan',
  'cdkey_push',
  'cdkey_claim',
  'cdkey_gate',
] as const;

export const KEYWORD_OPERATOR_EVENT_KINDS = [
  'keyword_scan',
  'keyword_push',
] as const;

function eventTime(value: string): number {
  const parsed = new Date(value).getTime();
  return Number.isNaN(parsed) ? 0 : parsed;
}

export async function fetchOperatorEventsByKinds(
  kinds: readonly string[],
  limit = 30,
): Promise<OperatorEvent[]> {
  const allowedKinds = new Set(kinds);
  const responses = await Promise.all(
    kinds.map((kind) => api.get<OperatorEventsResponse>(
      `/watch/operator/events?kind=${encodeURIComponent(kind)}&limit=${limit}`,
    )),
  );

  return responses
    .flatMap((response) => response.items)
    .filter((event) => allowedKinds.has(event.kind))
    .sort((a, b) => eventTime(b.at) - eventTime(a.at) || b.id.localeCompare(a.id))
    .slice(0, limit);
}
