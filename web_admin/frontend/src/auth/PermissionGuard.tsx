import { Navigate } from 'react-router-dom';
import { useAuth } from './AuthProvider';
import { hasMinRole, type Role } from './roles';
import type { ReactNode } from 'react';

interface PermissionGuardProps {
  children: ReactNode;
  /** Minimum role required. Defaults to 'viewer' (any authenticated user). */
  minRole?: Role;
}

/**
 * Route protection component.
 * Redirects to /login if not authenticated.
 * Shows forbidden message if role is insufficient.
 */
export function PermissionGuard({ children, minRole = 'viewer' }: PermissionGuardProps) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="loading-screen">
        <div className="loading-spinner" />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (!hasMinRole(user.role, minRole)) {
    return (
      <div className="forbidden-page">
        <h1>403</h1>
        <p>权限不足，无法访问此页面。</p>
        <p>当前角色：{user.role}，需要：{minRole} 或更高权限。</p>
      </div>
    );
  }

  return <>{children}</>;
}
