import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { VersionContentDownloadButton } from '../VersionContentDownloadButton';

jest.mock('@/lib/api', () => ({
  api: {
    streamVersionContentDownload: jest.fn(),
  },
}));

import { api } from '@/lib/api';

describe('VersionContentDownloadButton', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('calls streamVersionContentDownload for artifacts', async () => {
    (api.streamVersionContentDownload as jest.Mock).mockResolvedValue({
      url: '/api/v1/artifacts/art1/versions/v1/content/download',
      filename: 'weights.bin',
    });
    const clickSpy = jest.fn();
    const origCreate = document.createElement.bind(document);
    jest.spyOn(document, 'createElement').mockImplementation((tag: string) => {
      const el = origCreate(tag);
      if (tag === 'a') {
        el.click = clickSpy;
      }
      return el;
    });

    render(
      <VersionContentDownloadButton assetType="artifacts" assetId="art1" versionId="v1" />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Download file' }));
    await waitFor(() =>
      expect(api.streamVersionContentDownload).toHaveBeenCalledWith('artifacts', 'art1', 'v1')
    );
    await waitFor(() => expect(clickSpy).toHaveBeenCalled());
    (document.createElement as jest.Mock).mockRestore();
  });

  it('calls streamVersionContentDownload for models', async () => {
    (api.streamVersionContentDownload as jest.Mock).mockResolvedValue({
      url: '/api/v1/models/m1/versions/v1/content/download',
      filename: 'model.bin',
    });
    const clickSpy = jest.fn();
    const origCreate = document.createElement.bind(document);
    jest.spyOn(document, 'createElement').mockImplementation((tag: string) => {
      const el = origCreate(tag);
      if (tag === 'a') el.click = clickSpy;
      return el;
    });
    render(
      <VersionContentDownloadButton assetType="models" assetId="m1" versionId="v1" />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Download file' }));
    await waitFor(() =>
      expect(api.streamVersionContentDownload).toHaveBeenCalledWith('models', 'm1', 'v1')
    );
    await waitFor(() => expect(clickSpy).toHaveBeenCalled());
    (document.createElement as jest.Mock).mockRestore();
  });

  it('surfaces download failures', async () => {
    (api.streamVersionContentDownload as jest.Mock).mockRejectedValue(
      new Error('Content not uploaded'),
    );
    render(
      <VersionContentDownloadButton assetType="artifacts" assetId="art1" versionId="v1" />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Download file' }));
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Content not uploaded')
    );
  });
});
