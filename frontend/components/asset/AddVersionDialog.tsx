'use client';

import { useState, useEffect } from 'react';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';

export type VersionField = {
  key: string;
  label: string;
  placeholder?: string;
  required?: boolean;
  multiline?: boolean;
  options?: string[];
};

type AddVersionDialogProps = {
  open: boolean;
  assetType: 'model' | 'dataset' | 'prompt' | 'application' | 'tool' | 'artifact' | 'module';
  loading?: boolean;
  error?: string;
  onSubmit: (fields: Record<string, string>) => void;
  onCancel: () => void;
};

const FIELDS_BY_TYPE: Record<string, VersionField[]> = {
  model: [
    { key: 'version', label: 'Version', placeholder: '1.1', required: true },
    { key: 'framework', label: 'Framework', placeholder: 'e.g. pytorch' },
    { key: 'task', label: 'Task', placeholder: 'e.g. classification' },
  ],
  dataset: [
    { key: 'version', label: 'Version', placeholder: '1.0', required: true },
    { key: 'type', label: 'Type', placeholder: 'e.g. tabular' },
    { key: 'format', label: 'Format', placeholder: 'e.g. parquet' },
    { key: 'storage_path', label: 'Storage path', placeholder: 's3://…' },
  ],
  prompt: [
    { key: 'version', label: 'Version', placeholder: '1.0', required: true },
    { key: 'template', label: 'Template', placeholder: 'You are a helpful assistant…', required: true, multiline: true },
    { key: 'variables', label: 'Variables (comma-separated)', placeholder: 'context, question' },
  ],
  application: [
    { key: 'version', label: 'Version', placeholder: '1.1', required: true },
    { key: 'changelog', label: 'Changelog', placeholder: 'What changed…', multiline: true },
    {
      key: 'deployment_environment',
      label: 'Deployment environment',
      options: ['', 'development', 'staging', 'production'],
    },
  ],
  tool: [
    { key: 'version', label: 'Version', placeholder: '1.1', required: true },
    { key: 'changelog', label: 'Changelog', placeholder: 'What changed…', multiline: true },
    {
      key: 'deployment_environment',
      label: 'Deployment environment',
      options: ['', 'development', 'staging', 'production'],
    },
  ],
  artifact: [
    { key: 'version', label: 'Version', placeholder: '1.1', required: true },
    { key: 'changelog', label: 'Changelog', placeholder: 'What changed…', multiline: true },
  ],
  module: [
    { key: 'version', label: 'Version', placeholder: '1.1', required: true },
    { key: 'changelog', label: 'Changelog', placeholder: 'What changed…', multiline: true },
  ],
};

export function AddVersionDialog({ open, assetType, loading, error, onSubmit, onCancel }: AddVersionDialogProps) {
  const fields = FIELDS_BY_TYPE[assetType] ?? FIELDS_BY_TYPE.model;
  const initialState = Object.fromEntries(fields.map((f) => [f.key, '']));
  const [values, setValues] = useState<Record<string, string>>(initialState);

  useEffect(() => {
    if (open) {
      setValues(initialState);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, assetType]);

  if (!open) return null;

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    onSubmit(values);
  }

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next && !loading) onCancel();
      }}
    >
      <DialogContent showCloseButton={false} className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle id="add-version-title">Add version</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSubmit}>
          {fields.map((f) => (
            <div key={f.key} style={{ marginBottom: '1rem' }}>
              <label className="label" htmlFor={`av-${f.key}`}>
                {f.label}{f.required ? ' *' : ''}
              </label>
              {f.options ? (
                <Select
                  value={values[f.key] || '__blank__'}
                  onValueChange={(val) =>
                    setValues((v) => ({ ...v, [f.key]: val === '__blank__' ? '' : (val ?? '') }))
                  }
                  disabled={loading}
                >
                  <SelectTrigger
                    id={`av-${f.key}`}
                    className="w-full"
                    aria-label={f.label}
                  >
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {f.options.map((opt) => (
                      <SelectItem key={opt || 'blank'} value={opt || '__blank__'}>
                        {opt || '—'}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : f.multiline ? (
                <textarea
                  id={`av-${f.key}`}
                  className="flex min-h-[100px] w-full rounded-lg border border-input bg-transparent px-2.5 py-1 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
                  value={values[f.key] ?? ''}
                  onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
                  placeholder={f.placeholder}
                  required={f.required}
                  autoFocus={f.key === fields[0]?.key}
                />
              ) : (
                <Input
                  id={`av-${f.key}`}
                  value={values[f.key] ?? ''}
                  onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
                  placeholder={f.placeholder}
                  required={f.required}
                  autoFocus={f.key === fields[0]?.key}
                />
              )}
            </div>
          ))}
          {error && (
            <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem' }}>{error}</p>
          )}
          <DialogFooter className="mt-2">
            <Button type="button" variant="outline" onClick={onCancel} disabled={loading}>
              Cancel
            </Button>
            <Button type="submit" disabled={loading}>
              {loading ? 'Saving…' : 'Add version'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
