'use client';

import { useState } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { SettingsNavTabs } from '@/components/SettingsNavTabs';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';

export default function ProfileSettingsPage() {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    if (newPassword.length < 8) {
      setErr('New password must be at least 8 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setErr('New password and confirmation do not match.');
      return;
    }
    setBusy(true);
    try {
      await api.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setMsg('Password updated. Use your new password next time you sign in.');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Could not change password');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'Profile & password' }]} />
      <header className="page-header">
        <h1 className="page-title">Profile &amp; password</h1>
        <p className="page-subtitle">
          Change the password for your account (for example after an admin invite). If you forgot it, sign out and use{' '}
          <Link href="/login/forgot-password">Forgot password</Link> on the login page (requires SMTP on the server).
          If you use SSO only, your IdP controls credentials — this form still updates the password hash stored here when applicable.
        </p>
        <p style={{ marginTop: '0.5rem' }}>
          <Link href="/" className="breadcrumbs-link">← Catalog</Link>
        </p>
      </header>

      <SettingsNavTabs />

      <Card className="content-card" style={{ maxWidth: 480 }}>
        <CardHeader>
          <CardTitle>Change password</CardTitle>
        </CardHeader>
        <CardContent>
          {msg && <p className="help-callout" style={{ marginBottom: '1rem' }}>{msg}</p>}
          {err && (
            <p style={{ color: 'var(--danger)', marginBottom: '1rem', fontSize: '0.875rem' }}>{err}</p>
          )}
          <form onSubmit={(e) => void submit(e)} style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
            <div>
              <label className="label" htmlFor="current-password">Current password</label>
              <Input
                id="current-password"
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="new-password">New password (min 8 characters)</label>
              <Input
                id="new-password"
                type="password"
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
                minLength={8}
              />
            </div>
            <div>
              <label className="label" htmlFor="confirm-password">Confirm new password</label>
              <Input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
                minLength={8}
              />
            </div>
            <Button type="submit" disabled={busy}>
              {busy ? 'Updating…' : 'Update password'}
            </Button>
          </form>
        </CardContent>
      </Card>
    </>
  );
}
