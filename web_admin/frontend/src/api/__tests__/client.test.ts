import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { apiRequest, setAccessToken, ApiRequestError } from '../client';

const mockFetch = vi.fn();
global.fetch = mockFetch;
vi.stubGlobal('crypto', { randomUUID: () => 'test-uuid-1234' });

function jsonResponse(status: number, body: unknown, headers?: HeadersInit) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(headers),
    json: () => Promise.resolve(body),
  };
}

describe('apiRequest', () => {
  beforeEach(() => {
    mockFetch.mockReset();
    setAccessToken(null);
    vi.stubGlobal('location', { href: 'http://localhost/' });
  });

  afterEach(() => {
    setAccessToken(null);
  });

  it('adds Authorization header when access token is set', async () => {
    setAccessToken('my-token-123');
    mockFetch.mockResolvedValueOnce(jsonResponse(200, { data: 'ok' }, { 'X-Request-ID': 'resp-id' }));

    await apiRequest('/api/test');

    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [, options] = mockFetch.mock.calls[0];
    expect(options.headers.Authorization).toBe('Bearer my-token-123');
  });

  it('does not add Authorization header when no token is set', async () => {
    mockFetch.mockResolvedValueOnce(jsonResponse(200, { data: 'ok' }));

    await apiRequest('/api/test');

    const [, options] = mockFetch.mock.calls[0];
    expect(options.headers.Authorization).toBeUndefined();
  });

  it('attempts refresh on 401 when token exists', async () => {
    setAccessToken('expired-token');
    mockFetch
      .mockResolvedValueOnce(jsonResponse(401, { detail: 'Token expired' }))
      .mockResolvedValueOnce(jsonResponse(200, { access_token: 'new-token' }))
      .mockResolvedValueOnce(jsonResponse(200, { result: 'success' }));

    const result = await apiRequest('/api/protected');

    expect(mockFetch).toHaveBeenCalledTimes(3);
    const [refreshUrl, refreshOptions] = mockFetch.mock.calls[1];
    expect(refreshUrl).toBe('/auth/refresh');
    expect(refreshOptions.method).toBe('POST');
    expect(refreshOptions.credentials).toBe('include');

    const [, retryOptions] = mockFetch.mock.calls[2];
    expect(retryOptions.headers.Authorization).toBe('Bearer new-token');
    expect(result).toEqual({ result: 'success' });
  });

  it('deduplicates concurrent refresh attempts', async () => {
    setAccessToken('expired-token');
    mockFetch.mockImplementation((url: string) => {
      if (url === '/auth/refresh') {
        return Promise.resolve(jsonResponse(200, { access_token: 'new-token' }));
      }
      const auth = mockFetch.mock.calls.at(-1)?.[1]?.headers?.Authorization;
      if (auth === 'Bearer expired-token') {
        return Promise.resolve(jsonResponse(401, { detail: 'Token expired' }));
      }
      return Promise.resolve(jsonResponse(200, { ok: true }));
    });

    const [a, b] = await Promise.all([
      apiRequest('/api/a'),
      apiRequest('/api/b'),
    ]);

    expect(a).toEqual({ ok: true });
    expect(b).toEqual({ ok: true });
    expect(mockFetch.mock.calls.filter(([url]) => url === '/auth/refresh')).toHaveLength(1);
  });

  it('throws ApiRequestError with 403 message on forbidden', async () => {
    setAccessToken('valid-token');
    mockFetch.mockResolvedValueOnce(jsonResponse(403, { detail: 'Forbidden' }, { 'X-Request-ID': 'req-403' }));

    await expect(apiRequest('/api/admin-only')).rejects.toMatchObject({
      status: 403,
      message: '权限不足，无法执行此操作',
      requestId: 'req-403',
    });
  });

  it('returns undefined for 204 No Content', async () => {
    setAccessToken('valid-token');
    mockFetch.mockResolvedValueOnce({ ok: true, status: 204, headers: new Headers() });

    const result = await apiRequest('/api/delete-item');

    expect(result).toBeUndefined();
  });

  it('includes X-Request-ID header in requests', async () => {
    mockFetch.mockResolvedValueOnce(jsonResponse(200, {}));

    await apiRequest('/api/test');

    const [, options] = mockFetch.mock.calls[0];
    expect(options.headers['X-Request-ID']).toBe('test-uuid-1234');
  });

  it('throws with server error message on 5xx', async () => {
    mockFetch.mockResolvedValueOnce(jsonResponse(500, { detail: 'Internal error' }));

    await expect(apiRequest('/api/broken')).rejects.toMatchObject({
      status: 500,
      message: expect.stringContaining('服务器错误'),
      detail: 'Internal error',
    });
  });

  it('clears token and redirects when refresh fails', async () => {
    setAccessToken('expired-token');
    mockFetch
      .mockResolvedValueOnce(jsonResponse(401, { detail: 'Token expired' }))
      .mockResolvedValueOnce(jsonResponse(401, { detail: 'No refresh token' }));

    await expect(apiRequest('/api/protected')).rejects.toBeInstanceOf(ApiRequestError);
    expect(window.location.href).toBe('/login');
  });
});
