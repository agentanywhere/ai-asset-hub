'use client';

import { useRouter } from 'next/navigation';
import { ONBOARDING_DISMISSED_KEY } from '@/components/OnboardingWizard';

/** Clears the welcome tour preference and returns to the dashboard so the tour opens again. */
export function ReplayOnboardingTour() {
  const router = useRouter();

  return (
    <button
      type="button"
      className="btn btn-ghost replay-onboarding-btn"
      onClick={() => {
        try {
          localStorage.removeItem(ONBOARDING_DISMISSED_KEY);
        } catch {
          /* ignore */
        }
        router.push('/');
      }}
    >
      Replay welcome tour
    </button>
  );
}
