'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { api, type EditionInfo } from '@/lib/api';

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [devLink, setDevLink] = useState<string | null>(null);
  const [edition, setEdition] = useState<EditionInfo | null>(null);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const ed = await api.getEdition();
        if (!cancelled) setEdition(ed);
      } catch {
        /* edition is optional UX hint */
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const smtpMissing = edition?.smtp_configured === false;

  let frontendMismatch = false;
  const feUrl = edition?.frontend_base_url ?? '';
  if (typeof window !== 'undefined' && feUrl) {
    try {
      const u = new URL(feUrl);
      const feIsLoopback = u.hostname === 'localhost' || u.hostname === '127.0.0.1';
      const pageIsLoopback =
        window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';
      frontendMismatch = feIsLoopback && !pageIsLoopback;
    } catch {
      /* ignore */
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    setErr(null);
    setDevLink(null);
    try {
      const r = await api.forgotPassword({ email: email.trim() });
      setMsg(
        'If an account exists for that email, we sent reset instructions. Check your inbox (and spam). You can close this tab.'
      );
      if (r.reset_url) setDevLink(r.reset_url);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-wrap">
      <div className="login-form-panel" style={{ margin: 'auto', maxWidth: 440 }}>
        <div className="login-form-card">
          <h2 className="login-form-title">Forgot password</h2>
          <p className="login-form-subtitle">
            Enter your email. The API always responds success (to prevent email guessing). Mail is only delivered when the
            server has SMTP configured and <code className="mono" style={{ fontSize: '0.75rem' }}>FRONTEND_BASE_URL</code>{' '}
            matches the URL users open so reset links work.
          </p>
          {smtpMissing && (
            <p className="login-error" role="status" style={{ marginBottom: '1rem' }}>
              This deployment reports SMTP is not configured. Password-reset messages will not be delivered until operators
              set <code className="mono">SMTP_HOST</code> (and related variables).
            </p>
          )}
          {frontendMismatch && (
            <p className="login-error" role="status" style={{ marginBottom: '1rem' }}>
              The API&apos;s <code className="mono">FRONTEND_BASE_URL</code> looks like localhost, but you opened this page on
              another host. Reset links in email would point at the wrong place — set{' '}
              <code className="mono">FRONTEND_BASE_URL</code> to your real UI URL.
            </p>
          )}
          {msg && (
            <p className="help-callout" role="status" style={{ marginBottom: '1rem' }}>
              {msg}
            </p>
          )}
          {devLink && (
            <div className="help-callout" style={{ marginBottom: '1rem', wordBreak: 'break-all' }}>
              <strong>Dev link:</strong> <a href={devLink}>{devLink}</a>
            </div>
          )}
          {err && <p className="login-error" role="alert">{err}</p>}
          <form onSubmit={(e) => void submit(e)} className="login-form">
            <label htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="login-input"
              disabled={busy}
            />
            <button type="submit" disabled={busy} className="btn btn-primary login-btn">
              {busy ? 'Sending…' : 'Send reset link'}
            </button>
          </form>
          <p style={{ marginTop: '1rem', fontSize: '0.8125rem' }}>
            Operators: enable <code className="mono">PASSWORD_RESET_RETURN_LINK_DEBUG</code> only on trusted dev stacks — it
            returns the reset URL in JSON.
          </p>
          <p style={{ marginTop: '0.5rem', fontSize: '0.8125rem' }}>
            <Link href="/login" className="breadcrumbs-link">← Back to sign in</Link>
          </p>
        </div>
      </div>
    </main>
  );
}
