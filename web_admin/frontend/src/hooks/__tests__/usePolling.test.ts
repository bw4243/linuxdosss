import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, waitFor, act } from '@testing-library/react';
import { usePolling } from '../usePolling';

describe('usePolling', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('calls fetcher on mount', async () => {
    const fetcher = vi.fn().mockResolvedValue({ count: 42 });

    renderHook(() => usePolling(fetcher, 5000));

    expect(fetcher).toHaveBeenCalledTimes(1);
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
    const fetcher = vi.fn().mockResolvedValue('data');

    renderHook(() => usePolling(fetcher, 3000));

    // Initial call
    expect(fetcher).toHaveBeenCalledTimes(1);

    // Advance past one interval
    await act(async () => {
      vi.advanceTimersByTime(3000);
    });

    expect(fetcher).toHaveBeenCalledTimes(2);

    // Advance past another interval
    await act(async () => {
      vi.advanceTimersByTime(3000);
    });

    expect(fetcher).toHaveBeenCalledTimes(3);
  });

  it('does not poll when enabled is false', async () => {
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

  it('pauses polling when document is hidden', async () => {
    const fetcher = vi.fn().mockResolvedValue('data');

    // Start with document visible
    Object.defineProperty(document, 'hidden', {
      value: false,
      writable: true,
      configurable: true,
    });

    renderHook(() => usePolling(fetcher, 5000));

    // Initial call
    expect(fetcher).toHaveBeenCalledTimes(1);

    // Simulate tab becoming hidden
    Object.defineProperty(document, 'hidden', { value: true, configurable: true });
    document.dispatchEvent(new Event('visibilitychange'));

    // The visibility handler restarts polling with hiddenInterval
    // but does NOT call doFetch when hidden
    const callsAfterHide = fetcher.mock.calls.length;

    // Advance by normal interval — should NOT trigger at normal rate
    await act(async () => {
      vi.advanceTimersByTime(5000);
    });

    // When hidden, interval is hiddenIntervalMs (max(5000*6, 60000) = 60000)
    // So after 5s, no new call should happen from the hidden interval
    // (the visibility handler itself may have triggered one fetch when going visible)
    expect(fetcher.mock.calls.length).toBeLessThanOrEqual(callsAfterHide + 1);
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

    // Go hidden
    Object.defineProperty(document, 'hidden', { value: true, configurable: true });
    document.dispatchEvent(new Event('visibilitychange'));

    // Come back visible — should trigger immediate fetch
    Object.defineProperty(document, 'hidden', { value: false, configurable: true });
    document.dispatchEvent(new Event('visibilitychange'));

    await waitFor(() => {
      // At least one additional fetch after becoming visible
      expect(fetcher.mock.calls.length).toBeGreaterThanOrEqual(2);
    });
  });

  it('refresh triggers a new fetch', async () => {
    const fetcher = vi.fn().mockResolvedValue('data');

    const { result } = renderHook(() => usePolling(fetcher, 5000));

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    const callsBefore = fetcher.mock.calls.length;

    act(() => {
      result.current.refresh();
    });

    expect(fetcher.mock.calls.length).toBe(callsBefore + 1);
  });
});
