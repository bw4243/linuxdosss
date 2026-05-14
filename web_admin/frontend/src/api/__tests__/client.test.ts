import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { apiRequest, setAccessToken, ApiRequestError } from '../client';

// Mock global fetch
const mockFetch = vi.fn();
global.fetch = mockFetch;

// Mock crypto.randomUUID
vi.stubGlobal('crypto', { randomUUID: () => 'test-uuid-1234' });

describe('apiRequest', () => {
  beforeEach(() => {
    mockFetch.mockReset();
    setAccessToken(null);
  });

  afterEach(() => {
    setAccessToken(null);
  });

  it('adds Authorization header when access token is set', async () => {
    setAccessToken('my-token-123');

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: new Headers({ 'X-Request-ID': 'resp-id' }),
      json: () => Promise.resolve({ data: 'ok' }),
    });

    await apiRequest('/api/test');

    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [, options] = mockFetch.mock.calls[0];
    expect(options.headers['Authorization']).toBe('Bearer my-token-123');
  });

  it('does not add Authorization header when no token is set', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: new Headers(),
      json: () => Promise.resolve({ data: 'ok' }),
    });

    await apiRequest('/api/test');

    const [, options] = mockFetch.mock.calls[0];
    expect(options.headers['Authorization']).toBeUndefined();
  });

  it('attempts refresh on 401 when token exists', async () => {
    setAccessToken('expired-token');

    // First call returns 401
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 401,
      headers: new Headers(),
      json: () => Promise.resolve({ detail: 'Token expired' }),
    });

    // Refresh call succeeds
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ access_token: 'new-token' }),
    });

    // Retry with new token succeeds
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: new Headers(),
      json: () => Promise.resolve({ result: 'success' }),
    });

    const result = await apiRequest('/api/protected');

    // 3 calls: original, refresh, retry
    expect(mockFetch).toHaveBeenCalledTimes(3);

    // Verify refresh was called to /auth/refresh
    const [refreshUrl, refreshOptions] = mockFetch.mock.calls[1];
    expect(refreshUrl).toBe('/auth/refresh');
    expect(refreshOptions.method).toBe('POST');
    expect(refreshOptions.credentials).toBe('include');

    // Verify retry used new token
    const [, retryOptions] = mockFetch.mock.calls[2];
    expect(retryOptions.headers['Authorization']).toBe('Bearer new-token');

    expect(result).toEqual({ result: 'success' });
  });

  it('throws ApiRequestError with 403 message on forbidden', async () => {
    setAccessToken('valid-token');

    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 403,
      headers: new Headers({ 'X-Request-ID': 'req-403' }),
      json: () => Promise.resolve({ detail: 'Forbidden' }),
    });

    await expect(apiRequest('/api/admin-only')).rejects.toThrow(ApiRequestError);

    try {
      await apiRequest('/api/admin-only');
    } catch (err) {
      expect(err).toBeInstanceOf(ApiRequestError);
      const apiErr = err as ApiRequestError;
      expect(apiErr.status).toBe(403);
      expect(apiErr.message).toBe('权限不足，无法执行此操作');
    }
  });

  it('returns undefined for 204 No Content', async () => {
    setAccessToken('valid-token');

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 204,
      headers: new Headers(),
    });

    const result = await apiRequest('/api/delete-item');

    expect(result).toBeUndefined();
  });

  it('includes X-Request-ID header in requests', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: new Headers(),
      json: () => Promise.resolve({}),
    });

    await apiRequest('/api/test');

    const [, options] = mockFetch.mock.calls[0];
    expect(options.headers['X-Request-ID']).toBe('test-uuid-1234');
  });

  it('throws with server error message on 5xx', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 500,
      headers: new Headers(),
      json: () => Promise.resolve({ detail: 'Internal error' }),
    });

    await expect(apiRequest('/api/broken')).rejects.toMatchObject({
      status: 500,
      message: expect.stringContaining('服务器错误'),
    });
  });
});
