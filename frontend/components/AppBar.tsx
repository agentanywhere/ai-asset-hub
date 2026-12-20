'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { api, type UserRead } from '@/lib/api';
import { ThemeToggle } from '@/components/ThemeToggle';

export function AppBar() {
  const router = useRouter();
  const [user, setUser] = useState<UserRead | null>(null);

  useEffect(() => {
    api.getMe().then(setUser).catch(() => setUser(null));
  }, []);

  async function handleLogout() {
    await api.logout();
    router.push('/login');
    router.refresh();
  }

  return (
    <header className="app-bar">
      <div className="app-bar-brand">
        <span className="app-bar-title">AI Asset Hub</span>
        <span className="app-bar-meta">Discover &amp; govern AI assets</span>
      </div>
      <div className="app-bar-user">
        <ThemeToggle />
        {user && (
          <>
            <div className="app-bar-identity">
              <span className="app-bar-email">{user.email}</span>
              <span className="app-bar-role">{user.role}</span>
            </div>
            <nav className="app-bar-actions" aria-label="Account">
              <a href="/settings/profile" className="btn btn-ghost btn-sm">
                Profile
              </a>
              {(user.role === 'admin' || user.role === 'editor') && (
                <a href="/admin/governance" className="btn btn-ghost btn-sm">
                  Governance
                </a>
              )}
              {user.role === 'admin' && (
                <>
                  <a href="/settings/api-keys" className="btn btn-ghost btn-sm">
                    API keys
                  </a>
                  <a href="/admin/observability" className="btn btn-ghost btn-sm">
                    Observability
                  </a>
                  <a href="/admin/audit" className="btn btn-ghost btn-sm">
                    Audit
                  </a>
                </>
              )}
              <button type="button" onClick={handleLogout} className="btn btn-ghost btn-sm">
                Sign out
              </button>
            </nav>
          </>
        )}
      </div>
    </header>
  );
}
