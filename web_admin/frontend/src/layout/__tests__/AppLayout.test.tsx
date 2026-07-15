import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AppLayout } from '../AppLayout';

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({
    user: { username: 'operator', role: 'operator' },
    logout: vi.fn(),
  }),
}));

vi.mock('../../components/Toast', () => ({
  useToast: () => ({ showToast: vi.fn() }),
}));

vi.mock('../../hooks/usePolling', () => ({
  usePolling: () => ({ data: null, loading: false, error: null, refresh: vi.fn() }),
}));

vi.mock('../../hooks/useSSE', () => ({
  useSSE: () => ({ connected: true }),
}));

vi.mock('../../api/client', () => ({
  api: { get: vi.fn() },
}));

function setMobileViewport(matches: boolean): void {
  Object.defineProperty(window, 'matchMedia', {
    configurable: true,
    value: vi.fn().mockReturnValue({
      matches,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }),
  });
}

describe('AppLayout mobile drawer', () => {
  beforeEach(() => {
    localStorage.clear();
    setMobileViewport(true);
  });

  it('keeps the closed off-canvas navigation inert and restores focus after Escape', async () => {
    render(
      <MemoryRouter>
        <AppLayout><div>page content</div></AppLayout>
      </MemoryRouter>,
    );

    const sidebar = screen.getByTestId('sidebar');
    const menu = screen.getByTestId('mobile-menu-button');
    await waitFor(() => {
      expect(sidebar).toHaveAttribute('inert');
      expect(sidebar).toHaveAttribute('aria-hidden', 'true');
    });

    fireEvent.click(menu);
    expect(await screen.findByTestId('sidebar-overlay')).toBeInTheDocument();
    await waitFor(() => {
      expect(sidebar).not.toHaveAttribute('inert');
      expect(sidebar).not.toHaveAttribute('aria-hidden');
    });

    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => {
      expect(screen.queryByTestId('sidebar-overlay')).not.toBeInTheDocument();
      expect(menu).toHaveFocus();
      expect(sidebar).toHaveAttribute('inert');
    });
  });
});
