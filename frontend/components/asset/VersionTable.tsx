'use client';

import { useState, type ReactNode } from 'react';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { DateTime } from '@/components/DateTime';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';

type VersionRow = {
  id: string;
  version: string;
  created_at: string;
  lifecycle_status?: string | null;
  [key: string]: unknown;
};

type Column = {
  key: string;
  label: string;
};

type VersionTableProps = {
  versions: VersionRow[];
  columns?: Column[];
  onSelectVersion?: (version: VersionRow) => void;
  selectedVersionId?: string;
  emptyMessage?: string;
  /** When set, an Actions column offers draft-version delete. */
  onDeleteVersion?: (version: VersionRow) => void | Promise<void>;
  deleteLoadingId?: string;
};

const DEFAULT_COLUMNS: Column[] = [
  { key: 'version', label: 'Version' },
  { key: 'created_at', label: 'Created' },
];

function locationValue(v: VersionRow): string {
  const endpoint = v.endpoint_url;
  const external = v.external_uri;
  const storage = v.storage_path;
  const artifact = v.artifact_id;
  const inline = v.inline_content;
  if (typeof endpoint === 'string' && endpoint) return endpoint;
  if (typeof external === 'string' && external) return external;
  if (typeof storage === 'string' && storage) return storage;
  if (typeof artifact === 'string' && artifact) return `artifact:${artifact}`;
  if (typeof inline === 'string' && inline) return '(inline)';
  return '—';
}

function cellValue(v: VersionRow, key: string): ReactNode {
  if (key === 'location') return locationValue(v);
  if (key === 'checksum' || key === 'checksum_sha256') {
    const c = v.checksum_sha256;
    return typeof c === 'string' && c ? c.slice(0, 12) + '…' : '—';
  }
  const val = v[key];
  if (val == null || val === '') return '—';
  if (key === 'created_at') return <DateTime value={String(val)} />;
  return String(val);
}

function isDraft(v: VersionRow): boolean {
  const status = (v.lifecycle_status ?? 'draft').toString().toLowerCase();
  return status === 'draft';
}

export function VersionTable({
  versions,
  columns = DEFAULT_COLUMNS,
  onSelectVersion,
  selectedVersionId,
  emptyMessage = 'No versions yet.',
  onDeleteVersion,
  deleteLoadingId,
}: VersionTableProps) {
  const [pending, setPending] = useState<VersionRow | null>(null);
  const [confirmError, setConfirmError] = useState('');
  const [confirming, setConfirming] = useState(false);

  const colSpan = columns.length + (onDeleteVersion ? 1 : 0);

  async function confirmDelete() {
    if (!pending || !onDeleteVersion) return;
    setConfirming(true);
    setConfirmError('');
    try {
      await onDeleteVersion(pending);
      setPending(null);
    } catch (err) {
      setConfirmError(err instanceof Error ? err.message : 'Failed to delete version');
    } finally {
      setConfirming(false);
    }
  }

  return (
    <>
      <div className="table-wrap" data-testid="version-table">
        <Table>
          <TableHeader>
            <TableRow>
              {columns.map((c) => <TableHead key={c.key}>{c.label}</TableHead>)}
              {onDeleteVersion && <TableHead>Actions</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {versions.length === 0 ? (
              <TableRow>
                <TableCell colSpan={colSpan} className="cell-muted" style={{ padding: '1.5rem', textAlign: 'center' }}>
                  {emptyMessage}
                </TableCell>
              </TableRow>
            ) : (
              versions.map((v) => {
                const isSelected = selectedVersionId === v.id;
                const draft = isDraft(v);
                const deleting = deleteLoadingId === v.id;
                return (
                  <TableRow
                    key={v.id}
                    onClick={() => onSelectVersion?.(v)}
                    onKeyDown={(e) => {
                      if (onSelectVersion && (e.key === 'Enter' || e.key === ' ')) {
                        e.preventDefault();
                        onSelectVersion(v);
                      }
                    }}
                    tabIndex={onSelectVersion ? 0 : undefined}
                    style={{
                      cursor: onSelectVersion ? 'pointer' : undefined,
                      background: isSelected ? 'var(--primary-light)' : undefined,
                    }}
                    aria-selected={isSelected}
                  >
                    {columns.map((c) => (
                      <TableCell
                        key={c.key}
                        className={
                          c.key === 'created_at' || c.key === 'checksum' || c.key === 'checksum_sha256'
                            ? 'cell-muted'
                            : c.key === 'version' || c.key === 'location'
                              ? 'mono'
                              : undefined
                        }
                        style={c.key === 'location' ? { maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis' } : undefined}
                      >
                        {cellValue(v, c.key)}
                      </TableCell>
                    ))}
                    {onDeleteVersion && (
                      <TableCell onClick={(e) => e.stopPropagation()}>
                        {draft ? (
                          <Button
                            type="button"
                            variant="outline"
                            className="text-xs"
                            style={{ color: 'var(--danger)', borderColor: 'var(--danger)' }}
                            onClick={() => { setConfirmError(''); setPending(v); }}
                            disabled={deleting || confirming}
                            aria-label={`Delete draft version ${v.version}`}
                          >
                            {deleting ? 'Deleting…' : 'Delete'}
                          </Button>
                        ) : (
                          <Button
                            type="button"
                            variant="outline"
                            className="text-xs opacity-55"
                            disabled
                            title="Published versions cannot be deleted. Deprecate, then retire, instead."
                            aria-label={`Delete version ${v.version} (disabled; deprecate and retire instead)`}
                          >
                            Delete
                          </Button>
                        )}
                      </TableCell>
                    )}
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
      </div>

      {pending && (
        <Dialog
          open
          onOpenChange={(next) => {
            if (!next && !confirming) setPending(null);
          }}
        >
          <DialogContent showCloseButton={false} className="sm:max-w-md">
            <DialogHeader>
              <DialogTitle id="delete-version-title">
                Delete draft version {pending.version}?
              </DialogTitle>
              <DialogDescription>
                This permanently removes the draft version. Any uploaded object attached to it will also be
                deleted from storage.
              </DialogDescription>
            </DialogHeader>
            {confirmError && (
              <p role="alert" style={{ color: 'var(--danger)', fontSize: '0.8125rem' }}>
                {confirmError}
              </p>
            )}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setPending(null)} disabled={confirming}>
                Cancel
              </Button>
              <Button
                type="button"
                variant="destructive"
                onClick={() => void confirmDelete()}
                disabled={confirming}
              >
                {confirming ? 'Deleting…' : 'Delete version'}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
