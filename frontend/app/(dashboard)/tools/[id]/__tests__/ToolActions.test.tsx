import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { ToolActions } from '../ToolActions';

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn(), refresh: jest.fn() }),
}));

jest.mock('@/lib/api', () => ({
  api: {
    createToolVersion: jest.fn(),
    archiveAsset: jest.fn(),
    verifyVersionContent: jest.fn(),
    setVersionLifecycle: jest.fn(),
    attachVersionEndpoint: jest.fn(),
    attachVersionExternalUri: jest.fn(),
    uploadVersionContent: jest.fn(),
    deleteToolVersion: jest.fn(),
  },
}));

import { api } from '@/lib/api';

const versions = [
  {
    id: 'v1',
    tool_id: 't1',
    version: '1.0',
    changelog: null,
    deployment_environment: 'production',
    content_kind: 'endpoint',
    endpoint_url: 'https://tools.example/mcp',
    checksum_sha256: null,
    lifecycle_status: 'draft',
    created_at: '2026-01-01T00:00:00Z',
  },
];

describe('ToolActions', () => {
  beforeEach(() => jest.clearAllMocks());

  it('renders edit link and location column', () => {
    render(<ToolActions toolId="t1" toolName="mcp-search" versions={versions} />);
    expect(screen.getByRole('link', { name: 'Edit' })).toHaveAttribute('href', '/tools/t1/edit');
    expect(screen.getByText('https://tools.example/mcp')).toBeInTheDocument();
  });

  it('archived variant shows restore banner', () => {
    render(
      <ToolActions toolId="t1" toolName="mcp-search" versions={versions} archivedAt="2026-01-02T00:00:00Z" />
    );
    expect(screen.getByText('Archived')).toBeInTheDocument();
  });

  it('primary add version interaction', async () => {
    (api.createToolVersion as jest.Mock).mockResolvedValue({ ...versions[0], id: 'v2', version: '2.0' });
    render(<ToolActions toolId="t1" toolName="mcp-search" versions={versions} />);
    fireEvent.click(screen.getByRole('button', { name: 'Add version' }));
    fireEvent.change(screen.getByLabelText(/Version/), { target: { value: '2.0' } });
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Add version' }));
    await waitFor(() =>
      expect(api.createToolVersion).toHaveBeenCalledWith('t1', expect.objectContaining({ version: '2.0' }))
    );
  });

  it('archive error state', async () => {
    (api.archiveAsset as jest.Mock).mockRejectedValue(new Error('held'));
    render(<ToolActions toolId="t1" toolName="mcp-search" versions={versions} />);
    fireEvent.click(screen.getByRole('button', { name: 'Archive' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Archive' }));
    await waitFor(() => expect(screen.getByText('held')).toBeInTheDocument());
  });

  it('edit link keyboard focus', () => {
    render(<ToolActions toolId="t1" toolName="mcp-search" versions={versions} />);
    const edit = screen.getByRole('link', { name: 'Edit' });
    edit.focus();
    expect(edit).toHaveFocus();
  });

  it('calls deleteToolVersion with the right arguments', async () => {
    (api.deleteToolVersion as jest.Mock).mockResolvedValue(undefined);
    render(<ToolActions toolId="t1" toolName="mcp-search" versions={versions} />);
    fireEvent.click(screen.getByRole('button', { name: 'Delete draft version 1.0' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete version' }));
    await waitFor(() => expect(api.deleteToolVersion).toHaveBeenCalledWith('t1', 'v1'));
  });
});
