import { useState, useEffect, useRef, useCallback } from 'react';

interface UsePollingOptions {
  enabled?: boolean;
  hiddenIntervalMs?: number;
  /** Skip the mount fetch when another state owner already performs it. */
  immediate?: boolean;
}

interface UsePollingResult<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

/**
 * Polls a fetcher function at the given interval.
 * Uses a reduced interval when the document is hidden (tab inactive).
 */
export function usePolling<T>(
  fetcher: () => Promise<T>,
  intervalMs: number,
  options?: UsePollingOptions,
): UsePollingResult<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const fetcherRef = useRef(fetcher);
  const mountedRef = useRef(true);

  fetcherRef.current = fetcher;

  const enabled = options?.enabled !== false;
  const immediate = options?.immediate !== false;
  const hiddenIntervalMs = options?.hiddenIntervalMs ?? Math.max(intervalMs * 6, 60000);

  const doFetch = useCallback(async () => {
    try {
      const result = await fetcherRef.current();
      if (mountedRef.current) {
        setData(result);
        setError(null);
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : '请求失败');
      }
    } finally {
      if (mountedRef.current) {
        setLoading(false);
      }
    }
  }, []);

  const startPolling = useCallback(() => {
    if (timerRef.current) return;
    const nextInterval = document.hidden ? hiddenIntervalMs : intervalMs;
    timerRef.current = setInterval(doFetch, nextInterval);
  }, [doFetch, intervalMs, hiddenIntervalMs]);

  const stopPolling = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  // Initial fetch + start polling
  useEffect(() => {
    mountedRef.current = true;

    if (!enabled) {
      setLoading(false);
      return;
    }

    if (immediate) {
      doFetch();
    } else {
      setLoading(false);
    }
    startPolling();

    const handleVisibility = () => {
      stopPolling();
      if (!document.hidden) {
        doFetch();
      }
      startPolling();
    };

    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      mountedRef.current = false;
      stopPolling();
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [enabled, immediate, doFetch, startPolling, stopPolling]);

  const refresh = useCallback(() => {
    setLoading(true);
    doFetch();
  }, [doFetch]);

  return { data, loading, error, refresh };
}
