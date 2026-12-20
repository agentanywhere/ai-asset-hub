import Link from 'next/link';

export type Crumb = { label: string; href?: string };

export function Breadcrumbs({ items }: { items: Crumb[] }) {
  return (
    <nav className="breadcrumbs" aria-label="Breadcrumb">
      {items.map((item, i) => (
        <span key={i} className="breadcrumbs-item">
          {i > 0 && <span className="breadcrumbs-sep">/</span>}
          {item.href ? (
            <Link href={item.href} className="breadcrumbs-link">
              {item.label}
            </Link>
          ) : (
            <span className="breadcrumbs-current">{item.label}</span>
          )}
        </span>
      ))}
    </nav>
  );
}
