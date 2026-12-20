'use client';

type PaginationProps = {
  skip: number;
  limit: number;
  total: number;
  onPage: (newSkip: number) => void;
};

export function Pagination({ skip, limit, total, onPage }: PaginationProps) {
  if (total <= limit) return null;
  const page = Math.floor(skip / limit);
  const pageCount = Math.ceil(total / limit);

  return (
    <nav
      aria-label="Pagination"
      style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginTop: '1rem', flexWrap: 'wrap' }}
    >
      <button
        className="btn btn-ghost"
        style={{ padding: '0.375rem 0.75rem', fontSize: '0.8125rem' }}
        onClick={() => onPage(Math.max(0, skip - limit))}
        disabled={skip === 0}
        aria-label="Previous page"
      >
        ← Prev
      </button>

      {Array.from({ length: pageCount }, (_, i) => {
        const pageSkip = i * limit;
        const isCurrent = i === page;
        return (
          <button
            key={i}
            className="btn btn-ghost"
            style={{
              padding: '0.375rem 0.625rem',
              fontSize: '0.8125rem',
              fontWeight: isCurrent ? 700 : 500,
              background: isCurrent ? 'var(--primary-light)' : undefined,
              color: isCurrent ? 'var(--primary)' : undefined,
              borderColor: isCurrent ? 'var(--primary)' : undefined,
            }}
            onClick={() => onPage(pageSkip)}
            aria-current={isCurrent ? 'page' : undefined}
            aria-label={`Page ${i + 1}`}
          >
            {i + 1}
          </button>
        );
      })}

      <button
        className="btn btn-ghost"
        style={{ padding: '0.375rem 0.75rem', fontSize: '0.8125rem' }}
        onClick={() => onPage(skip + limit)}
        disabled={skip + limit >= total}
        aria-label="Next page"
      >
        Next →
      </button>

      <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginLeft: '0.25rem' }}>
        {skip + 1}–{Math.min(skip + limit, total)} of {total}
      </span>
    </nav>
  );
}
