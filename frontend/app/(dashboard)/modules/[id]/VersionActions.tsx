'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { api } from '@/lib/api';

export function VersionActions({
  moduleId,
  versionId,
  status,
  isAdmin,
  onChanged,
}: {
  moduleId: string;
  versionId: string;
  status: string;
  isAdmin: boolean;
  /** Keep parent version list in sync (approve also publishes lifecycle). */
  onChanged?: (patch: { publish_status: string; lifecycle_status?: string }) => void;
}) {
  const router = useRouter();
  const [loading, setLoading] = useState('');
  const [error, setError] = useState('');

  async function approve() {
    setError('');
    setLoading('approve');
    try {
      await api.approveModuleVersion(moduleId, versionId);
      // Backend approve sets publish_status=approved and lifecycle_status=published.
      onChanged?.({ publish_status: 'approved', lifecycle_status: 'published' });
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approve failed');
    } finally {
      setLoading('');
    }
  }

  async function reject() {
    const reason = window.prompt('Rejection reason (optional):') ?? undefined;
    setError('');
    setLoading('reject');
    try {
      await api.rejectModuleVersion(moduleId, versionId, reason);
      onChanged?.({ publish_status: 'rejected' });
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reject failed');
    } finally {
      setLoading('');
    }
  }

  async function download() {
    setError('');
    setLoading('download');
    try {
      const { url } = await api.getModuleDownloadUrl(moduleId, versionId);
      window.open(url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Download failed');
    } finally {
      setLoading('');
    }
  }

  const showApprovalGate = !isAdmin && (status === 'pending_approval' || status === 'rejected');

  return (
    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
      {isAdmin && status !== 'approved' && (
        <button className="btn btn-primary" type="button" onClick={approve} disabled={loading !== ''}>
          {loading === 'approve' ? 'Approving…' : 'Approve'}
        </button>
      )}
      {isAdmin && status !== 'rejected' && (
        <button className="btn btn-ghost" type="button" onClick={reject} disabled={loading !== ''}>
          {loading === 'reject' ? 'Rejecting…' : 'Reject'}
        </button>
      )}
      {showApprovalGate && (
        <span className="cell-muted" style={{ fontSize: '0.75rem' }} title="Only admins can approve or reject module versions">
          Approval actions require admin
        </span>
      )}
      <button className="btn btn-ghost" type="button" onClick={download} disabled={loading !== ''}>
        {loading === 'download' ? 'Preparing…' : 'Download'}
      </button>
      {error && <span style={{ color: 'var(--danger)', fontSize: '0.8125rem' }}>{error}</span>}
    </div>
  );
}

