import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ToolsListClient } from '../ToolsListClient';

jest.mock('@/lib/api', () => ({
  api: { getToolsPage: jest.fn() },
}));

import { api } from '@/lib/api';

const page = {
  items: [
    {
      id: 't1',
      name: 'mcp-search',
      description: null,
      owner: 'platform',
      tags: ['mcp'],
      type_: 'mcp',
      task: null,
      framework: null,
      license: null,
      status: 'stable',
      metadata_: null,
      approval_status: 'approved',
      created_at: '2026-01-01T00:00:00Z',
    },
  ],
  total: 1,
  skip: 0,
  limit: 20,
};

describe('ToolsListClient', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (api.getToolsPage as jest.Mock).mockResolvedValue(page);
  });

  it('renders default props and type column', async () => {
    render(<ToolsListClient />);
    expect(screen.getByLabelText('Search tools')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('mcp-search')).toBeInTheDocument());
    expect(screen.getAllByText('mcp').length).toBeGreaterThan(0);
  });

  it('empty variant', async () => {
    (api.getToolsPage as jest.Mock).mockResolvedValue({ items: [], total: 0, skip: 0, limit: 20 });
    render(<ToolsListClient />);
    await waitFor(() => expect(screen.getByText('No tools found')).toBeInTheDocument());
  });

  it('error state', async () => {
    (api.getToolsPage as jest.Mock).mockRejectedValue(new Error('boom'));
    render(<ToolsListClient />);
    await waitFor(() => expect(screen.getByText('boom')).toBeInTheDocument());
  });

  it('primary search interaction', async () => {
    render(<ToolsListClient />);
    await waitFor(() => expect(api.getToolsPage).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText('Search tools'), { target: { value: 'mcp' } });
    await waitFor(() =>
      expect(api.getToolsPage).toHaveBeenCalledWith(0, 20, expect.objectContaining({ q: 'mcp' }))
    );
  });

  it('disabled-like loading then interactive', async () => {
    render(<ToolsListClient />);
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('mcp-search')).toBeInTheDocument());
  });

  it('keyboard focus on search', () => {
    render(<ToolsListClient />);
    const el = screen.getByLabelText('Search tools');
    el.focus();
    expect(el).toHaveFocus();
  });
});
