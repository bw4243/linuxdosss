import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { HitsPage } from '../HitsPage';
import { api } from '../../api/client';

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
    },
  };
});

function renderHits(initialEntry = '/hits') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Routes>
        <Route path="/hits" element={<HitsPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('HitsPage pagination', () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it('reads limit from URL and requests matching page size', async () => {
    vi.mocked(api.get).mockResolvedValue({
      items: [
        {
          id: 1,
          title: 'hit-1',
          topic_id: 1,
          source_key: 'latest',
          rule_name: 'r1',
          status: 'open',
          score: 1,
          judge_status: 'approved',
          first_seen_at: '2026-07-01T00:00:00Z',
          last_seen_at: '2026-07-01T00:00:00Z',
        },
      ],
      total: 1,
      limit: 20,
      offset: 0,
    });

    renderHits('/hits?limit=20');

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith('/watch/hits?limit=20&offset=0');
    });
    expect(await screen.findByText('hit-1')).toBeInTheDocument();
  });

  it('changes page size via pagination control', async () => {
    vi.mocked(api.get)
      .mockResolvedValueOnce({
        items: Array.from({ length: 2 }, (_, i) => ({
          id: i + 1,
          title: `hit-${i + 1}`,
          topic_id: i + 1,
          source_key: 'latest',
          rule_name: 'r1',
          status: 'open',
          score: 1,
          judge_status: 'approved',
          first_seen_at: '2026-07-01T00:00:00Z',
          last_seen_at: '2026-07-01T00:00:00Z',
        })),
        total: 60,
        limit: 50,
        offset: 0,
      })
      .mockResolvedValue({
        items: [
          {
            id: 9,
            title: 'hit-limit-20',
            topic_id: 9,
            source_key: 'latest',
            rule_name: 'r1',
            status: 'open',
            score: 1,
            judge_status: 'approved',
            first_seen_at: '2026-07-01T00:00:00Z',
            last_seen_at: '2026-07-01T00:00:00Z',
          },
        ],
        total: 60,
        limit: 20,
        offset: 0,
      });

    renderHits('/hits');

    await screen.findByText('hit-1');
    fireEvent.change(screen.getByLabelText('每页条数'), { target: { value: '20' } });

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith('/watch/hits?limit=20&offset=0');
    });
    expect(await screen.findByText('hit-limit-20')).toBeInTheDocument();
  });
});
