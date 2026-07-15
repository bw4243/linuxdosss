import { describe, it, expect, vi, afterEach } from 'vitest';
import { renderHook, waitFor, act } from '@testing-library/react';
import { usePolling } from '../usePolling';

describe('usePolling', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('calls fetcher on mount', async () => {
    const fetcher = vi.fn().mockResolvedValue({ count: 42 });

    const { result } = renderHook(() => usePolling(fetcher, 5000));

    expect(fetcher).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(result.current.loading).toBe(false));
  });

  it('sets data from fetcher result', async () => {
    const fetcher = vi.fn().mockResolvedValue({ count: 42 });

    const { result } = renderHook(() => usePolling(fetcher, 5000));

    await waitFor(() => {
      expect(result.current.data).toEqual({ count: 42 });
      expect(result.current.loading).toBe(false);
      expect(result.current.error).toBeNull();
    });
  });

  it('sets error when fetcher throws', async () => {
    const fetcher = vi.fn().mockRejectedValue(new Error('Network error'));

    const { result } = renderHook(() => usePolling(fetcher, 5000));

    await waitFor(() => {
      expect(result.current.error).toBe('Network error');
      expect(result.current.data).toBeNull();
      expect(result.current.loading).toBe(false);
    });
  });

  it('polls at the specified interval', async () => {
    vi.useFakeTimers();
    const fetcher = vi.fn().mockResolvedValue('data');

    renderHook(() => usePolling(fetcher, 3000));
    expect(fetcher).toHaveBeenCalledTimes(1);

    await act(async () => {
      vi.advanceTimersByTime(3000);
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(2);

    await act(async () => {
      vi.advanceTimersByTime(3000);
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(3);
  });

  it('does not poll when enabled is false', async () => {
    vi.useFakeTimers();
    const fetcher = vi.fn().mockResolvedValue('data');

    const { result } = renderHook(() =>
      usePolling(fetcher, 5000, { enabled: false }),
    );

    expect(fetcher).not.toHaveBeenCalled();
    expect(result.current.loading).toBe(false);

    await act(async () => {
      vi.advanceTimersByTime(10000);
    });
    expect(fetcher).not.toHaveBeenCalled();
  });

  it('can skip the mount request while still polling later', async () => {
    vi.useFakeTimers();
    const fetcher = vi.fn().mockResolvedValue('data');

    renderHook(() => usePolling(fetcher, 3000, { immediate: false }));
    expect(fetcher).not.toHaveBeenCalled();

    await act(async () => {
      vi.advanceTimersByTime(3000);
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it('uses the hidden interval when document is hidden', async () => {
    vi.useFakeTimers();
    const fetcher = vi.fn().mockResolvedValue('data');
    Object.defineProperty(document, 'hidden', {
      value: false,
      writable: true,
      configurable: true,
    });

    renderHook(() => usePolling(fetcher, 5000));
    expect(fetcher).toHaveBeenCalledTimes(1);

    Object.defineProperty(document, 'hidden', { value: true, configurable: true });
    act(() => document.dispatchEvent(new Event('visibilitychange')));

    await act(async () => {
      vi.advanceTimersByTime(5000);
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(1);

    await act(async () => {
      vi.advanceTimersByTime(55000);
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it('resumes polling when document becomes visible again', async () => {
    const fetcher = vi.fn().mockResolvedValue('data');
    Object.defineProperty(document, 'hidden', {
      value: false,
      writable: true,
      configurable: true,
    });

    renderHook(() => usePolling(fetcher, 5000));
    expect(fetcher).toHaveBeenCalledTimes(1);

    Object.defineProperty(document, 'hidden', { value: true, configurable: true });
    act(() => document.dispatchEvent(new Event('visibilitychange')));
    Object.defineProperty(document, 'hidden', { value: false, configurable: true });
    act(() => document.dispatchEvent(new Event('visibilitychange')));

    await waitFor(() => {
      expect(fetcher.mock.calls.length).toBeGreaterThanOrEqual(2);
    });
  });

  it('refresh triggers a new fetch', async () => {
    const fetcher = vi.fn().mockResolvedValue('data');

    const { result } = renderHook(() => usePolling(fetcher, 5000));
    await waitFor(() => expect(result.current.loading).toBe(false));

    const callsBefore = fetcher.mock.calls.length;
    act(() => {
      result.current.refresh();
    });

    expect(fetcher.mock.calls.length).toBe(callsBefore + 1);
    await waitFor(() => expect(result.current.loading).toBe(false));
  });
});
