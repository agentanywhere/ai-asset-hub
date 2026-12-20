'use client';

import { useState, KeyboardEvent } from 'react';

type TagInputProps = {
  value: string[];
  onChange: (tags: string[]) => void;
  placeholder?: string;
  id?: string;
  disabled?: boolean;
};

export function TagInput({ value, onChange, placeholder = 'Add tag…', id, disabled }: TagInputProps) {
  const [draft, setDraft] = useState('');

  function addTag(raw: string) {
    const tag = raw.trim().toLowerCase();
    if (tag && !value.includes(tag)) {
      onChange([...value, tag]);
    }
    setDraft('');
  }

  function handleKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      addTag(draft);
    } else if (e.key === 'Backspace' && !draft && value.length > 0) {
      onChange(value.slice(0, -1));
    }
  }

  function removeTag(tag: string) {
    onChange(value.filter((t) => t !== tag));
  }

  return (
    <div
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        gap: '0.375rem',
        border: '1px solid var(--border)',
        borderRadius: 'var(--radius-sm)',
        padding: '0.375rem 0.5rem',
        background: 'var(--bg-elevated)',
        minHeight: '2.25rem',
        cursor: 'text',
      }}
      onClick={() => document.getElementById(id ?? 'tag-input-field')?.focus()}
    >
      {value.map((tag) => (
        <span
          key={tag}
          className="badge badge-accent"
          style={{ display: 'inline-flex', alignItems: 'center', gap: '0.2rem' }}
        >
          {tag}
          {!disabled && (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); removeTag(tag); }}
              aria-label={`Remove tag ${tag}`}
              style={{
                border: 'none',
                background: 'none',
                cursor: 'pointer',
                padding: '0 0.1rem',
                color: 'inherit',
                lineHeight: 1,
                fontSize: '0.875rem',
              }}
            >
              ×
            </button>
          )}
        </span>
      ))}
      <input
        id={id ?? 'tag-input-field'}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={handleKey}
        onBlur={() => draft && addTag(draft)}
        placeholder={value.length === 0 ? placeholder : ''}
        disabled={disabled}
        style={{
          border: 'none',
          outline: 'none',
          flex: '1 0 80px',
          minWidth: 80,
          fontSize: '0.875rem',
          fontFamily: 'var(--font-sans)',
          background: 'transparent',
          color: 'var(--text-primary)',
        }}
        aria-label={placeholder}
        autoComplete="off"
      />
    </div>
  );
}
