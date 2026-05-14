import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PermissionGuard } from '../PermissionGuard';

// Mock useAuth hook
const mockUseAuth = vi.fn();
vi.mock('../AuthProvider', () => ({
  useAuth: () => mockUseAuth(),
}));

// Helper to render PermissionGuard within a router
function renderGuard(minRole?: 'viewer' | 'operator' | 'admin') {
  return render(
    <MemoryRouter initialEntries={['/protected']} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <PermissionGuard minRole={minRole}>
        <div data-testid="protected-content">Secret Content</div>
      </PermissionGuard>
    </MemoryRouter>,
  );
}

describe('PermissionGuard', () => {
  it('shows loading spinner when auth is loading', () => {
    mockUseAuth.mockReturnValue({ user: null, loading: true });

    const { container } = renderGuard();

    expect(container.querySelector('.loading-spinner')).toBeInTheDocument();
    expect(screen.queryByTestId('protected-content')).not.toBeInTheDocument();
  });

  it('redirects to /login when no user is authenticated', () => {
    mockUseAuth.mockReturnValue({ user: null, loading: false });

    renderGuard();

    // Navigate component renders nothing visible but redirects
    expect(screen.queryByTestId('protected-content')).not.toBeInTheDocument();
  });

  it('shows forbidden message when role is insufficient', () => {
    mockUseAuth.mockReturnValue({
      user: { username: 'testuser', role: 'viewer' },
      loading: false,
    });

    renderGuard('admin');

    expect(screen.getByText('403')).toBeInTheDocument();
    expect(screen.getByText(/权限不足/)).toBeInTheDocument();
    expect(screen.queryByTestId('protected-content')).not.toBeInTheDocument();
  });

  it('shows forbidden for viewer trying to access operator page', () => {
    mockUseAuth.mockReturnValue({
      user: { username: 'viewer1', role: 'viewer' },
      loading: false,
    });

    renderGuard('operator');

    expect(screen.getByText('403')).toBeInTheDocument();
    expect(screen.getByText(/当前角色：viewer/)).toBeInTheDocument();
  });

  it('renders children when user has sufficient role', () => {
    mockUseAuth.mockReturnValue({
      user: { username: 'admin1', role: 'admin' },
      loading: false,
    });

    renderGuard('admin');

    expect(screen.getByTestId('protected-content')).toBeInTheDocument();
    expect(screen.getByText('Secret Content')).toBeInTheDocument();
  });

  it('renders children for operator accessing viewer-level page', () => {
    mockUseAuth.mockReturnValue({
      user: { username: 'op1', role: 'operator' },
      loading: false,
    });

    renderGuard('viewer');

    expect(screen.getByTestId('protected-content')).toBeInTheDocument();
  });

  it('defaults minRole to viewer (any authenticated user can access)', () => {
    mockUseAuth.mockReturnValue({
      user: { username: 'viewer1', role: 'viewer' },
      loading: false,
    });

    renderGuard(); // no minRole specified

    expect(screen.getByTestId('protected-content')).toBeInTheDocument();
  });
});
