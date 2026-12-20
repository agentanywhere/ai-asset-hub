import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { RestoreBanner } from '../RestoreBanner';

jest.mock('@/lib/api', () => ({
  api: {
    restoreAsset: jest.fn(),
  },
}));

import { api } from '@/lib/api';
const mockRestoreAsset = api.restoreAsset as jest.MockedFunction<typeof api.restoreAsset>;

describe('RestoreBanner', () => {
  beforeEach(() => jest.clearAllMocks());

  it('renders the archived banner with asset name', () => {
    render(
      <RestoreBanner assetType="models" assetId="123" assetName="fraud-classifier" />
    );
    expect(screen.getByText('Archived')).toBeInTheDocument();
    expect(screen.getByText(/fraud-classifier/)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toBeInTheDocument();
  });

  it('shows the restore button', () => {
    render(
      <RestoreBanner assetType="models" assetId="123" assetName="test-model" />
    );
    expect(screen.getByRole('button', { name: 'Restore to catalogue' })).toBeInTheDocument();
  });

  it('calls api.restoreAsset when restore button is clicked', async () => {
    mockRestoreAsset.mockResolvedValue(undefined as never);
    const onRestored = jest.fn();
    render(
      <RestoreBanner
        assetType="models"
        assetId="abc-123"
        assetName="test-model"
        onRestored={onRestored}
      />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Restore to catalogue' }));
    await waitFor(() => expect(mockRestoreAsset).toHaveBeenCalledWith('models', 'abc-123'));
    await waitFor(() => expect(onRestored).toHaveBeenCalled());
  });

  it('shows error when restore fails', async () => {
    mockRestoreAsset.mockRejectedValue(new Error('Forbidden'));
    render(
      <RestoreBanner assetType="models" assetId="123" assetName="test-model" />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Restore to catalogue' }));
    await waitFor(() => expect(screen.getByText('Forbidden')).toBeInTheDocument());
  });

  it('shows loading state during restore', async () => {
    let resolve: () => void;
    mockRestoreAsset.mockReturnValue(new Promise((res) => { resolve = () => res(undefined as never); }));
    render(
      <RestoreBanner assetType="models" assetId="123" assetName="test-model" />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Restore to catalogue' }));
    expect(screen.getByText('Restoring…')).toBeInTheDocument();
    resolve!();
  });
});
