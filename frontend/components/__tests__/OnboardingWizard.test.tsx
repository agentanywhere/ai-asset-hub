import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { OnboardingWizard, ONBOARDING_DISMISSED_KEY } from '@/components/OnboardingWizard';

describe('OnboardingWizard', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('shows tour when not dismissed and advances steps', async () => {
    render(<OnboardingWizard hasData isAdmin />);

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument();
    });
    expect(screen.getByText(/welcome to ai asset hub/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /next/i }));
    expect(screen.getByText(/navigate from the sidebar/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /don't show again/i }));
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
    expect(localStorage.getItem(ONBOARDING_DISMISSED_KEY)).toBe('1');
  });

  it('does not open when previously dismissed', async () => {
    localStorage.setItem(ONBOARDING_DISMISSED_KEY, '1');
    render(<OnboardingWizard hasData={false} isAdmin={false} />);
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
  });
});
