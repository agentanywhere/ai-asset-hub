'use client';

import { Suspense, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { api } from '@/lib/api';

function ResetPasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get('token') ?? '';

  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    if (!token.trim()) {
      setErr('Missing token. Open the link from your email again.');
      return;
    }
    if (password.length < 8) {
      setErr('Password must be at least 8 characters.');
      return;
    }
    if (password !== confirm) {
      setErr('Passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      await api.resetPassword({ token: token.trim(), new_password: password });
      router.push('/login');
      router.refresh();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Reset failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-wrap">
      <div className="login-form-panel" style={{ margin: 'auto', maxWidth: 440 }}>
        <div className="login-form-card">
          <h2 className="login-form-title">Set new password</h2>
          <p className="login-form-subtitle">Choose a new password for your account.</p>
          {err && <p className="login-error" role="alert">{err}</p>}
          <form onSubmit={(e) => void submit(e)} className="login-form">
            <label htmlFor="pw">New password</label>
            <input
              id="pw"
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={8}
              required
              className="login-input"
              disabled={busy}
            />
            <label htmlFor="pw2">Confirm password</label>
            <input
              id="pw2"
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              minLength={8}
              required
              className="login-input"
              disabled={busy}
            />
            <button type="submit" disabled={busy} className="btn btn-primary login-btn">
              {busy ? 'Updating…' : 'Update password'}
            </button>
          </form>
          <p style={{ marginTop: '1rem', fontSize: '0.8125rem' }}>
            <Link href="/login" className="breadcrumbs-link">← Back to sign in</Link>
          </p>
        </div>
      </div>
    </main>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<div className="login-wrap"><p className="login-form-subtitle" style={{ textAlign: 'center', padding: '2rem' }}>Loading…</p></div>}>
      <ResetPasswordForm />
    </Suspense>
  );
}
