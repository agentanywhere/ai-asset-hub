import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { ApplicationActions } from '../ApplicationActions';

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn(), refresh: jest.fn() }),
}));

jest.mock('@/lib/api', () => ({
  api: {
    createApplicationVersion: jest.fn(),
    archiveAsset: jest.fn(),
    verifyVersionContent: jest.fn(),
    setVersionLifecycle: jest.fn(),
    attachVersionEndpoint: jest.fn(),
    attachVersionExternalUri: jest.fn(),
    uploadVersionContent: jest.fn(),
    deleteApplicationVersion: jest.fn(),
  },
}));

import { api } from '@/lib/api';

const versions = [
  {
    id: 'v1',
    application_id: 'a1',
    version: '1.0',
    changelog: null,
    deployment_environment: 'staging',
    content_kind: 'endpoint',
    endpoint_url: 'https://svc.example/v1',
    checksum_sha256: null,
    lifecycle_status: 'draft',
    created_at: '2026-01-01T00:00:00Z',
  },
];

describe('ApplicationActions', () => {
  beforeEach(() => jest.clearAllMocks());

  it('renders edit, add version, archive and version table', () => {
    render(
      <ApplicationActions
        applicationId="a1"
        applicationName="fraud-svc"
        versions={versions}
      />
    );
    expect(screen.getByRole('link', { name: 'Edit' })).toHaveAttribute('href', '/applications/a1/edit');
    expect(screen.getByRole('button', { name: 'Add version' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Archive' })).toBeInTheDocument();
    expect(screen.getAllByText('1.0').length).toBeGreaterThan(0);
    expect(screen.getByText('https://svc.example/v1')).toBeInTheDocument();
  });

  it('shows restore banner when archived', () => {
    render(
      <ApplicationActions
        applicationId="a1"
        applicationName="fraud-svc"
        versions={versions}
        archivedAt="2026-01-02T00:00:00Z"
      />
    );
    expect(screen.getByText('Archived')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Archive' })).toBeNull();
  });

  it('opens add version dialog and submits', async () => {
    (api.createApplicationVersion as jest.Mock).mockResolvedValue({
      ...versions[0],
      id: 'v2',
      version: '1.1',
    });
    render(
      <ApplicationActions applicationId="a1" applicationName="fraud-svc" versions={versions} />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Add version' }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Version/), { target: { value: '1.1' } });
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Add version' }));
    await waitFor(() =>
      expect(api.createApplicationVersion).toHaveBeenCalledWith(
        'a1',
        expect.objectContaining({ version: '1.1' }),
      )
    );
  });

  it('shows archive dialog error state', async () => {
    (api.archiveAsset as jest.Mock).mockRejectedValue(new Error('Cannot archive'));
    render(
      <ApplicationActions applicationId="a1" applicationName="fraud-svc" versions={versions} />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Archive' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Archive' }));
    await waitFor(() => expect(screen.getByText('Cannot archive')).toBeInTheDocument());
  });

  it('edit link is keyboard focusable', () => {
    render(
      <ApplicationActions applicationId="a1" applicationName="fraud-svc" versions={versions} />
    );
    const edit = screen.getByRole('link', { name: 'Edit' });
    edit.focus();
    expect(edit).toHaveFocus();
  });

  it('calls deleteApplicationVersion with the right arguments', async () => {
    (api.deleteApplicationVersion as jest.Mock).mockResolvedValue(undefined);
    render(
      <ApplicationActions applicationId="a1" applicationName="fraud-svc" versions={versions} />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Delete draft version 1.0' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete version' }));
    await waitFor(() =>
      expect(api.deleteApplicationVersion).toHaveBeenCalledWith('a1', 'v1')
    );
  });

  it('surfaces version.not_draft 409 detail, not a generic failure', async () => {
    (api.deleteApplicationVersion as jest.Mock).mockRejectedValue(
      new Error('Only draft versions may be deleted'),
    );
    render(
      <ApplicationActions applicationId="a1" applicationName="fraud-svc" versions={versions} />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Delete draft version 1.0' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete version' }));
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Only draft versions may be deleted')
    );
    expect(screen.queryByText('Failed to delete version')).toBeNull();
  });
});
