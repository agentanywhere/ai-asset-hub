import Link from 'next/link';

/**
 * Public quick start (no auth). This route mirrors docs/QUICKSTART.md for anyone
 * who reaches the product before reading the repository documentation.
 */
export default function QuickstartPage() {
  return (
    <main className="login-wrap" data-testid="quickstart-root">
      <div className="login-form-panel" style={{ gridColumn: '1 / -1' }}>
        <div className="login-form-wrapper" style={{ maxWidth: '42rem' }}>
          <p className="login-docs" style={{ marginBottom: '1rem' }}>
            <Link href="/login" className="login-docs-link">
              ← Back to sign in
            </Link>
          </p>
          <h1 className="login-logo" style={{ marginBottom: '0.75rem' }}>
            Quick start
          </h1>
          <p className="login-brand-tagline" style={{ marginBottom: '1.5rem' }}>
            Get AI Asset Hub running in a few minutes. Full install options live in the
            repository docs when you have source access.
          </p>

          <div className="login-form-card" style={{ textAlign: 'left' }}>
            <h2 className="login-form-title">Run with Docker</h2>
            <p style={{ color: 'var(--sov-dim)', marginBottom: '0.75rem' }}>
              From the repository root:
            </p>
            <pre
              className="help-code"
              style={{
                marginBottom: '1rem',
                padding: '0.75rem 1rem',
                overflow: 'auto',
                background: 'var(--sov-sunken)',
                borderRadius: '0.5rem',
              }}
            >
              docker compose up --build
            </pre>
            <p style={{ color: 'var(--sov-dim)', marginBottom: '0.75rem' }}>
              Wait until services are healthy, then open:
            </p>
            <ul style={{ color: 'var(--sov-text)', marginBottom: '1.25rem', paddingLeft: '1.25rem' }}>
              <li>
                <strong>Web UI</strong> — http://localhost:9000
              </li>
              <li>
                <strong>REST API</strong> — http://localhost:9001
              </li>
              <li>
                <strong>API docs</strong> — http://localhost:9001/api/docs
              </li>
            </ul>

            <h2 className="login-form-title">Sign in</h2>
            <p style={{ color: 'var(--sov-dim)', marginBottom: '0.75rem' }}>
              Open the UI and sign in with the admin credentials from your environment
              (<code>ADMIN_EMAIL</code> / <code>ADMIN_PASSWORD</code>). Fresh clones without
              a <code>.env</code> use the documented local defaults. Production must set
              strong secrets; never ship the defaults.
            </p>

            <h2 className="login-form-title">Try the product</h2>
            <ol style={{ color: 'var(--sov-text)', paddingLeft: '1.25rem', marginBottom: 0 }}>
              <li>Open the asset catalog dashboard after sign-in.</li>
              <li>Use Search across models, datasets, prompts, and other types.</li>
              <li>Browse registries from the sidebar; open Help once signed in for the in-app guide.</li>
            </ol>
          </div>
        </div>
      </div>
    </main>
  );
}
