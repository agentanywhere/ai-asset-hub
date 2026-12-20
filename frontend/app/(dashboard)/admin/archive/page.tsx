'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Model, Dataset, Prompt, Application, Tool, Artifact } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';
import { ArchiveDialog } from '@/components/asset/ArchiveDialog';
import { Breadcrumbs } from '@/components/Breadcrumbs';

type ArchivedItem = {
  assetType: string;
  id: string;
  name: string;
  description: string | null;
  owner: string | null;
  approval_status?: string;
  created_at: string;
  href: string;
};

function mapItems(
  items: Array<{ id: string; name: string; description?: string | null; owner?: string | null; approval_status?: string; created_at: string }>,
  assetType: string,
  basePath: string
): ArchivedItem[] {
  return items.map((item) => ({
    assetType,
    id: item.id,
    name: item.name,
    description: item.description ?? null,
    owner: item.owner ?? null,
    approval_status: item.approval_status,
    created_at: item.created_at,
    href: `/${basePath}/${item.id}`,
  }));
}

export default function ArchivePage() {
  const [items, setItems] = useState<ArchivedItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState('');
  const [confirmItem, setConfirmItem] = useState<ArchivedItem | null>(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState('');

  const loadArchived = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getArchivedAssets();
      const all: ArchivedItem[] = [
        ...mapItems(data.models as Model[], 'models', 'models'),
        ...mapItems(data.datasets as Dataset[], 'datasets', 'datasets'),
        ...mapItems(data.prompts as Prompt[], 'prompts', 'prompts'),
        ...mapItems(data.applications as Application[], 'applications', 'applications'),
        ...mapItems(data.tools as Tool[], 'tools', 'tools'),
        ...mapItems(data.artifacts as Artifact[], 'artifacts', 'artifacts'),
      ];
      all.sort((a, b) => b.created_at.localeCompare(a.created_at));
      setItems(all);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load archive');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadArchived(); }, [loadArchived]);

  async function handleRestore(item: ArchivedItem) {
    setActionLoading(true);
    setActionError('');
    try {
      await api.restoreAsset(item.assetType, item.id);
      await loadArchived();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Failed to restore');
    } finally {
      setActionLoading(false);
    }
  }

  async function handlePurge() {
    if (!confirmItem) return;
    setActionLoading(true);
    setActionError('');
    try {
      await api.purgeAsset(confirmItem.assetType, confirmItem.id);
      setConfirmItem(null);
      await loadArchived();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Failed to delete');
    } finally {
      setActionLoading(false);
    }
  }

  const filtered = filter
    ? items.filter((i) =>
        i.name.toLowerCase().includes(filter.toLowerCase()) ||
        i.assetType.toLowerCase().includes(filter.toLowerCase())
      )
    : items;

  return (
    <>
      <Breadcrumbs
        items={[
          { label: 'Dashboard', href: '/' },
          { label: 'Admin', href: '/admin/governance' },
          { label: 'Archive' },
        ]}
      />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div>
          <h1 className="page-title">Archive</h1>
          <p className="page-subtitle">Archived assets hidden from the main catalogue. Restore or permanently delete.</p>
        </div>
        <input
          type="search"
          className="input"
          placeholder="Filter by name or type…"
          style={{ width: 240 }}
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          aria-label="Filter archive"
        />
      </header>

      {actionError && (
        <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem' }}>{actionError}</p>
      )}

      {loading ? (
        <p className="text-muted">Loading archive…</p>
      ) : error ? (
        <p style={{ color: 'var(--danger)' }}>{error}</p>
      ) : filtered.length === 0 ? (
        <div className="empty-state">
          <p className="empty-state-title">Archive is empty</p>
          <p>No archived assets found{filter ? ' matching your filter' : ''}.</p>
        </div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Type</th>
                <th>Owner</th>
                <th>Status</th>
                <th>Archived</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((item) => (
                <tr key={`${item.assetType}-${item.id}`}>
                  <td>
                    <Link href={item.href} className="cell-link">
                      {item.name}
                    </Link>
                    {item.description && (
                      <p className="cell-muted" style={{ fontSize: '0.75rem', marginTop: '0.125rem' }}>
                        {item.description.slice(0, 80)}{item.description.length > 80 ? '…' : ''}
                      </p>
                    )}
                  </td>
                  <td>
                    <span className="badge">{item.assetType.replace(/s$/, '')}</span>
                  </td>
                  <td className="cell-muted">{item.owner ?? '—'}</td>
                  <td><ApprovalStatusChip status={item.approval_status} /></td>
                  <td className="cell-muted"><DateTime value={item.created_at} dateOnly /></td>
                  <td>
                    <div style={{ display: 'flex', gap: '0.5rem' }}>
                      <button
                        className="btn btn-ghost"
                        style={{ fontSize: '0.75rem', padding: '0.25rem 0.625rem' }}
                        onClick={() => handleRestore(item)}
                        disabled={actionLoading}
                      >
                        Restore
                      </button>
                      <button
                        className="btn btn-ghost"
                        style={{ fontSize: '0.75rem', padding: '0.25rem 0.625rem', color: 'var(--danger)', borderColor: 'var(--danger)' }}
                        onClick={() => { setActionError(''); setConfirmItem(item); }}
                        disabled={actionLoading}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ArchiveDialog
        open={!!confirmItem}
        assetName={confirmItem?.name ?? ''}
        action="purge"
        loading={actionLoading}
        error={actionError}
        onConfirm={handlePurge}
        onCancel={() => setConfirmItem(null)}
      />
    </>
  );
}
