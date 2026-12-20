'use client';

import { useState } from 'react';

type ModelCardEditorProps = {
  value: Record<string, unknown> | null | undefined;
  onChange: (card: Record<string, unknown>) => void;
  disabled?: boolean;
};

const TEMPLATE: Record<string, unknown> = {
  status: 'IN_DEV',
  intended_use: '',
  training_data: '',
  performance_metrics: {},
  ethical_considerations: '',
  limitations: '',
};

export function ModelCardEditor({ value, onChange, disabled }: ModelCardEditorProps) {
  const initial = value ?? TEMPLATE;
  const [raw, setRaw] = useState(JSON.stringify(initial, null, 2));
  const [parseError, setParseError] = useState('');
  const [mode, setMode] = useState<'form' | 'json'>('form');

  const card = (() => {
    try { return JSON.parse(raw) as Record<string, unknown>; } catch { return initial; }
  })();

  function handleRawChange(text: string) {
    setRaw(text);
    try {
      const parsed = JSON.parse(text) as Record<string, unknown>;
      setParseError('');
      onChange(parsed);
    } catch {
      setParseError('Invalid JSON');
    }
  }

  function handleFieldChange(key: string, val: string) {
    const updated = { ...card, [key]: val };
    setRaw(JSON.stringify(updated, null, 2));
    setParseError('');
    onChange(updated);
  }

  const FORM_FIELDS = [
    { key: 'status', label: 'Status', placeholder: 'IN_DEV | LIVE | DEPRECATED' },
    { key: 'intended_use', label: 'Intended use', placeholder: 'Describe the primary use cases.' },
    { key: 'training_data', label: 'Training data', placeholder: 'Describe the datasets used.' },
    { key: 'ethical_considerations', label: 'Ethical considerations', placeholder: 'Potential biases, fairness notes…' },
    { key: 'limitations', label: 'Limitations', placeholder: 'Known limitations and failure modes.' },
  ];

  return (
    <div>
      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem' }}>
        <button
          type="button"
          className="btn btn-ghost"
          style={{ fontSize: '0.75rem', padding: '0.25rem 0.625rem', fontWeight: mode === 'form' ? 700 : 500, background: mode === 'form' ? 'var(--primary-light)' : undefined, color: mode === 'form' ? 'var(--primary)' : undefined }}
          onClick={() => setMode('form')}
        >
          Form view
        </button>
        <button
          type="button"
          className="btn btn-ghost"
          style={{ fontSize: '0.75rem', padding: '0.25rem 0.625rem', fontWeight: mode === 'json' ? 700 : 500, background: mode === 'json' ? 'var(--primary-light)' : undefined, color: mode === 'json' ? 'var(--primary)' : undefined }}
          onClick={() => setMode('json')}
        >
          JSON editor
        </button>
      </div>

      {mode === 'form' ? (
        FORM_FIELDS.map((f) => (
          <div key={f.key} style={{ marginBottom: '0.875rem' }}>
            <label className="label" htmlFor={`mc-${f.key}`}>{f.label}</label>
            <textarea
              id={`mc-${f.key}`}
              className="input"
              style={{ minHeight: 60, resize: 'vertical' }}
              value={String(card[f.key] ?? '')}
              onChange={(e) => handleFieldChange(f.key, e.target.value)}
              placeholder={f.placeholder}
              disabled={disabled}
            />
          </div>
        ))
      ) : (
        <>
          <textarea
            className="input mono"
            style={{ minHeight: 220, resize: 'vertical', fontSize: '0.8125rem' }}
            value={raw}
            onChange={(e) => handleRawChange(e.target.value)}
            aria-label="Model card JSON editor"
            disabled={disabled}
          />
          {parseError && (
            <p style={{ color: 'var(--danger)', fontSize: '0.75rem', marginTop: '0.25rem' }}>{parseError}</p>
          )}
        </>
      )}
    </div>
  );
}
