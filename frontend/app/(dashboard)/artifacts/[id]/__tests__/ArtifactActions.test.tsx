import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { ArtifactActions } from '../ArtifactActions';

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn(), refresh: jest.fn() }),
}));

jest.mock('@/lib/api', () => ({
  api: {
    createArtifactVersion: jest.fn(),
    archiveAsset: jest.fn(),
    verifyVersionContent: jest.fn(),
    setVersionLifecycle: jest.fn(),
    uploadVersionContent: jest.fn(),
    attachVersionExternalUri: jest.fn(),
    getVersionContentDownloadUrl: jest.fn(),
    getArtifactDownloadUrl: jest.fn(),
    deleteArtifactVersion: jest.fn(),
    streamVersionContentDownload: jest.fn(),
  },
}));

import { api } from '@/lib/api';

const versions = [
  {
    id: 'v1',
    artifact_id: 'art1',
    version: '1.0',
    changelog: null,
    content_kind: 'uploaded',
    storage_path: 'artifacts/art1/1.0/weights.bin',
    checksum_sha256: 'abc123def456',
    file_size: 100,
    lifecycle_status: 'draft',
    created_at: '2026-01-01T00:00:00Z',
  },
];

describe('ArtifactActions', () => {
  beforeEach(() => jest.clearAllMocks());

  it('renders edit and version location', () => {
    render(
      <ArtifactActions artifactId="art1" artifactName="weights.bin" versions={versions} />
    );
    expect(screen.getByRole('link', { name: 'Edit' })).toHaveAttribute('href', '/artifacts/art1/edit');
    expect(screen.getAllByText('artifacts/art1/1.0/weights.bin').length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: 'Download file' })).toBeInTheDocument();
  });

  it('archived variant', () => {
    render(
      <ArtifactActions
        artifactId="art1"
        artifactName="weights.bin"
        versions={versions}
        archivedAt="2026-01-02T00:00:00Z"
      />
    );
    expect(screen.getByText('Archived')).toBeInTheDocument();
  });

  it('primary add version', async () => {
    (api.createArtifactVersion as jest.Mock).mockResolvedValue({ ...versions[0], id: 'v2', version: '1.1' });
    render(<ArtifactActions artifactId="art1" artifactName="weights.bin" versions={versions} />);
    fireEvent.click(screen.getByRole('button', { name: 'Add version' }));
    fireEvent.change(screen.getByLabelText(/Version/), { target: { value: '1.1' } });
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Add version' }));
    await waitFor(() =>
      expect(api.createArtifactVersion).toHaveBeenCalledWith(
        'art1',
        expect.objectContaining({ version: '1.1' }),
      )
    );
  });

  it('download interaction uses streaming client', async () => {
    (api.streamVersionContentDownload as jest.Mock).mockResolvedValue({
      url: '/api/v1/artifacts/art1/versions/v1/content/download',
      filename: 'weights.bin',
    });
    const clickSpy = jest.fn();
    const origCreate = document.createElement.bind(document);
    jest.spyOn(document, 'createElement').mockImplementation((tag: string) => {
      const el = origCreate(tag);
      if (tag === 'a') el.click = clickSpy;
      return el;
    });
    render(<ArtifactActions artifactId="art1" artifactName="weights.bin" versions={versions} />);
    fireEvent.click(screen.getByRole('button', { name: 'Download file' }));
    await waitFor(() =>
      expect(api.streamVersionContentDownload).toHaveBeenCalledWith('artifacts', 'art1', 'v1')
    );
    await waitFor(() => expect(clickSpy).toHaveBeenCalled());
    (document.createElement as jest.Mock).mockRestore();
  });

  it('edit keyboard focus', () => {
    render(<ArtifactActions artifactId="art1" artifactName="weights.bin" versions={versions} />);
    const edit = screen.getByRole('link', { name: 'Edit' });
    edit.focus();
    expect(edit).toHaveFocus();
  });

  it('calls deleteArtifactVersion with the right arguments', async () => {
    (api.deleteArtifactVersion as jest.Mock).mockResolvedValue(undefined);
    render(<ArtifactActions artifactId="art1" artifactName="weights.bin" versions={versions} />);
    fireEvent.click(screen.getByRole('button', { name: 'Delete draft version 1.0' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete version' }));
    await waitFor(() => expect(api.deleteArtifactVersion).toHaveBeenCalledWith('art1', 'v1'));
  });
});
