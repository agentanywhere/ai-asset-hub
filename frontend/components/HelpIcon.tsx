'use client';

import { useState, useRef, useEffect } from 'react';
import { Info } from 'lucide-react';

export function HelpIcon({ title, children }: { title: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    if (open) {
      document.addEventListener('mousedown', handleClickOutside);
      return () => document.removeEventListener('mousedown', handleClickOutside);
    }
  }, [open]);

  return (
    <div ref={ref} style={{ position: 'relative', display: 'inline-flex', alignItems: 'center', verticalAlign: 'middle' }}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="btn btn-ghost"
        style={{ padding: '0.25rem', minWidth: 'auto', color: 'var(--text-muted)' }}
        aria-label={title}
        title={title}
      >
        <Info size={16} strokeWidth={2.2} />
      </button>
      {open && (
        <div
          role="tooltip"
          className="card content-card help-icon-popover"
          style={{
            position: 'absolute',
            left: '100%',
            top: 0,
            marginLeft: '0.5rem',
            minWidth: 220,
            maxWidth: 380,
            padding: '0.75rem 1rem',
            zIndex: 50,
            boxShadow: 'var(--shadow-lg, 0 10px 15px -3px rgba(0,0,0,0.1))',
            fontSize: '0.8125rem',
            lineHeight: 1.5,
            color: 'var(--text-secondary)',
          }}
        >
          {children}
        </div>
      )}
    </div>
  );
}
