import {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  type ReactNode,
} from 'react';
import { api, setAccessToken, getAccessToken } from '../api/client';
import type { Role } from './roles';

export interface User {
  username: string;
  role: Role;
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  error: string | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return ctx;
}

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchUser = useCallback(async () => {
    if (!getAccessToken()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const data = await api.get<User>('/auth/me');
      setUser(data);
      setError(null);
    } catch {
      // Token invalid or expired — clear state
      setAccessToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  // On mount, attempt to restore session via refresh (if feature enabled)
  useEffect(() => {
    const tryRestore = async () => {
      // Try refresh first (HttpOnly cookie may still be valid)
      try {
        const res = await fetch('/auth/refresh', {
          method: 'POST',
          credentials: 'include',
        });
        if (res.ok) {
          const data = await res.json();
          if (data.access_token) {
            setAccessToken(data.access_token);
          }
        }
      } catch {
        // Refresh not available or failed — that's fine
      }
      await fetchUser();
    };
    tryRestore();
  }, [fetchUser]);

  const login = useCallback(async (username: string, password: string) => {
    setError(null);
    try {
      const data = await api.post<{ access_token: string; token_type: string }>(
        '/auth/login',
        { username, password },
        { skipAuth: true },
      );
      setAccessToken(data.access_token);
      // Fetch user info
      const userInfo = await api.get<User>('/auth/me');
      setUser(userInfo);
    } catch (err) {
      const message = err instanceof Error ? err.message : '登录失败';
      setError(message);
      throw err;
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout');
    } catch {
      // Logout endpoint may fail — still clear local state
    }
    setAccessToken(null);
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    await fetchUser();
  }, [fetchUser]);

  return (
    <AuthContext.Provider value={{ user, loading, error, login, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}
