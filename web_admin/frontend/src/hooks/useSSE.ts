import { useEffect, useRef, useState, useCallback } from 'react';
import { api } from '../api/client';

interface UseSSEOptions {
  enabled?: boolean;
  onMessage?: (data: unknown) => void;
}

interface UseSSEResult {
  connected: boolean;
}

interface StreamTokenResponse {
  token: string;
  expires_in: number;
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
  const cancelledRef = useRef(false);
  const connectRef = useRef<(() => Promise<void>) | null>(null);
  const maxRetries = 10;

  onMessageRef.current = onMessage;

  const scheduleReconnect = useCallback(() => {
    if (!enabled || cancelledRef.current) return;
    if (retriesRef.current < maxRetries) {
      // Exponential backoff: 1s, 2s, 4s, 8s, 16s, max 30s
      const delay = Math.min(1000 * Math.pow(2, retriesRef.current), 30000);
      retriesRef.current++;
      timerRef.current = setTimeout(() => {
        void connectRef.current?.();
      }, delay);
    }
    // After max retries, stop trying — caller should fall back to polling
  }, [enabled]);

  const connect = useCallback(async () => {
    if (!enabled) return;

    let token: string;
    try {
      const tokenResponse = await api.post<StreamTokenResponse>('/me/messages/stream-token');
      token = tokenResponse.token;
    } catch {
      setConnected(false);
      scheduleReconnect();
      return;
    }
    if (cancelledRef.current) return;

    const separator = url.includes('?') ? '&' : '?';
    const fullUrl = `${url}${separator}token=${encodeURIComponent(token)}`;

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
      scheduleReconnect();
    };
  }, [url, enabled, scheduleReconnect]);

  connectRef.current = connect;

  useEffect(() => {
    cancelledRef.current = !enabled;
    if (enabled) {
      void connect();
    }

    return () => {
      cancelledRef.current = true;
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
  }, [connect, enabled]);

  return { connected };
}
