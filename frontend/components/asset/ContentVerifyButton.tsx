'use client';

import { useState } from 'react';
import { Button } from '@/components/ui/button';

type VerifyResult = {
  valid: boolean;
  message: string;
  detail?: string | null;
};

type ContentVerifyButtonProps = {
  onVerify: () => Promise<VerifyResult>;
  label?: string;
  disabled?: boolean;
};

export function ContentVerifyButton({ onVerify, label = 'Verify content', disabled }: ContentVerifyButtonProps) {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<VerifyResult | null>(null);

  async function handleVerify() {
    setLoading(true);
    setResult(null);
    try {
      const res = await onVerify();
      setResult(res);
    } catch (err) {
      setResult({ valid: false, message: err instanceof Error ? err.message : 'Verification failed' });
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
      <Button
        type="button"
        variant="outline"
        onClick={handleVerify}
        disabled={disabled || loading}
        aria-label={label}
      >
        {loading ? 'Verifying…' : label}
      </Button>

      {result && (
        <span
          data-testid="content-verify-status"
          style={{
            fontSize: '0.8125rem',
            fontWeight: 600,
            color: result.valid ? 'var(--verify-ok)' : 'var(--danger)',
            display: 'flex',
            alignItems: 'center',
            gap: '0.25rem',
          }}
          role="status"
          aria-live="polite"
        >
          {result.valid ? '✓' : '✗'} {result.message}
          {result.detail && (
            <span style={{ fontWeight: 400, color: 'var(--text-muted)' }}>({result.detail})</span>
          )}
        </span>
      )}
    </div>
  );
}
