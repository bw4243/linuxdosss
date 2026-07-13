import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { MessagesPage } from '../MessagesPage';
import { api } from '../../api/client';

vi.mock('../../components/Toast', () => ({
  useToast: () => ({ showToast: vi.fn() }),
}));

vi.mock('../../hooks/useSSE', () => ({
  useSSE: () => ({ connected: true }),
}));

vi.mock('../../hooks/usePolling', () => ({
  usePolling: () => undefined,
}));

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
      post: vi.fn(),
      delete: vi.fn(),
    },
  };
});

describe('MessagesPage pagination', () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it('reads paginated response shape and supports page size change', async () => {
    vi.mocked(api.get)
      .mockResolvedValueOnce({
        items: [
          {
            id: 1,
            title: 'msg-1',
            body: 'body-1',
            category: 'info',
            link: null,
            is_read: false,
            created_at: '2026-07-01T00:00:00Z',
            read_at: null,
          },
        ],
        total: 60,
        limit: 50,
        offset: 0,
      })
      .mockResolvedValue({
        items: [
          {
            id: 2,
            title: 'msg-limit-20',
            body: 'body-2',
            category: 'info',
            link: null,
            is_read: false,
            created_at: '2026-07-01T00:00:00Z',
            read_at: null,
          },
        ],
        total: 60,
        limit: 20,
        offset: 0,
      });

    render(
      <MemoryRouter>
        <MessagesPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('msg-1')).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith('/me/messages?limit=50&offset=0');

    fireEvent.change(screen.getByLabelText('每页条数'), { target: { value: '20' } });

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith('/me/messages?limit=20&offset=0');
    });
    expect(await screen.findByText('msg-limit-20')).toBeInTheDocument();
  });

  it('resets offset when unread filter is toggled', async () => {
    vi.mocked(api.get)
      .mockResolvedValueOnce({
        items: [
          {
            id: 1,
            title: 'all-msg',
            body: 'body',
            category: 'info',
            link: null,
            is_read: true,
            created_at: '2026-07-01T00:00:00Z',
            read_at: null,
          },
        ],
        total: 60,
        limit: 50,
        offset: 0,
      })
      .mockResolvedValueOnce({
        items: [
          {
            id: 2,
            title: 'page-2',
            body: 'body',
            category: 'info',
            link: null,
            is_read: true,
            created_at: '2026-07-01T00:00:00Z',
            read_at: null,
          },
        ],
        total: 60,
        limit: 50,
        offset: 50,
      })
      .mockResolvedValue({
        items: [
          {
            id: 3,
            title: 'unread-only',
            body: 'body',
            category: 'info',
            link: null,
            is_read: false,
            created_at: '2026-07-01T00:00:00Z',
            read_at: null,
          },
        ],
        total: 1,
        limit: 50,
        offset: 0,
      });

    render(
      <MemoryRouter>
        <MessagesPage />
      </MemoryRouter>,
    );

    await screen.findByText('all-msg');
    fireEvent.click(screen.getByLabelText('下一页'));
    await screen.findByText('page-2');

    fireEvent.click(screen.getByLabelText('仅显示未读'));

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith('/me/messages?unread_only=true&limit=50&offset=0');
    });
    expect(await screen.findByText('unread-only')).toBeInTheDocument();
  });
});
