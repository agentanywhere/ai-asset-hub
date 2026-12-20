'use client';

import { TagInput } from './TagInput';

export type AssetFormValues = {
  name: string;
  description: string;
  owner: string;
  tags: string[];
};

type AssetFormFieldsProps = {
  values: AssetFormValues;
  onChange: (updates: Partial<AssetFormValues>) => void;
  disabled?: boolean;
  nameLabel?: string;
  namePlaceholder?: string;
  fieldErrors?: Record<string, string>;
};

export function AssetFormFields({
  values,
  onChange,
  disabled,
  nameLabel = 'Name',
  namePlaceholder = '',
  fieldErrors = {},
}: AssetFormFieldsProps) {
  return (
    <>
      <div style={{ marginBottom: '1rem' }}>
        <label className="label" htmlFor="af-name">
          {nameLabel} *
        </label>
        <input
          id="af-name"
          className="input"
          value={values.name}
          onChange={(e) => onChange({ name: e.target.value })}
          placeholder={namePlaceholder}
          required
          disabled={disabled}
          aria-invalid={!!fieldErrors.name}
          aria-describedby={fieldErrors.name ? 'af-name-err' : undefined}
        />
        {fieldErrors.name && (
          <p id="af-name-err" style={{ color: 'var(--danger)', fontSize: '0.75rem', marginTop: '0.25rem' }}>
            {fieldErrors.name}
          </p>
        )}
      </div>

      <div style={{ marginBottom: '1rem' }}>
        <label className="label" htmlFor="af-description">Description</label>
        <textarea
          id="af-description"
          className="input"
          value={values.description}
          onChange={(e) => onChange({ description: e.target.value })}
          placeholder="Optional description"
          disabled={disabled}
          style={{ minHeight: 80 }}
        />
      </div>

      <div style={{ marginBottom: '1rem' }}>
        <label className="label" htmlFor="af-owner">Owner</label>
        <input
          id="af-owner"
          className="input"
          value={values.owner}
          onChange={(e) => onChange({ owner: e.target.value })}
          placeholder="e.g. risk-team"
          disabled={disabled}
          aria-describedby={fieldErrors.owner ? 'af-owner-err' : undefined}
        />
        {fieldErrors.owner && (
          <p id="af-owner-err" style={{ color: 'var(--danger)', fontSize: '0.75rem', marginTop: '0.25rem' }}>
            {fieldErrors.owner}
          </p>
        )}
      </div>

      <div style={{ marginBottom: '1rem' }}>
        <label className="label" htmlFor="tag-input-field">Tags</label>
        <TagInput
          value={values.tags}
          onChange={(tags) => onChange({ tags })}
          disabled={disabled}
          placeholder="Type a tag and press Enter"
        />
        <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
          Press Enter or comma to add each tag.
        </p>
      </div>
    </>
  );
}
