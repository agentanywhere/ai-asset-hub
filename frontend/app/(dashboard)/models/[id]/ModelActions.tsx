'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { ModelVersion } from '@/lib/api';
import { VersionTable } from '@/components/asset/VersionTable';
import { AddVersionDialog } from '@/components/asset/AddVersionDialog';
import { ArchiveDialog } from '@/components/asset/ArchiveDialog';
import { ContentBlockEditor } from '@/components/asset/ContentBlockEditor';
import { ContentVerifyButton } from '@/components/asset/ContentVerifyButton';
import { VersionLifecycleControl } from '@/components/asset/VersionLifecycleControl';
import { VersionContentDownloadButton } from '@/components/asset/VersionContentDownloadButton';

type ModelActionsProps = {
  modelId: string;
  modelName: string;
  versions: ModelVersion[];
};

export function ModelActions({ modelId, modelName, versions: initialVersions }: ModelActionsProps) {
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
      const newVer = await api.createModelVersion(modelId, {
        version: fields.version,
        framework: fields.framework || undefined,
        task: fields.task || undefined,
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
      await api.deleteModelVersion(modelId, version.id);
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
      await api.archiveAsset('models', modelId);
      setShowArchive(false);
      router.push('/models');
      router.refresh();
    } catch (err) {
      setArchiveError(err instanceof Error ? err.message : 'Failed to archive');
    } finally {
      setArchiveLoading(false);
    }
  }

  function patchVersion(updated: ModelVersion) {
    setVersions((prev) => prev.map((v) => (v.id === updated.id ? { ...v, ...updated } : v)));
  }

  return (
    <>
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1.5rem' }}>
        <Link href={`/models/${modelId}/edit`} className="btn btn-ghost" style={{ fontSize: '0.8125rem' }}>
          Edit
        </Link>
        <button
          className="btn btn-ghost"
          style={{ fontSize: '0.8125rem' }}
          onClick={() => setShowAddVersion(true)}
          data-testid="add-version"
        >
          Add version
        </button>
        <button
          className="btn btn-ghost"
          style={{ fontSize: '0.8125rem', color: 'var(--danger)', borderColor: 'var(--danger)' }}
          onClick={() => setShowArchive(true)}
        >
          Archive
        </button>
      </div>

      <p className="section-label">Versions</p>
      <VersionTable
        versions={versions}
        columns={[
          { key: 'version', label: 'Version' },
          { key: 'framework', label: 'Framework' },
          { key: 'task', label: 'Task' },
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
            assetType="models"
            assetId={modelId}
            versionId={selected.id}
            initialKind={selected.content_kind ?? (selected.storage_path ? 'uploaded' : 'none')}
            initialExternalUri={selected.external_uri}
            initialStoragePath={selected.storage_path}
            initialMetadata={selected.metadata ?? null}
            allowedKinds={['uploaded', 'external_uri', 'artifact_ref', 'none']}
            onSaved={(ver) => {
              patchVersion({ ...selected, ...ver });
              router.refresh();
            }}
            onDetached={(cleared) => {
              patchVersion({ ...selected, ...cleared });
              router.refresh();
            }}
          />
          <div style={{ marginTop: '1rem', display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'center' }}>
            {(selected.content_kind === 'uploaded' || Boolean(selected.storage_path)) && (
              <VersionContentDownloadButton
                assetType="models"
                assetId={modelId}
                versionId={selected.id}
              />
            )}
            <ContentVerifyButton
              onVerify={async () => {
                const res = await api.verifyVersionContent('models', modelId, selected.id);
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
                const ver = await api.setVersionLifecycle('models', modelId, selected.id, status);
                patchVersion({ ...selected, ...ver });
                router.refresh();
              }}
            />
          </div>
        </div>
      )}

      <AddVersionDialog
        open={showAddVersion}
        assetType="model"
        loading={versionLoading}
        error={versionError}
        onSubmit={handleAddVersion}
        onCancel={() => { setShowAddVersion(false); setVersionError(''); }}
      />

      <ArchiveDialog
        open={showArchive}
        assetName={modelName}
        action="archive"
        loading={archiveLoading}
        error={archiveError}
        onConfirm={handleArchive}
        onCancel={() => { setShowArchive(false); setArchiveError(''); }}
      />
    </>
  );
}
