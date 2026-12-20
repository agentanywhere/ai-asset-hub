import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ArtifactsListClient } from '../ArtifactsListClient';

jest.mock('@/lib/api', () => ({
  api: { getArtifactsPage: jest.fn() },
}));

import { api } from '@/lib/api';

const page = {
  items: [
    {
      id: 'art1',
      name: 'weights.bin',
      description: null,
      owner: 'ml',
      tags: ['ckpt'],
      type_: 'checkpoint',
      storage_path: 'artifacts/x',
      file_size: 2048,
      content_type: 'application/octet-stream',
      metadata_: null,
      approval_status: 'approved',
      created_at: '2026-01-01T00:00:00Z',
    },
  ],
  total: 1,
  skip: 0,
  limit: 20,
};

describe('ArtifactsListClient', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (api.getArtifactsPage as jest.Mock).mockResolvedValue(page);
  });

  it('renders default props', async () => {
    render(<ArtifactsListClient />);
    expect(screen.getByLabelText('Search artifacts')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('weights.bin')).toBeInTheDocument());
    expect(screen.getByText('2.0 KiB')).toBeInTheDocument();
  });

  it('empty variant', async () => {
    (api.getArtifactsPage as jest.Mock).mockResolvedValue({ items: [], total: 0, skip: 0, limit: 20 });
    render(<ArtifactsListClient />);
    await waitFor(() => expect(screen.getByText('No artifacts found')).toBeInTheDocument());
  });

  it('error state', async () => {
    (api.getArtifactsPage as jest.Mock).mockRejectedValue(new Error('fail'));
    render(<ArtifactsListClient />);
    await waitFor(() => expect(screen.getByText('fail')).toBeInTheDocument());
  });

  it('primary search interaction', async () => {
    render(<ArtifactsListClient />);
    await waitFor(() => expect(api.getArtifactsPage).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText('Search artifacts'), { target: { value: 'weights' } });
    await waitFor(() =>
      expect(api.getArtifactsPage).toHaveBeenCalledWith(0, 20, expect.objectContaining({ q: 'weights' }))
    );
  });

  it('include archived toggle', async () => {
    render(<ArtifactsListClient />);
    await waitFor(() => expect(api.getArtifactsPage).toHaveBeenCalled());
    fireEvent.click(screen.getByLabelText('Include archived'));
    await waitFor(() =>
      expect(api.getArtifactsPage).toHaveBeenCalledWith(
        0,
        20,
        expect.objectContaining({ include_archived: true }),
      )
    );
  });

  it('keyboard focus', () => {
    render(<ArtifactsListClient />);
    const el = screen.getByLabelText('Search artifacts');
    el.focus();
    expect(el).toHaveFocus();
  });
});
