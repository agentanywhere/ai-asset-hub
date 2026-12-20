'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { ModuleVersion } from '@/lib/api';
import { VersionTable } from '@/components/asset/VersionTable';
import { AddVersionDialog } from '@/components/asset/AddVersionDialog';
import { ArchiveDialog } from '@/components/asset/ArchiveDialog';
import { RestoreBanner } from '@/components/asset/RestoreBanner';
import { ContentBlockEditor } from '@/components/asset/ContentBlockEditor';
import { ContentVerifyButton } from '@/components/asset/ContentVerifyButton';
import { VersionLifecycleControl } from '@/components/asset/VersionLifecycleControl';
import { VersionContentDownloadButton } from '@/components/asset/VersionContentDownloadButton';
import { VersionActions } from './VersionActions';
import { ModuleVersionSupplyChain } from './ModuleVersionSupplyChain';
import { VersionUpload } from './VersionUpload';
import { Badge } from '@/components/ui/badge';

type ModuleActionsProps = {
  moduleId: string;
  moduleName: string;
  versions: ModuleVersion[];
  archivedAt?: string | null;
  isAdmin?: boolean;
  canEditSupplyChain?: boolean;
};

export function ModuleActions({
  moduleId,
  moduleName,
  versions: initialVersions,
  archivedAt,
  isAdmin = false,
  canEditSupplyChain = false,
}: ModuleActionsProps) {
  const router = useRouter();
  const [versions, setVersions] = useState(initialVersions);
  const [selectedId, setSelectedId] = useState<string | undefined>(initialVersions[0]?.id);
  const [showAddVersion, setShowAddVersion] = useState(false);
  const [showArchive, setShowArchive] = useState(false);
  const [versionLoading, setVersionLoading] = useState(false);
  const [versionError, setVersionError] = useState('');
  const [archiveLoading, setArchiveLoading] = useState(false);
  const [archiveError, setArchiveError] = useState('');
  const [deleteLoadingId, setDeleteLoadingId] = useState('');

  const selected = versions.find((v) => v.id === selectedId) ?? versions[0];

  async function handleAddVersion(fields: Record<string, string>) {
    setVersionLoading(true);
    setVersionError('');
    try {
      const newVer = await api.createModuleVersion(moduleId, {
        version: fields.version,
        changelog: fields.changelog || undefined,
      });
      const next = [...versions, newVer];
      setVersions(next);
      setSelectedId(newVer.id);
      setShowAddVersion(false);
      router.refresh();
    } catch (err) {
      setVersionError(err instanceof Error ? err.message : 'Failed to add version');
    } finally {
      setVersionLoading(false);
    }
  }

  async function handleDeleteVersion(version: { id: string }) {
    setDeleteLoadingId(version.id);
    try {
      await api.deleteModuleVersion(moduleId, version.id);
      setVersions((prev) => prev.filter((v) => v.id !== version.id));
      router.refresh();
    } finally {
      setDeleteLoadingId('');
    }
  }

  async function handleArchive() {
    setArchiveLoading(true);
    setArchiveError('');
    try {
      await api.archiveAsset('modules', moduleId);
      setShowArchive(false);
      router.push('/modules');
      router.refresh();
    } catch (err) {
      setArchiveError(err instanceof Error ? err.message : 'Failed to archive');
    } finally {
      setArchiveLoading(false);
    }
  }

  function patchVersion(updated: ModuleVersion) {
    setVersions((prev) => prev.map((v) => (v.id === updated.id ? { ...v, ...updated } : v)));
  }

  return (
    <>
      {archivedAt && (
        <RestoreBanner
          assetType="modules"
          assetId={moduleId}
          assetName={moduleName}
          onRestored={() => { router.refresh(); }}
        />
      )}

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1.5rem' }}>
        <Link href={`/modules/${moduleId}/edit`} className="btn btn-ghost" style={{ fontSize: '0.8125rem' }}>
          Edit
        </Link>
        <button className="btn btn-ghost" style={{ fontSize: '0.8125rem' }} onClick={() => setShowAddVersion(true)}
          data-testid="add-version"
        >
          Add version
        </button>
        {!archivedAt && (
          <button
            className="btn btn-ghost"
            style={{ fontSize: '0.8125rem', color: 'var(--danger)', borderColor: 'var(--danger)' }}
            onClick={() => setShowArchive(true)}
          >
            Archive
          </button>
        )}
      </div>

      <p className="section-label">Versions</p>
      <VersionTable
        versions={versions}
        columns={[
          { key: 'version', label: 'Version' },
          { key: 'publish_status', label: 'Approval' },
          { key: 'location', label: 'Location' },
          { key: 'checksum_sha256', label: 'Checksum' },
          { key: 'lifecycle_status', label: 'Lifecycle' },
          { key: 'created_at', label: 'Created' },
        ]}
        selectedVersionId={selected?.id}
        onSelectVersion={(v) => setSelectedId(v.id)}
        emptyMessage="No versions yet. Click 'Add version' to publish one for approval."
        onDeleteVersion={handleDeleteVersion}
        deleteLoadingId={deleteLoadingId}
      />

      {selected && (
        <div className="card content-card" style={{ marginTop: '1.25rem', marginBottom: '1.5rem' }}>
          <p className="section-label" style={{ marginBottom: '0.75rem' }}>
            Content — <span className="mono">{selected.version}</span>
            {' '}
            <Badge
              data-testid="publish-status"
              variant="accent"
              style={{ marginLeft: '0.5rem', textTransform: 'none' }}
            >
              {selected.publish_status}
            </Badge>
          </p>

          <ContentBlockEditor
            assetType="modules"
            assetId={moduleId}
            versionId={selected.id}
            initialKind={selected.content_kind ?? (selected.storage_path ? 'uploaded' : 'none')}
            initialExternalUri={selected.external_uri}
            initialStoragePath={selected.storage_path}
            initialArtifactId={selected.artifact_id}
            allowedKinds={['uploaded', 'external_uri', 'artifact_ref', 'none']}
            onSaved={(ver) => {
              patchVersion({ ...selected, ...ver, publish_status: (ver as ModuleVersion).publish_status ?? 'pending_approval' });
              router.refresh();
            }}
            onDetached={(cleared) => {
              patchVersion({ ...selected, ...cleared, publish_status: 'pending_approval' });
              router.refresh();
            }}
          />

          {!selected.storage_path && !selected.external_uri && !selected.artifact_id && (
            <div style={{ marginTop: '0.75rem' }}>
              <p className="cell-muted" style={{ fontSize: '0.8125rem', marginBottom: '0.5rem' }}>
                Legacy package upload (same as content upload):
              </p>
              <VersionUpload moduleId={moduleId} versionId={selected.id} />
            </div>
          )}

          <div style={{ marginTop: '1rem', display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'center' }}>
            {(selected.content_kind === 'uploaded' || Boolean(selected.storage_path)) && (
              <VersionContentDownloadButton
                assetType="modules"
                assetId={moduleId}
                versionId={selected.id}
              />
            )}
            <ContentVerifyButton
              onVerify={async () => {
                const res = await api.verifyVersionContent('modules', moduleId, selected.id);
                return {
                  valid: res.ok,
                  message: res.ok ? 'Verified' : 'Failed',
                  detail: res.detail,
                };
              }}
            />
            <VersionActions
              moduleId={moduleId}
              versionId={selected.id}
              status={selected.publish_status}
              isAdmin={isAdmin}
              onChanged={(patch) => patchVersion({ ...selected, ...patch })}
            />
          </div>

          <div style={{ marginTop: '1rem' }}>
            <VersionLifecycleControl
              stage={selected.lifecycle_status ?? 'draft'}
              versionLabel={selected.version}
              onTransition={async (status) => {
                const ver = await api.setVersionLifecycle('modules', moduleId, selected.id, status);
                patchVersion({ ...selected, ...ver });
                router.refresh();
              }}
            />
            {selected.publish_status === 'pending_approval' && (
              <p className="cell-muted" style={{ fontSize: '0.8125rem', marginTop: '0.25rem' }}>
                Publishing requires admin approval first. Promote will refuse with{' '}
                <code className="mono">module.approval_required</code> until approved.
              </p>
            )}
          </div>

          <div style={{ marginTop: '1.25rem' }}>
            <p className="section-label" style={{ marginBottom: '0.5rem' }}>Supply chain</p>
            <ModuleVersionSupplyChain
              moduleId={moduleId}
              v={selected}
              canEditSupplyChain={canEditSupplyChain}
            />
          </div>
        </div>
      )}

      <AddVersionDialog
        open={showAddVersion}
        assetType="module"
        loading={versionLoading}
        error={versionError}
        onSubmit={handleAddVersion}
        onCancel={() => { setShowAddVersion(false); setVersionError(''); }}
      />

      <ArchiveDialog
        open={showArchive}
        assetName={moduleName}
        action="archive"
        loading={archiveLoading}
        error={archiveError}
        onConfirm={handleArchive}
        onCancel={() => { setShowArchive(false); setArchiveError(''); }}
      />
    </>
  );
}
