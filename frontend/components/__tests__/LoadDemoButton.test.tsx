import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { LoadDemoButton } from '@/components/LoadDemoButton';
import { api } from '@/lib/api';

jest.mock('@/lib/api', () => ({
  api: {
    seedDemo: jest.fn(),
  },
}));

jest.mock('next/navigation', () => ({
  useRouter: () => ({ refresh: jest.fn() }),
}));

const seedOk = (): Promise<{ status: string }> => Promise.resolve({ status: 'ok' });

describe('LoadDemoButton', () => {
  beforeEach(() => {
    jest.mocked(api.seedDemo).mockImplementation(seedOk);
  });

  it('calls seedDemo and shows loading state', async () => {
    let resolveSeed: (v: { status: string }) => void = () => {};
    const seedPromise = new Promise<{ status: string }>((r) => {
      resolveSeed = r;
    });
    jest.mocked(api.seedDemo).mockReturnValue(seedPromise);

    render(<LoadDemoButton />);
    fireEvent.click(screen.getByRole('button', { name: /load demo data/i }));
    expect(screen.getByRole('button', { name: /loading/i })).toBeDisabled();

    resolveSeed({ status: 'ok' });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /demo loaded/i })).toBeInTheDocument();
    });
    expect(api.seedDemo).toHaveBeenCalledTimes(1);
  });

  it('supports primary variant attribute', () => {
    render(<LoadDemoButton variant="primary" />);
    const btn = screen.getByRole('button', { name: /load demo data/i });
    expect(btn).toHaveAttribute('data-variant', 'primary');
  });
});
