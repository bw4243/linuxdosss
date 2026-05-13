/**
 * Unified API client.
 *
 * - Access token stored in memory (NOT localStorage).
 * - Refresh token handled via HttpOnly cookie (server-side).
 * - Automatic 401 → refresh → retry flow.
 * - 403 → forbidden handling.
 * - 5xx → error propagation.
 * - JSON error parsing with request_id forwarding.
 */

let accessToken: string | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export interface ApiError {
  status: number;
  message: string;
  detail?: string;
  requestId?: string;
}

export class ApiRequestError extends Error {
  status: number;
  detail?: string;
  requestId?: string;

  constructor(error: ApiError) {
    super(error.message);
    this.name = 'ApiRequestError';
    this.status = error.status;
    this.detail = error.detail;
    this.requestId = error.requestId;
  }
}

type RequestOptions = Omit<RequestInit, 'headers'> & {
  headers?: Record<string, string>;
  skipAuth?: boolean;
};

let refreshPromise: Promise<boolean> | null = null;

async function attemptRefresh(): Promise<boolean> {
  try {
    const res = await fetch('/auth/refresh', {
      method: 'POST',
      credentials: 'include', // send HttpOnly cookie
    });
    if (!res.ok) return false;
    const data = await res.json();
    if (data.access_token) {
      setAccessToken(data.access_token);
      return true;
    }
    return false;
  } catch {
    return false;
  }
}

async function refreshToken(): Promise<boolean> {
  // Deduplicate concurrent refresh attempts
  if (refreshPromise) return refreshPromise;
  refreshPromise = attemptRefresh().finally(() => {
    refreshPromise = null;
  });
  return refreshPromise;
}

export async function apiRequest<T = unknown>(
  url: string,
  options: RequestOptions = {},
): Promise<T> {
  const { skipAuth, headers: customHeaders, ...fetchOptions } = options;

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...customHeaders,
  };

  if (!skipAuth && accessToken) {
    headers['Authorization'] = `Bearer ${accessToken}`;
  }

  // Add request ID for tracing
  const requestId = crypto.randomUUID();
  headers['X-Request-ID'] = requestId;

  let response = await fetch(url, {
    ...fetchOptions,
    headers,
    credentials: 'include',
  });

  // 401 → attempt refresh → retry once
  if (response.status === 401 && !skipAuth && accessToken) {
    const refreshed = await refreshToken();
    if (refreshed) {
      headers['Authorization'] = `Bearer ${accessToken}`;
      response = await fetch(url, {
        ...fetchOptions,
        headers,
        credentials: 'include',
      });
    } else {
      // Refresh failed — clear token and redirect to login
      setAccessToken(null);
      window.location.href = '/login';
      throw new ApiRequestError({
        status: 401,
        message: '登录已过期，请重新登录',
        requestId,
      });
    }
  }

  const responseRequestId = response.headers.get('X-Request-ID') ?? requestId;

  if (!response.ok) {
    let message = `请求失败 (${response.status})`;
    let detail: string | undefined;

    try {
      const errorBody = await response.json();
      const bodyDetail = errorBody.detail;
      if (typeof bodyDetail === 'string') {
        message = bodyDetail;
        detail = bodyDetail;
      } else if (bodyDetail && typeof bodyDetail === 'object') {
        const nestedMessage = bodyDetail.last_error || bodyDetail.message || bodyDetail.state;
        message = typeof nestedMessage === 'string' ? nestedMessage : JSON.stringify(bodyDetail);
        detail = JSON.stringify(bodyDetail);
      } else if (typeof errorBody.message === 'string') {
        message = errorBody.message;
        detail = errorBody.message;
      } else {
        detail = JSON.stringify(errorBody);
      }
    } catch {
      // Response body is not JSON
    }

    if (response.status === 403) {
      message = '权限不足，无法执行此操作';
    } else if (response.status >= 500) {
      message = `服务器错误 (${response.status})：${message}`;
    }

    throw new ApiRequestError({
      status: response.status,
      message,
      detail,
      requestId: responseRequestId,
    });
  }

  // Handle 204 No Content
  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

// Convenience methods
export const api = {
  get<T = unknown>(url: string, options?: RequestOptions): Promise<T> {
    return apiRequest<T>(url, { ...options, method: 'GET' });
  },
  post<T = unknown>(url: string, body?: unknown, options?: RequestOptions): Promise<T> {
    return apiRequest<T>(url, {
      ...options,
      method: 'POST',
      body: body != null ? JSON.stringify(body) : undefined,
    });
  },
  put<T = unknown>(url: string, body?: unknown, options?: RequestOptions): Promise<T> {
    return apiRequest<T>(url, {
      ...options,
      method: 'PUT',
      body: body != null ? JSON.stringify(body) : undefined,
    });
  },
  patch<T = unknown>(url: string, body?: unknown, options?: RequestOptions): Promise<T> {
    return apiRequest<T>(url, {
      ...options,
      method: 'PATCH',
      body: body != null ? JSON.stringify(body) : undefined,
    });
  },
  delete<T = unknown>(url: string, options?: RequestOptions): Promise<T> {
    return apiRequest<T>(url, { ...options, method: 'DELETE' });
  },
};
