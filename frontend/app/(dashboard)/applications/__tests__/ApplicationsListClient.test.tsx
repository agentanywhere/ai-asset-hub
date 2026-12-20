import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ApplicationsListClient } from '../ApplicationsListClient';

jest.mock('@/lib/api', () => ({
  api: {
    getApplicationsPage: jest.fn(),
  },
}));

import { api } from '@/lib/api';

const page = {
  items: [
    {
      id: 'a1',
      name: 'fraud-svc',
      description: null,
      owner: 'risk',
      tags: ['prod'],
      task: 'scoring',
      framework: null,
      license: null,
      status: 'live',
      metadata_: null,
      approval_status: 'approved',
      created_at: '2026-01-01T00:00:00Z',
    },
  ],
  total: 1,
  skip: 0,
  limit: 20,
};

describe('ApplicationsListClient', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (api.getApplicationsPage as jest.Mock).mockResolvedValue(page);
  });

  it('renders with default props and loads rows', async () => {
    render(<ApplicationsListClient />);
    expect(screen.getByLabelText('Search applications')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('fraud-svc')).toBeInTheDocument());
    expect(screen.getByText('risk')).toBeInTheDocument();
  });

  it('shows empty state when API returns no items', async () => {
    (api.getApplicationsPage as jest.Mock).mockResolvedValue({ items: [], total: 0, skip: 0, limit: 20 });
    render(<ApplicationsListClient />);
    await waitFor(() => expect(screen.getByText('No applications found')).toBeInTheDocument());
  });

  it('shows error state when load fails', async () => {
    (api.getApplicationsPage as jest.Mock).mockRejectedValue(new Error('Network down'));
    render(<ApplicationsListClient />);
    await waitFor(() => expect(screen.getByText('Network down')).toBeInTheDocument());
  });

  it('primary search interaction reloads with query', async () => {
    render(<ApplicationsListClient />);
    await waitFor(() => expect(api.getApplicationsPage).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText('Search applications'), { target: { value: 'fraud' } });
    await waitFor(() =>
      expect(api.getApplicationsPage).toHaveBeenCalledWith(
        0,
        20,
        expect.objectContaining({ q: 'fraud' }),
      )
    );
  });

  it('include archived toggle fires reload', async () => {
    render(<ApplicationsListClient />);
    await waitFor(() => expect(api.getApplicationsPage).toHaveBeenCalled());
    fireEvent.click(screen.getByLabelText('Include archived'));
    await waitFor(() =>
      expect(api.getApplicationsPage).toHaveBeenCalledWith(
        0,
        20,
        expect.objectContaining({ include_archived: true }),
      )
    );
  });

  it('search input is keyboard focusable', async () => {
    render(<ApplicationsListClient />);
    const search = screen.getByLabelText('Search applications');
    search.focus();
    expect(search).toHaveFocus();
  });
});
