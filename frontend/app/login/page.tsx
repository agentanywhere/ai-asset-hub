'use client';

import { Suspense, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { api, type EditionInfo } from '@/lib/api';
import { VersionStamp, loadEditionOnce, resetEditionCache } from '@/components/VersionStamp';

function buildOidcStartUrl(organizationId: string, orgSlug: string): string {
  const base = '/api/v1/auth/oidc/start';
  const q = new URLSearchParams();
  const id = organizationId.trim();
  const slug = orgSlug.trim();
  if (id) q.set('organization_id', id);
  else if (slug) q.set('org_slug', slug);
  const s = q.toString();
  return s ? `${base}?${s}` : base;
}

function buildSamlLoginUrl(organizationId: string): string {
  const base = '/api/v1/auth/saml/login';
  const id = organizationId.trim();
  return id ? `${base}?organization_id=${encodeURIComponent(id)}` : base;
}

function LoginPageContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [edition, setEdition] = useState<EditionInfo | null>(null);
  const [oidcEnabled, setOidcEnabled] = useState(false);
  const [samlEnabled, setSamlEnabled] = useState(false);
  const [orgLoginSupported, setOrgLoginSupported] = useState(false);
  const [oidcSsoLabel, setOidcSsoLabel] = useState('Sign in with SSO');
  const [orgIdForSso, setOrgIdForSso] = useState('');
  const [orgSlugForSso, setOrgSlugForSso] = useState('');

  useEffect(() => {
    const oid = searchParams.get('organization_id') || '';
    const slug = searchParams.get('org_slug') || '';
    if (oid) setOrgIdForSso(oid);
    if (slug) setOrgSlugForSso(slug);
  }, [searchParams]);

  useEffect(() => {
    resetEditionCache();
    void loadEditionOnce()
      .then(async (deployment) => {
        setEdition(deployment);
        if (deployment?.edition !== 'enterprise') return;
        await Promise.all([
          api.getOidcConfig().then((c) => {
            setOidcEnabled(c.enabled);
            setOrgLoginSupported(Boolean(c.organization_login_supported));
            if (c.sso_button_label) setOidcSsoLabel(c.sso_button_label);
          }).catch(() => {
            setOidcEnabled(false);
            setOrgLoginSupported(false);
          }),
          api.getSamlConfig().then((c) => {
            setSamlEnabled(c.enabled);
            if (c.organization_login_supported) setOrgLoginSupported(true);
          }).catch(() => setSamlEnabled(false)),
        ]);
      })
      .catch(() => setEdition(null));
  }, []);

  useEffect(() => {
    const lb = edition?.login_branding;
    if (lb?.sso_button_label) setOidcSsoLabel(lb.sso_button_label);
  }, [edition]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await api.login(email, password);
      router.push('/');
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign in failed. Check your email and password.');
    } finally {
      setLoading(false);
    }
  }

  function fillDemo() {
    const demo = edition?.demo_credentials;
    if (!demo?.email || !demo.password) return;
    setEmail(demo.email);
    setPassword(demo.password);
    setError('');
  }

  const branding = edition?.login_branding;
  const demoCredentials = edition?.demo_credentials ?? null;
  const productName = (branding?.product_name || '').trim();
  const productTagline = (branding?.tagline || '').trim();
  const ssoLabel = (branding?.sso_button_label || '').trim() || oidcSsoLabel;

  const oidcHref = buildOidcStartUrl(orgIdForSso, orgSlugForSso);
  const samlHref = buildSamlLoginUrl(orgIdForSso);

  return (
    <main className="login-wrap" data-testid="login-root">
      <section className="login-hero" aria-labelledby="login-hero-title">
        <div className="login-hero-bg" aria-hidden="true" />

        <div className="login-hero-content">
          <p className="login-hero-eyebrow">Provenance · Policy · Proof</p>
          <h2 id="login-hero-title" className="login-hero-title">
            AI Asset Hub
          </h2>
          <p className="login-hero-subtitle">
            Cryptographically signed, jurisdiction-aware model and dataset catalog
          </p>

          <div className="login-trust-badges" aria-label="Platform trust features">
            <span className="login-trust-badge"><i aria-hidden="true" />Ed25519-signed</span>
            <span className="login-trust-badge"><i aria-hidden="true" />Region-aware</span>
            <span className="login-trust-badge"><i aria-hidden="true" />Audit-ready</span>
          </div>

          {/* Decorative receipt motif — the governance promise rendered as an artifact. */}
          <div className="login-attestation" aria-hidden="true">
            <p className="login-attestation-label">Registry attestation</p>
            <div className="login-attestation-row">
              <span>ED25519 SIGNATURE</span>
              <span className="login-attestation-ok">VERIFIED</span>
            </div>
            <div className="login-attestation-row">
              <span>JURISDICTION POLICY</span>
              <span className="login-attestation-ok">ENFORCED</span>
            </div>
            <p className="login-attestation-hash">sha256:9f2c41d8a606c3b7…7e4bc0e81a37</p>
          </div>
        </div>

        <div className="login-hero-tricolour" aria-hidden="true" />
      </section>

      <div className="login-form-panel">
        <div className="login-form-wrapper">
          <div className="login-form-header">
            <h1 className="login-logo">
              {productName ? (
                productName
              ) : (
                <>
                  <span className="login-logo-accent">AI</span> Asset Hub
                </>
              )}
            </h1>
            {productTagline && <p className="login-brand-tagline">{productTagline}</p>}
          </div>

          <div className="login-form-card">
            <h2 className="login-form-title">Sign in to your catalog</h2>

            <form onSubmit={handleSubmit} className="login-form">
              <div className="login-form-group">
                <label htmlFor="email">Email address</label>
                <input
                  id="email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@company.com"
                  required
                  className={`login-input${error ? ' has-error' : ''}`}
                  disabled={loading}
                />
              </div>

              <div className="login-form-group">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <label htmlFor="password">Password</label>
                  <Link href="/login/forgot-password" className="login-forgot">
                    Forgot?
                  </Link>
                </div>
                <input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  required
                  className={`login-input${error ? ' has-error' : ''}`}
                  disabled={loading}
                />
              </div>

              {error && <p className="login-error" role="alert">{error}</p>}

              <button type="submit" disabled={loading} className="login-btn-primary">
                {loading ? 'Signing in…' : 'Sign in'}
              </button>
            </form>

            {(oidcEnabled || samlEnabled) && (
              <>
                <div className="login-divider">
                  <span>Or</span>
                </div>
                <div className="login-sso-buttons">
                  {oidcEnabled && (
                    <a href={oidcHref} className="login-sso-btn">
                      {ssoLabel}
                    </a>
                  )}
                  {samlEnabled && (
                    <a href={samlHref} className="login-sso-btn">
                      Continue with SAML
                    </a>
                  )}
                </div>

                {orgLoginSupported && (
                  <div className="login-org-section">
                    <p className="login-org-label">Organization (optional)</p>
                    <input
                      className="login-input login-org-input"
                      value={orgIdForSso}
                      onChange={(e) => setOrgIdForSso(e.target.value)}
                      placeholder="Enter org UUID or slug"
                      autoComplete="off"
                    />
                  </div>
                )}
              </>
            )}

            {demoCredentials && (
              <div className="login-footer">
                <section
                  className="login-demo-section"
                  data-testid="login-demo"
                  aria-label="Demo credentials"
                >
                  <p className="login-demo-label">Demo credentials:</p>
                  <code className="login-demo-code">
                    {demoCredentials.email} / {demoCredentials.password}
                  </code>
                  <button type="button" onClick={fillDemo} className="login-demo-btn">
                    Use demo
                  </button>
                </section>
              </div>
            )}
          </div>

          <p className="login-docs">
            New here? See the{' '}
            <Link href="/quickstart" className="login-docs-link">
              quick start
            </Link>
            .
          </p>
          <VersionStamp className="app-version-login" />
        </div>
      </div>
    </main>
  );
}

function LoginFallback() {
  return (
    <div className="login-wrap">
      <div className="login-form-panel" style={{ justifyContent: 'center' }}>
        <div className="login-form-wrapper">
          <p style={{ textAlign: 'center', color: 'var(--text-muted)' }}>Loading…</p>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<LoginFallback />}>
      <LoginPageContent />
    </Suspense>
  );
}
