import { render, screen, waitFor } from '@testing-library/react';
import { VersionStamp, resetEditionCache } from '../VersionStamp';

jest.mock('@/lib/api', () => ({
  api: {
    getEdition: jest.fn(),
  },
}));

import { api } from '@/lib/api';

const getEdition = api.getEdition as jest.Mock;

describe('VersionStamp', () => {
  beforeEach(() => {
    resetEditionCache();
    getEdition.mockReset();
  });

  it('renders the version and Enterprise identity once loaded', async () => {
    getEdition.mockResolvedValue({
      edition: 'enterprise',
      version: 'v0.4.1',
    });

    render(<VersionStamp />);

    await waitFor(() => {
      expect(screen.getByTestId('app-version')).toHaveTextContent('v0.4.1 · Enterprise');
    });
    expect(screen.getByTestId('app-version')).toHaveClass('app-version--enterprise');
    expect(getEdition).toHaveBeenCalledTimes(1);
  });

  it('renders Community identity and reuses the edition cache across mounts', async () => {
    getEdition.mockResolvedValue({
      edition: 'community',
      version: 'dev',
    });

    const { unmount } = render(<VersionStamp />);
    await waitFor(() => {
      expect(screen.getByTestId('app-version')).toHaveTextContent('dev · Community');
    });
    expect(screen.getByTestId('app-version')).toHaveClass('app-version--community');
    unmount();

    render(<VersionStamp className="app-version-login" />);
    await waitFor(() => {
      expect(screen.getByTestId('app-version')).toHaveTextContent('dev · Community');
    });
    expect(screen.getByTestId('app-version')).toHaveClass(
      'app-version--community',
      'app-version-login',
    );
    expect(getEdition).toHaveBeenCalledTimes(1);
  });

  it('renders nothing when edition fetch fails', async () => {
    getEdition.mockRejectedValue(new Error('offline'));
    const { container } = render(<VersionStamp />);
    await waitFor(() => {
      expect(getEdition).toHaveBeenCalled();
    });
    expect(container.querySelector('[data-testid="app-version"]')).toBeNull();
  });
});
