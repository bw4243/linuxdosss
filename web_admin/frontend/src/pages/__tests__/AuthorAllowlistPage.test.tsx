import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ToastProvider } from '../../components/Toast';
import { AuthorAllowlistPage } from '../AuthorAllowlistPage';
import { api } from '../../api/client';

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
      post: vi.fn(),
      patch: vi.fn(),
      delete: vi.fn(),
    },
  };
});

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { username: 'operator', role: 'operator' }, loading: false }),
}));

function renderPage() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <AuthorAllowlistPage />
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe('AuthorAllowlistPage', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(api.get).mockResolvedValue([
      {
        id: 1,
        username: 'Alice',
        username_normalized: 'alice',
        user_id: 42,
        enabled: true,
        note: 'trusted',
        created_at: '2026-06-30T00:00:00+00:00',
        updated_at: '2026-06-30T00:00:00+00:00',
        last_verified_at: '2026-06-30T00:00:00+00:00',
      },
    ]);
  });

  it('renders allowlist rows', async () => {
    renderPage();

    expect(await screen.findByText('Alice')).toBeInTheDocument();
    expect(screen.getByText('42')).toBeInTheDocument();
    expect(screen.getByText('trusted')).toBeInTheDocument();
  });

  it('resolves username before creating an entry', async () => {
    vi.mocked(api.post)
      .mockResolvedValueOnce({
        username: 'Alice',
        user_id: 42,
        verified_at: '2026-06-30T00:00:00+00:00',
      })
      .mockResolvedValueOnce({
        id: 2,
        username: 'Alice',
        username_normalized: 'alice',
        user_id: 42,
        enabled: true,
        note: '',
        created_at: '2026-06-30T00:00:00+00:00',
        updated_at: '2026-06-30T00:00:00+00:00',
        last_verified_at: '2026-06-30T00:00:00+00:00',
      });
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole('button', { name: '新增作者' }));
    await user.type(screen.getByLabelText('用户名'), 'alice');
    await user.click(screen.getByRole('button', { name: '校验' }));
    await waitFor(() => expect(screen.getByDisplayValue('42')).toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: '保存' }));

    expect(api.post).toHaveBeenNthCalledWith(1, '/watch/author-allowlist/resolve', {
      username: 'alice',
    });
    expect(api.post).toHaveBeenNthCalledWith(2, '/watch/author-allowlist', {
      username: 'Alice',
      user_id: 42,
      enabled: true,
      note: '',
    });
  });
});
