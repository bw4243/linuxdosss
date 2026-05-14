import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { AuthProvider, useAuth } from '../AuthProvider';
import { api, getAccessToken, setAccessToken } from '../../api/client';

vi.mock('../../api/client', () => {
  let token: string | null = null;
  return {
    api: {
      get: vi.fn(),
      post: vi.fn(),
    },
    setAccessToken: vi.fn((next: string | null) => {
      token = next;
    }),
    getAccessToken: vi.fn(() => token),
  };
});

const mockFetch = vi.fn();
global.fetch = mockFetch;

function Probe() {
  const { user, loading, error, login, logout } = useAuth();
  return (
    <div>
      <div data-testid="loading">{loading ? 'loading' : 'ready'}</div>
      <div data-testid="user">{user ? `${user.username}:${user.role}` : 'none'}</div>
      <div data-testid="error">{error ?? ''}</div>
      <button onClick={() => login('admin', 'admin123').catch(() => undefined)}>login</button>
      <button onClick={() => logout()}>logout</button>
    </div>
  );
}

function renderProvider() {
  return render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  );
}

describe('AuthProvider', () => {
  beforeEach(() => {
    vi.mocked(api.get).mockReset();
    vi.mocked(api.post).mockReset();
    vi.mocked(setAccessToken).mockClear();
    vi.mocked(getAccessToken).mockClear();
    mockFetch.mockReset();
    mockFetch.mockResolvedValue({ ok: false, json: () => Promise.resolve({}) });
  });

  afterEach(() => {
    setAccessToken(null);
  });

  it('restores a refresh-cookie session on mount', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ access_token: 'restored-token' }),
    });
    vi.mocked(api.get).mockResolvedValueOnce({ username: 'admin', role: 'admin' });

    renderProvider();

    await waitFor(() => expect(screen.getByTestId('loading')).toHaveTextContent('ready'));
    expect(setAccessToken).toHaveBeenCalledWith('restored-token');
    expect(api.get).toHaveBeenCalledWith('/auth/me');
    expect(screen.getByTestId('user')).toHaveTextContent('admin:admin');
  });

  it('logs in and fetches the current user', async () => {
    vi.mocked(api.post).mockResolvedValueOnce({ access_token: 'login-token', token_type: 'bearer' });
    vi.mocked(api.get).mockResolvedValueOnce({ username: 'admin', role: 'admin' });

    renderProvider();
    await waitFor(() => expect(screen.getByTestId('loading')).toHaveTextContent('ready'));

    await userEvent.click(screen.getByRole('button', { name: 'login' }));

    await waitFor(() => expect(screen.getByTestId('user')).toHaveTextContent('admin:admin'));
    expect(api.post).toHaveBeenCalledWith('/auth/login', { username: 'admin', password: 'admin123' }, { skipAuth: true });
    expect(setAccessToken).toHaveBeenCalledWith('login-token');
  });

  it('stores a safe error message when login fails', async () => {
    vi.mocked(api.post).mockRejectedValueOnce(new Error('Invalid credentials'));

    renderProvider();
    await waitFor(() => expect(screen.getByTestId('loading')).toHaveTextContent('ready'));

    await userEvent.click(screen.getByRole('button', { name: 'login' }));

    await waitFor(() => expect(screen.getByTestId('error')).toHaveTextContent('Invalid credentials'));
    expect(screen.getByTestId('user')).toHaveTextContent('none');
  });

  it('clears local auth state on logout even when endpoint fails', async () => {
    vi.mocked(api.post)
      .mockResolvedValueOnce({ access_token: 'login-token', token_type: 'bearer' })
      .mockRejectedValueOnce(new Error('logout failed'));
    vi.mocked(api.get).mockResolvedValueOnce({ username: 'admin', role: 'admin' });

    renderProvider();
    await waitFor(() => expect(screen.getByTestId('loading')).toHaveTextContent('ready'));
    await userEvent.click(screen.getByRole('button', { name: 'login' }));
    await waitFor(() => expect(screen.getByTestId('user')).toHaveTextContent('admin:admin'));

    await userEvent.click(screen.getByRole('button', { name: 'logout' }));

    await waitFor(() => expect(screen.getByTestId('user')).toHaveTextContent('none'));
    expect(setAccessToken).toHaveBeenLastCalledWith(null);
  });
});
