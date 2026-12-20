import Link from 'next/link';
import { cookies } from 'next/headers';
import { api, type PendingModuleApproval } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';

async function getPending(cookie: string | undefined): Promise<PendingModuleApproval[]> {
  try {
    return await api.getPendingModuleApprovals(200, cookie);
  } catch {
    return [];
  }
}

export default async function PendingApprovalsPage() {
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  const pending = await getPending(cookie);

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Modules', href: '/modules' }, { label: 'Pending approvals' }]} />
      <header className="page-header" style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
        <div>
          <h1 className="page-title">Pending module approvals</h1>
          <p className="page-subtitle">Admin queue for reviewing module version publication requests.</p>
        </div>
        <HelpIcon title="Pending approvals help">
          <p>
            Lists module versions in <strong>pending_approval</strong> status. Open <strong>Review</strong> to see the
            module, package upload state, and approve or reject.
          </p>
          <p>Approval usually requires an uploaded package; the module detail page shows the full version table and actions.</p>
        </HelpIcon>
      </header>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Module</th>
              <th>Version</th>
              <th>Requested by</th>
              <th>Requested at</th>
              <th>Open</th>
            </tr>
          </thead>
          <tbody>
            {pending.length === 0 ? (
              <tr>
                <td colSpan={5}>
                  <div className="empty-state">
                    <p className="empty-state-title">No pending approvals</p>
                    <p>All module versions are already reviewed.</p>
                  </div>
                </td>
              </tr>
            ) : (
              pending.map((p) => (
                <tr key={p.id}>
                  <td className="cell-muted">{p.module_name}</td>
                  <td className="mono">{p.version}</td>
                  <td className="cell-muted">{p.requested_by_user_id ?? '—'}</td>
                  <td className="cell-muted"><DateTime value={p.created_at} /></td>
                  <td><Link href={`/modules/${p.module_id}`} className="cell-link">Review</Link></td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}

