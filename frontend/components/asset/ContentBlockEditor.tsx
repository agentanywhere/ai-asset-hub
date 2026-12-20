'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { CatalogAssetType, ContentBlockFields } from '@/lib/api';
import { CustodyIndicator } from '@/components/asset/CustodyIndicator';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';

export type ContentKind =
  | 'none'
  | 'uploaded'
  | 'external_uri'
  | 'artifact_ref'
  | 'endpoint'
  | 'inline';

const ALL_KINDS: ContentKind[] = [
  'none',
  'uploaded',
  'external_uri',
  'artifact_ref',
  'endpoint',
  'inline',
];

const KIND_LABELS: Record<ContentKind, string> = {
  none: 'None',
  uploaded: 'Upload file',
  external_uri: 'External URI',
  artifact_ref: 'Artifact link',
  endpoint: 'Endpoint URL',
  inline: 'Inline text',
};

export const CLEARED_VERSION_CONTENT: ContentBlockFields = {
  content_kind: 'none',
  storage_path: null,
  external_uri: null,
  artifact_id: null,
  inline_content: null,
  endpoint_url: null,
  checksum_sha256: null,
  checksum_verified_at: null,
  file_size: null,
  content_type: null,
  media_type: null,
};

type ContentBlockEditorProps = {
  assetType: CatalogAssetType;
  assetId: string;
  versionId: string;
  initialKind?: string | null;
  initialEndpointUrl?: string | null;
  initialExternalUri?: string | null;
  initialArtifactId?: string | null;
  initialInline?: string | null;
  initialStoragePath?: string | null;
  initialEnvironment?: string | null;
  initialMetadata?: Record<string, unknown> | null;
  allowedKinds?: ContentKind[];
  disabled?: boolean;
  onSaved?: (version: ContentBlockFields & { id: string; version: string }) => void;
  /** Fired after a successful detach (204). Carries the cleared content fields for local state. */
  onDetached?: (cleared: ContentBlockFields) => void;
};

function hasExistingContent(props: {
  initialKind?: string | null;
  initialStoragePath?: string | null;
  initialExternalUri?: string | null;
  initialEndpointUrl?: string | null;
  initialArtifactId?: string | null;
  initialInline?: string | null;
}): boolean {
  const kind = props.initialKind ?? 'none';
  if (kind !== 'none' && kind !== '') return true;
  return Boolean(
    props.initialStoragePath?.trim()
    || props.initialExternalUri?.trim()
    || props.initialEndpointUrl?.trim()
    || props.initialArtifactId?.trim()
    || props.initialInline?.trim(),
  );
}

function contentRemovalDescription(props: {
  initialKind?: string | null;
  initialStoragePath?: string | null;
  initialExternalUri?: string | null;
  initialEndpointUrl?: string | null;
  initialArtifactId?: string | null;
  initialInline?: string | null;
}): string {
  if (props.initialStoragePath?.trim()) {
    return `Stored object ${props.initialStoragePath.trim()} will be deleted from storage and cannot be recovered.`;
  }
  if (props.initialExternalUri?.trim()) {
    return `External URI ${props.initialExternalUri.trim()} will be removed from this version.`;
  }
  if (props.initialEndpointUrl?.trim()) {
    return `Endpoint ${props.initialEndpointUrl.trim()} will be removed from this version.`;
  }
  if (props.initialArtifactId?.trim()) {
    return `Artifact link ${props.initialArtifactId.trim()} will be removed from this version.`;
  }
  if (props.initialInline?.trim()) {
    const preview = props.initialInline.trim();
    const snippet = preview.length > 60 ? `${preview.slice(0, 60)}…` : preview;
    return `Inline content "${snippet}" will be removed from this version.`;
  }
  if (props.initialKind && props.initialKind !== 'none') {
    return `${props.initialKind.replace(/_/g, ' ')} content will be removed from this version and any stored bytes deleted.`;
  }
  return 'Stored content will be deleted from storage and cannot be recovered.';
}

export function ContentBlockEditor({
  assetType,
  assetId,
  versionId,
  initialKind = 'none',
  initialEndpointUrl = '',
  initialExternalUri = '',
  initialArtifactId = '',
  initialInline = '',
  initialStoragePath = '',
  initialEnvironment = '',
  initialMetadata = null,
  allowedKinds = ALL_KINDS,
  disabled,
  onSaved,
  onDetached,
}: ContentBlockEditorProps) {
  const kinds = allowedKinds.length > 0 ? allowedKinds : ALL_KINDS;
  const seedKind = (kinds.includes((initialKind as ContentKind) ?? 'none')
    ? (initialKind as ContentKind)
    : kinds[0]) ?? 'none';

  const [kind, setKind] = useState<ContentKind>(seedKind);
  const [endpointUrl, setEndpointUrl] = useState(initialEndpointUrl ?? '');
  const [externalUri, setExternalUri] = useState(initialExternalUri ?? '');
  const [artifactId, setArtifactId] = useState(initialArtifactId ?? '');
  const [inlineText, setInlineText] = useState(initialInline ?? '');
  const [environment, setEnvironment] = useState(initialEnvironment ?? '');
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [progress, setProgress] = useState('');
  const [showDetachConfirm, setShowDetachConfirm] = useState(false);
  const [contentDetached, setContentDetached] = useState(false);

  const contentProps = {
    initialKind: contentDetached ? 'none' : initialKind,
    initialStoragePath: contentDetached ? '' : initialStoragePath,
    initialExternalUri: contentDetached ? '' : initialExternalUri,
    initialEndpointUrl: contentDetached ? '' : initialEndpointUrl,
    initialArtifactId: contentDetached ? '' : initialArtifactId,
    initialInline: contentDetached ? '' : initialInline,
  };
  const existingContent = hasExistingContent(contentProps);

  useEffect(() => {
    const next = (kinds.includes((initialKind as ContentKind) ?? 'none')
      ? (initialKind as ContentKind)
      : kinds[0]) ?? 'none';
    setKind(next);
    setEndpointUrl(initialEndpointUrl ?? '');
    setExternalUri(initialExternalUri ?? '');
    setArtifactId(initialArtifactId ?? '');
    setInlineText(initialInline ?? '');
    setEnvironment(initialEnvironment ?? '');
    setFile(null);
    setError('');
    setProgress('');
    setShowDetachConfirm(false);
    setContentDetached(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [versionId, initialKind, initialEndpointUrl, initialExternalUri, initialArtifactId, initialInline, initialEnvironment]);

  function switchKind(next: ContentKind) {
    if (next === kind) return;
    setKind(next);
    setEndpointUrl('');
    setExternalUri('');
    setArtifactId('');
    setInlineText('');
    setEnvironment('');
    setFile(null);
    setError('');
    setProgress('');
  }

  async function handleDetachConfirm() {
    if (disabled || loading) return;
    setLoading(true);
    setError('');
    try {
      await api.detachVersionContent(assetType, assetId, versionId);
      setContentDetached(true);
      setShowDetachConfirm(false);
      onDetached?.(CLEARED_VERSION_CONTENT);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove content');
    } finally {
      setLoading(false);
    }
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (disabled) return;
    setLoading(true);
    setError('');
    setProgress('');
    try {
      let saved: ContentBlockFields & { id: string; version: string };
      const replace = true;
      if (kind === 'endpoint') {
        if (!endpointUrl.trim()) throw new Error('Endpoint URL is required');
        saved = await api.attachVersionEndpoint(
          assetType,
          assetId,
          versionId,
          endpointUrl.trim(),
          environment.trim() || undefined,
          replace,
        );
      } else if (kind === 'external_uri') {
        if (!externalUri.trim()) throw new Error('External URI is required');
        saved = await api.attachVersionExternalUri(
          assetType,
          assetId,
          versionId,
          externalUri.trim(),
          replace,
        );
      } else if (kind === 'artifact_ref') {
        if (!artifactId.trim()) throw new Error('Artifact ID is required');
        saved = await api.attachVersionArtifactRef(
          assetType,
          assetId,
          versionId,
          artifactId.trim(),
          replace,
        );
      } else if (kind === 'inline') {
        if (!inlineText.trim()) throw new Error('Inline content is required');
        saved = await api.attachVersionInline(
          assetType,
          assetId,
          versionId,
          inlineText,
          replace,
        );
      } else if (kind === 'uploaded') {
        if (!file) throw new Error('Select a file to upload');
        setProgress('Uploading…');
        saved = await api.uploadVersionContent(assetType, assetId, versionId, file, replace);
        setProgress('Upload complete');
      } else if (kind === 'none') {
        if (!existingContent) {
          throw new Error('Choose a content kind other than none, or leave as none');
        }
        setShowDetachConfirm(true);
        return;
      } else {
        throw new Error('Choose a content kind other than none, or leave as none');
      }
      onSaved?.(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save content');
    } finally {
      setLoading(false);
    }
  }

  const custodyKind = contentDetached ? 'none' : initialKind;
  const custodyStoragePath = contentDetached ? null : initialStoragePath;
  const custodyExternalUri = contentDetached ? null : initialExternalUri;
  const custodyEndpointUrl = contentDetached ? null : initialEndpointUrl;

  return (
    <div>
      <div style={{ marginBottom: '0.75rem' }}>
        <CustodyIndicator
          version={{
            content_kind: custodyKind,
            storage_path: custodyStoragePath,
            external_uri: custodyExternalUri,
            endpoint_url: custodyEndpointUrl,
            metadata: initialMetadata,
          }}
        />
      </div>
    <form onSubmit={handleSave} aria-label="Content block editor">
      <fieldset disabled={disabled || loading} style={{ border: 'none', padding: 0, margin: 0 }}>
        <legend className="label" style={{ marginBottom: '0.5rem' }}>Content kind</legend>
        <div
          role="radiogroup"
          aria-label="Content kind"
          style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}
        >
          {kinds.map((k) => (
            <label
              key={k}
              style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.875rem', cursor: 'pointer' }}
            >
              <input
                type="radio"
                name="content-kind"
                value={k}
                checked={kind === k}
                onChange={() => switchKind(k)}
                aria-label={`Kind ${KIND_LABELS[k]}`}
              />
              {KIND_LABELS[k]}
            </label>
          ))}
        </div>

        {kind === 'endpoint' && (
          <div>
            <label className="label" htmlFor="cbe-endpoint">Endpoint URL</label>
            <input
              id="cbe-endpoint"
              className="input"
              value={endpointUrl}
              onChange={(e) => setEndpointUrl(e.target.value)}
              placeholder="https://svc.example.com/v1/predict"
              style={{ marginBottom: '0.75rem' }}
            />
            <label className="label" htmlFor="cbe-env">Deployment environment</label>
            <select
              id="cbe-env"
              className="input"
              value={environment}
              onChange={(e) => setEnvironment(e.target.value)}
              aria-label="Deployment environment"
              style={{ marginBottom: '0.75rem' }}
            >
              <option value="">—</option>
              <option value="development">development</option>
              <option value="staging">staging</option>
              <option value="production">production</option>
            </select>
          </div>
        )}

        {kind === 'external_uri' && (
          <div>
            <label className="label" htmlFor="cbe-uri">External URI</label>
            <input
              id="cbe-uri"
              className="input"
              value={externalUri}
              onChange={(e) => setExternalUri(e.target.value)}
              placeholder="s3://bucket/path or https://…"
              style={{ marginBottom: '0.75rem' }}
            />
          </div>
        )}

        {kind === 'artifact_ref' && (
          <div>
            <label className="label" htmlFor="cbe-artifact">Artifact ID</label>
            <input
              id="cbe-artifact"
              className="input"
              value={artifactId}
              onChange={(e) => setArtifactId(e.target.value)}
              placeholder="UUID of an existing artifact"
              list="cbe-artifact-suggestions"
              style={{ marginBottom: '0.75rem' }}
            />
            <datalist id="cbe-artifact-suggestions" />
          </div>
        )}

        {kind === 'inline' && (
          <div>
            <label className="label" htmlFor="cbe-inline">Inline content</label>
            <textarea
              id="cbe-inline"
              className="input"
              value={inlineText}
              onChange={(e) => setInlineText(e.target.value)}
              style={{ minHeight: 100, marginBottom: '0.75rem' }}
            />
          </div>
        )}

        {kind === 'uploaded' && (
          <div>
            {initialStoragePath && !contentDetached ? (
              <p className="cell-muted" style={{ fontSize: '0.8125rem', marginBottom: '0.5rem' }}>
                Current object: <span className="mono">{initialStoragePath}</span>
              </p>
            ) : null}
            <label className="label" htmlFor="cbe-file">File</label>
            <input
              id="cbe-file"
              type="file"
              className="input"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              style={{ marginBottom: '0.75rem', maxWidth: 320 }}
              aria-label="Upload file"
            />
            {progress && (
              <p role="status" style={{ fontSize: '0.8125rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>
                {progress}
              </p>
            )}
          </div>
        )}

        {kind === 'none' && (
          <>
            <p className="cell-muted" style={{ fontSize: '0.8125rem', marginBottom: '0.75rem' }}>
              {existingContent
                ? 'Remove stored content to leave this version metadata-only.'
                : 'No content source. Metadata-only version.'}
            </p>
            {existingContent && (
              <button
                type="submit"
                className="btn btn-ghost"
                disabled={disabled || loading}
                style={{ fontSize: '0.8125rem', color: 'var(--danger)', borderColor: 'var(--danger)' }}
              >
                {loading ? 'Removing…' : 'Remove stored content'}
              </button>
            )}
          </>
        )}

        {error && (
          <p role="alert" style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '0.75rem' }}>
            {error}
          </p>
        )}

        {kind !== 'none' && (
          <button type="submit" className="btn btn-primary" disabled={disabled || loading} style={{ fontSize: '0.8125rem' }}>
            {loading ? 'Saving…' : 'Save content'}
          </button>
        )}
      </fieldset>
    </form>

    {showDetachConfirm && (
      <Dialog
        open
        onOpenChange={(next) => {
          if (!next && !loading) setShowDetachConfirm(false);
        }}
      >
        <DialogContent showCloseButton={false} className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="text-destructive">Remove stored content?</DialogTitle>
            <DialogDescription>{contentRemovalDescription(contentProps)}</DialogDescription>
          </DialogHeader>
          {error && (
            <p role="alert" style={{ color: 'var(--danger)', fontSize: '0.8125rem' }}>{error}</p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setShowDetachConfirm(false)} disabled={loading}>
              Cancel
            </Button>
            <Button type="button" variant="destructive" onClick={() => void handleDetachConfirm()} disabled={loading}>
              {loading ? 'Removing…' : 'Remove permanently'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    )}
    </div>
  );
}
