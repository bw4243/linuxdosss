import { describe, it, expect } from 'vitest';
import { hasMinRole, isViewer, isOperator, isAdmin, type Role } from '../roles';

describe('roles', () => {
  describe('hasMinRole', () => {
    it('returns false when userRole is null', () => {
      expect(hasMinRole(null, 'viewer')).toBe(false);
      expect(hasMinRole(null, 'operator')).toBe(false);
      expect(hasMinRole(null, 'admin')).toBe(false);
    });

    it('viewer meets viewer requirement', () => {
      expect(hasMinRole('viewer', 'viewer')).toBe(true);
    });

    it('viewer does not meet operator requirement', () => {
      expect(hasMinRole('viewer', 'operator')).toBe(false);
    });

    it('viewer does not meet admin requirement', () => {
      expect(hasMinRole('viewer', 'admin')).toBe(false);
    });

    it('operator meets viewer requirement', () => {
      expect(hasMinRole('operator', 'viewer')).toBe(true);
    });

    it('operator meets operator requirement', () => {
      expect(hasMinRole('operator', 'operator')).toBe(true);
    });

    it('operator does not meet admin requirement', () => {
      expect(hasMinRole('operator', 'admin')).toBe(false);
    });

    it('admin meets all requirements', () => {
      expect(hasMinRole('admin', 'viewer')).toBe(true);
      expect(hasMinRole('admin', 'operator')).toBe(true);
      expect(hasMinRole('admin', 'admin')).toBe(true);
    });

    it('respects hierarchy order: viewer < operator < admin', () => {
      const roles: Role[] = ['viewer', 'operator', 'admin'];
      for (let i = 0; i < roles.length; i++) {
        for (let j = 0; j < roles.length; j++) {
          expect(hasMinRole(roles[i], roles[j])).toBe(i >= j);
        }
      }
    });
  });

  describe('isViewer', () => {
    it('returns true for viewer, operator, admin', () => {
      expect(isViewer('viewer')).toBe(true);
      expect(isViewer('operator')).toBe(true);
      expect(isViewer('admin')).toBe(true);
    });

    it('returns false for null', () => {
      expect(isViewer(null)).toBe(false);
    });
  });

  describe('isOperator', () => {
    it('returns true for operator and admin', () => {
      expect(isOperator('operator')).toBe(true);
      expect(isOperator('admin')).toBe(true);
    });

    it('returns false for viewer and null', () => {
      expect(isOperator('viewer')).toBe(false);
      expect(isOperator(null)).toBe(false);
    });
  });

  describe('isAdmin', () => {
    it('returns true only for admin', () => {
      expect(isAdmin('admin')).toBe(true);
    });

    it('returns false for viewer, operator, and null', () => {
      expect(isAdmin('viewer')).toBe(false);
      expect(isAdmin('operator')).toBe(false);
      expect(isAdmin(null)).toBe(false);
    });
  });
});
