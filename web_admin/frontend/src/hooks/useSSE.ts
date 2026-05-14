import { useEffect, useRef, useState, useCallback } from 'react';
import { getAccessToken } from '../api/client';

interface UseSSEOptions {
  enabled?: boolean;
  onMessage?: (data: unknown) => void;
}

interface UseSSEResult {
  connected: boolean;
}

/**
 * SSE hook with exponential backoff reconnect.
 * Falls back gracefully on repeated failures.
 */
export function useSSE(url: string, options: UseSSEOptions = {}): UseSSEResult {
  const { enabled = true, onMessage } = options;
  const [connected, setConnected] = useState(false);
  const esRef = useRef<EventSource | null>(null);
  const retriesRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const onMessageRef = useRef(onMessage);
  const maxRetries = 10;

  onMessageRef.current = onMessage;

  const connect = useCallback(() => {
    if (!enabled) return;

    // Append token as query param since EventSource can't set headers
    const token = getAccessToken();
    const separator = url.includes('?') ? '&' : '?';
    const fullUrl = token ? `${url}${separator}token=${token}` : url;

    const es = new EventSource(fullUrl);
    esRef.current = es;

    es.onopen = () => {
      setConnected(true);
      retriesRef.current = 0;
    };

    es.addEventListener('message', (event) => {
      try {
        const data = JSON.parse(event.data);
        onMessageRef.current?.(data);
      } catch {
        // Ignore parse errors
      }
    });

    es.onerror = () => {
      es.close();
      esRef.current = null;
      setConnected(false);

      if (retriesRef.current < maxRetries) {
        // Exponential backoff: 1s, 2s, 4s, 8s, 16s, max 30s
        const delay = Math.min(1000 * Math.pow(2, retriesRef.current), 30000);
        retriesRef.current++;
        timerRef.current = setTimeout(connect, delay);
      }
      // After max retries, stop trying — caller should fall back to polling
    };
  }, [url, enabled]);

  useEffect(() => {
    connect();

    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      if (esRef.current) {
        esRef.current.close();
        esRef.current = null;
      }
      setConnected(false);
    };
  }, [connect]);

  return { connected };
}
