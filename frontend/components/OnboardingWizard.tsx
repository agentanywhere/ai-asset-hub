'use client';

import { useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import {
  LayoutDashboard,
  Search,
  PackagePlus,
  LifeBuoy,
  Sparkles,
  ChevronLeft,
  ChevronRight,
  X,
} from 'lucide-react';

export const ONBOARDING_DISMISSED_KEY = 'aihub_onboarding_dismissed';

type OnboardingWizardProps = {
  /** Total asset count from server (includes auto-seeded demo data when enabled). */
  hasData: boolean;
  isAdmin: boolean;
  /** Commercial deployment (`EDITION=enterprise`); shows governance hint for admins. */
  isEnterprise?: boolean;
};

export function OnboardingWizard({ hasData, isAdmin, isEnterprise = false }: OnboardingWizardProps) {
  const [mounted, setMounted] = useState(false);
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState(0);

  useEffect(() => {
    try {
      if (typeof window !== 'undefined' && localStorage.getItem(ONBOARDING_DISMISSED_KEY) !== '1') {
        setOpen(true);
      }
    } finally {
      setMounted(true);
    }
  }, []);

  const dismissForever = useCallback(() => {
    try {
      localStorage.setItem(ONBOARDING_DISMISSED_KEY, '1');
    } catch {
      /* ignore quota / private mode */
    }
    setOpen(false);
  }, []);

  const goNext = useCallback(() => {
    setStep((s) => Math.min(s + 1, 4));
  }, []);

  const goBack = useCallback(() => {
    setStep((s) => Math.max(s - 1, 0));
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') dismissForever();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, dismissForever]);

  if (!mounted || !open) return null;

  const steps = [
    {
      icon: Sparkles,
      title: 'Welcome to AI Asset Hub',
      body: (
        <>
          <p>
            A self-hosted catalog for <strong>models</strong>, <strong>datasets</strong>, <strong>prompts</strong>,
            applications, tools, and <strong>artifacts</strong>. Use it to register assets once and discover them
            across teams.
          </p>
          <p className="onboarding-wizard-hint">This tour takes under a minute. You can dismiss it anytime.</p>
        </>
      ),
    },
    {
      icon: LayoutDashboard,
      title: 'Navigate from the sidebar',
      body: (
        <>
          <p>
            <strong>Asset catalog</strong> is your dashboard. Open <strong>Search</strong> for global discovery, or jump
            straight to <strong>Models</strong>, <strong>Datasets</strong>, <strong>Prompts</strong>, or{' '}
            <strong>Artifacts</strong>.
          </p>
          <p>Registries support versioning, tags, and ownership so search and filters stay useful as you scale.</p>
        </>
      ),
    },
    {
      icon: Search,
      title: 'Search everything in one place',
      body: (
        <>
          <p>
            Run a <strong>keyword</strong> query across all asset types, then narrow by type, owner, or tag. If your admin
            has enabled embeddings, you can use <strong>semantic</strong> search on the Search page.
          </p>
          <p>
            Save frequent queries with <strong>Saved searches</strong> so you can rerun them with one click.
          </p>
        </>
      ),
    },
    {
      icon: PackagePlus,
      title: hasData ? 'Your catalog has assets' : 'Populate your catalog',
      body: (
        <>
          {hasData ? (
            <p>
              This hub already shows assets (for example from the built-in demo seed or your team&apos;s registrations).
              Browse the summary cards above or open a registry to add more.
            </p>
          ) : (
            <p>
              Start from an empty catalog by registering a model, dataset, or prompt from the sidebar, or adding artifact
              metadata and files.
            </p>
          )}
          {isAdmin && (
            <p>
              As an <strong>admin</strong>, you can use <strong>Load demo data</strong> on the dashboard anytime to add
              sample models, datasets, prompts, and more for testing.
            </p>
          )}
          {isAdmin && isEnterprise && (
            <p>
              This hub runs the <strong>Commercial</strong> edition: open <Link href="/admin/governance">Governance</Link>{' '}
              to manage organizations, invite users, classification policy, and integration mirrors.
            </p>
          )}
          {!isAdmin && (
            <p>
              Need sample data? Ask an <strong>admin</strong> to load demo data or grant you editor access to register
              assets.
            </p>
          )}
        </>
      ),
    },
    {
      icon: LifeBuoy,
      title: 'Help and documentation',
      body: (
        <>
          <p>
            Open <strong>Help</strong> in the sidebar for install notes, API and CLI tips, and links to the full doc set
            on GitHub.
          </p>
          <p>
            Contextual <strong>(i)</strong> icons on pages explain what you&apos;re looking at without leaving your
            workflow.
          </p>
          <p className="onboarding-wizard-hint">
            You can replay this tour from <Link href="/help">Help</Link> whenever you like.
          </p>
        </>
      ),
    },
  ];

  const current = steps[step];
  const Icon = current.icon;
  const isLast = step === steps.length - 1;

  return (
    <div className="onboarding-backdrop" role="presentation" data-testid="onboarding-backdrop">
      <div
        className="onboarding-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="onboarding-wizard-title"
        aria-describedby="onboarding-wizard-desc"
      >
        <button
          type="button"
          className="onboarding-close"
          onClick={dismissForever}
          aria-label="Close and do not show again"
        >
          <X size={18} strokeWidth={2.2} />
        </button>

        <div className="onboarding-step-icon" aria-hidden>
          <Icon size={28} strokeWidth={2} />
        </div>

        <p className="onboarding-step-label">
          Step {step + 1} of {steps.length}
        </p>
        <h2 id="onboarding-wizard-title" className="onboarding-title">
          {current.title}
        </h2>
        <div id="onboarding-wizard-desc" className="onboarding-body">
          {current.body}
        </div>

        <div className="onboarding-footer">
          <button type="button" className="btn btn-ghost onboarding-dismiss-text" onClick={dismissForever}>
            Don&apos;t show again
          </button>
          <div className="onboarding-nav-buttons">
            {step > 0 ? (
              <button type="button" className="btn btn-ghost" onClick={goBack}>
                <ChevronLeft size={18} />
                Back
              </button>
            ) : (
              <span />
            )}
            {!isLast ? (
              <button type="button" className="btn btn-primary" onClick={goNext}>
                Next
                <ChevronRight size={18} />
              </button>
            ) : (
              <button type="button" className="btn btn-primary" onClick={dismissForever}>
                Done
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
