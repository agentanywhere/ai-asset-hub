'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { ApplicationVersion } from '@/lib/api';
import { VersionTable } from '@/components/asset/VersionTable';
import { AddVersionDialog } from '@/components/asset/AddVersionDialog';
import { ArchiveDialog } from '@/components/asset/ArchiveDialog';
import { RestoreBanner } from '@/components/asset/RestoreBanner';
import { ContentBlockEditor } from '@/components/asset/ContentBlockEditor';
import { ContentVerifyButton } from '@/components/asset/ContentVerifyButton';
import { VersionLifecycleControl } from '@/components/asset/VersionLifecycleControl';
import { VersionContentDownloadButton } from '@/components/asset/VersionContentDownloadButton';

type ApplicationActionsProps = {
  applicationId: string;
  applicationName: string;
  versions: ApplicationVersion[];
  archivedAt?: string | null;
};

export function ApplicationActions({
  applicationId,
  applicationName,
  versions: initialVersions,
  archivedAt,
}: ApplicationActionsProps) {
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
      const newVer = await api.createApplicationVersion(applicationId, {
        version: fields.version,
        changelog: fields.changelog || undefined,
        deployment_environment: fields.deployment_environment || undefined,
      });
      const next = [...versions, newVer];
      setVersions(next);
      setSelectedId(newVer.id);
      setShowAddVersion(false);
    } catch (err) {
      setVersionError(err instanceof Error ? err.message : 'Failed to add version');
    } finally {
      setVersionLoading(false);
    }
  }

  async function handleDeleteVersion(version: { id: string }) {
    setDeleteLoadingId(version.id);
    try {
      await api.deleteApplicationVersion(applicationId, version.id);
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
      await api.archiveAsset('applications', applicationId);
      setShowArchive(false);
      router.push('/applications');
      router.refresh();
    } catch (err) {
      setArchiveError(err instanceof Error ? err.message : 'Failed to archive');
    } finally {
      setArchiveLoading(false);
    }
  }

  function patchVersion(updated: ApplicationVersion) {
    setVersions((prev) => prev.map((v) => (v.id === updated.id ? { ...v, ...updated } : v)));
  }

  return (
    <>
      {archivedAt && (
        <RestoreBanner
          assetType="applications"
          assetId={applicationId}
          assetName={applicationName}
          onRestored={() => { router.refresh(); }}
        />
      )}

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1.5rem' }}>
        <Link href={`/applications/${applicationId}/edit`} className="btn btn-ghost" style={{ fontSize: '0.8125rem' }}>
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
          { key: 'deployment_environment', label: 'Environment' },
          { key: 'location', label: 'Location' },
          { key: 'checksum_sha256', label: 'Checksum' },
          { key: 'lifecycle_status', label: 'Lifecycle' },
          { key: 'created_at', label: 'Created' },
        ]}
        selectedVersionId={selected?.id}
        onSelectVersion={(v) => setSelectedId(v.id)}
        emptyMessage="No versions yet. Click 'Add version' to add one."
        onDeleteVersion={handleDeleteVersion}
        deleteLoadingId={deleteLoadingId}
      />

      {selected && (
        <div className="card content-card" style={{ marginTop: '1.25rem', marginBottom: '1.5rem' }}>
          <p className="section-label" style={{ marginBottom: '0.75rem' }}>
            Content — <span className="mono">{selected.version}</span>
          </p>
          <ContentBlockEditor
            assetType="applications"
            assetId={applicationId}
            versionId={selected.id}
            initialKind={selected.content_kind ?? 'endpoint'}
            initialEndpointUrl={selected.endpoint_url}
            initialExternalUri={selected.external_uri}
            initialArtifactId={selected.artifact_id}
            initialStoragePath={selected.storage_path}
            initialEnvironment={selected.deployment_environment}
            allowedKinds={['endpoint', 'external_uri', 'uploaded', 'none']}
            onSaved={(ver) => patchVersion({ ...selected, ...ver })}
            onDetached={(cleared) => patchVersion({ ...selected, ...cleared })}
          />
          <div style={{ marginTop: '1rem', display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'center' }}>
            {selected.content_kind === 'uploaded' && selected.storage_path && (
              <VersionContentDownloadButton
                assetType="applications"
                assetId={applicationId}
                versionId={selected.id}
              />
            )}
            <ContentVerifyButton
              onVerify={async () => {
                const res = await api.verifyVersionContent('applications', applicationId, selected.id);
                return {
                  valid: res.ok,
                  message: res.ok ? 'Verified' : 'Failed',
                  detail: res.detail,
                };
              }}
            />
          </div>
          <div style={{ marginTop: '1rem' }}>
            <VersionLifecycleControl
              stage={selected.lifecycle_status ?? 'draft'}
              versionLabel={selected.version}
              onTransition={async (status) => {
                const ver = await api.setVersionLifecycle('applications', applicationId, selected.id, status);
                patchVersion({ ...selected, ...ver });
              }}
            />
          </div>
        </div>
      )}

      <AddVersionDialog
        open={showAddVersion}
        assetType="application"
        loading={versionLoading}
        error={versionError}
        onSubmit={handleAddVersion}
        onCancel={() => { setShowAddVersion(false); setVersionError(''); }}
      />

      <ArchiveDialog
        open={showArchive}
        assetName={applicationName}
        action="archive"
        loading={archiveLoading}
        error={archiveError}
        onConfirm={handleArchive}
        onCancel={() => { setShowArchive(false); setArchiveError(''); }}
      />
    </>
  );
}
