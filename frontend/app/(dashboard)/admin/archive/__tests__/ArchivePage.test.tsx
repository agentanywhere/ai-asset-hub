import { render, screen, waitFor } from '@testing-library/react';
import ArchivePage from '../page';

jest.mock('@/lib/api', () => ({
  api: {
    getArchivedAssets: jest.fn(),
    restoreAsset: jest.fn(),
    purgeAsset: jest.fn(),
  },
}));

jest.mock('@/components/Breadcrumbs', () => ({
  Breadcrumbs: () => null,
}));

jest.mock('@/components/asset/ArchiveDialog', () => ({
  ArchiveDialog: () => null,
}));

import { api } from '@/lib/api';

describe('ArchivePage', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('surfaces load failures as errors instead of an empty archive', async () => {
    (api.getArchivedAssets as jest.Mock).mockRejectedValue(new Error('HTTP 404: Not Found'));
    render(<ArchivePage />);
    await waitFor(() => expect(screen.getByText('HTTP 404: Not Found')).toBeInTheDocument());
    expect(screen.queryByText('Archive is empty')).not.toBeInTheDocument();
  });

  it('shows empty state when the archive list is genuinely empty', async () => {
    (api.getArchivedAssets as jest.Mock).mockResolvedValue({
      models: [],
      datasets: [],
      prompts: [],
      applications: [],
      tools: [],
      artifacts: [],
      modules: [],
    });
    render(<ArchivePage />);
    await waitFor(() => expect(screen.getByText('Archive is empty')).toBeInTheDocument());
  });
});
