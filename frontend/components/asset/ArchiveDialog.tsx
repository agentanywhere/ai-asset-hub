'use client';

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';

type ArchiveDialogProps = {
  open: boolean;
  assetName: string;
  action: 'archive' | 'purge';
  loading?: boolean;
  error?: string;
  onConfirm: () => void;
  onCancel: () => void;
};

export function ArchiveDialog({ open, assetName, action, loading, error, onConfirm, onCancel }: ArchiveDialogProps) {
  if (!open) return null;

  const isPurge = action === 'purge';
  const title = isPurge ? 'Permanently delete asset?' : 'Archive asset?';
  const body = isPurge
    ? `"${assetName}" will be permanently deleted and cannot be recovered.`
    : `"${assetName}" will be hidden from the catalogue. You can restore it later from Admin › Archive.`;

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next && !loading) onCancel();
      }}
    >
      <DialogContent
        showCloseButton={false}
        className="sm:max-w-md"
      >
        <DialogHeader>
          <DialogTitle
            id="archive-dialog-title"
            className={isPurge ? 'text-destructive' : undefined}
          >
            {title}
          </DialogTitle>
          <DialogDescription>{body}</DialogDescription>
        </DialogHeader>
        {error && (
          <p role="alert" style={{ color: 'var(--danger)', fontSize: '0.8125rem' }}>{error}</p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onCancel} disabled={loading}>
            Cancel
          </Button>
          <Button
            type="button"
            variant={isPurge ? 'destructive' : 'default'}
            onClick={onConfirm}
            disabled={loading}
            autoFocus
          >
            {loading ? 'Working…' : isPurge ? 'Delete permanently' : 'Archive'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
