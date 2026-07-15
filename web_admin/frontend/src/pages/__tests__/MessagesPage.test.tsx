import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { MessagesPage } from '../MessagesPage';
import { api } from '../../api/client';

vi.mock('../../components/Toast', () => ({
  useToast: () => ({ showToast: vi.fn() }),
}));

const sseHarness = vi.hoisted(() => ({
  onMessage: undefined as ((data: unknown) => void) | undefined,
}));

vi.mock('../../hooks/useSSE', () => ({
  useSSE: (_url: string, options?: { onMessage?: (data: unknown) => void }) => {
    sseHarness.onMessage = options?.onMessage;
    return { connected: true };
  },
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
    sseHarness.onMessage = undefined;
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

  it('re-fetches after delete to refill a partially emptied page', async () => {
    vi.mocked(api.get)
      .mockResolvedValueOnce({
        items: [
          {
            id: 1,
            title: 'first-row',
            body: 'body',
            category: 'info',
            link: null,
            is_read: false,
            created_at: '2026-07-01T00:00:00Z',
            read_at: null,
          },
          {
            id: 2,
            title: 'second-row',
            body: 'body',
            category: 'info',
            link: null,
            is_read: false,
            created_at: '2026-07-01T00:00:00Z',
            read_at: null,
          },
        ],
        total: 3,
        limit: 50,
        offset: 0,
      })
      .mockResolvedValueOnce({
        items: [
          {
            id: 2,
            title: 'second-row',
            body: 'body',
            category: 'info',
            link: null,
            is_read: false,
            created_at: '2026-07-01T00:00:00Z',
            read_at: null,
          },
          {
            id: 3,
            title: 'refilled-row',
            body: 'body',
            category: 'info',
            link: null,
            is_read: false,
            created_at: '2026-07-01T00:00:00Z',
            read_at: null,
          },
        ],
        total: 2,
        limit: 50,
        offset: 0,
      });
    vi.mocked(api.delete).mockResolvedValue({ detail: 'ok' });

    render(
      <MemoryRouter>
        <MessagesPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('first-row')).toBeInTheDocument();
    fireEvent.click(screen.getAllByTitle('删除')[0]);
    fireEvent.click(screen.getByRole('button', { name: '确认' }));

    await waitFor(() => {
      expect(api.delete).toHaveBeenCalledWith('/me/messages/1');
      expect(api.get).toHaveBeenLastCalledWith('/me/messages?limit=50&offset=0');
    });
    expect(await screen.findByText('refilled-row')).toBeInTheDocument();
  });

  it('does not double-count a duplicate SSE delivery already present on the page', async () => {
    vi.mocked(api.get).mockResolvedValueOnce({
      items: [
        {
          id: 1,
          title: 'existing-message',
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

    expect(await screen.findByText('existing-message')).toBeInTheDocument();
    await act(async () => {
      sseHarness.onMessage?.({
        id: 1,
        title: 'existing-message',
        body: 'body',
        category: 'info',
        link: null,
        created_at: '2026-07-01T00:00:00Z',
      });
    });

    expect(screen.getByText('第 1 / 1 页（共 1 条）')).toBeInTheDocument();
  });
});
