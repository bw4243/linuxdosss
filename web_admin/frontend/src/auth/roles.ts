/**
 * Role definitions and utilities.
 */

export type Role = 'viewer' | 'operator' | 'admin';

export function isViewer(role: Role | null): boolean {
  return role === 'viewer' || role === 'operator' || role === 'admin';
}

export function isOperator(role: Role | null): boolean {
  return role === 'operator' || role === 'admin';
}

export function isAdmin(role: Role | null): boolean {
  return role === 'admin';
}

/**
 * Check if a role has at least the given minimum role level.
 */
export function hasMinRole(userRole: Role | null, minRole: Role): boolean {
  if (!userRole) return false;
  const hierarchy: Role[] = ['viewer', 'operator', 'admin'];
  return hierarchy.indexOf(userRole) >= hierarchy.indexOf(minRole);
}
