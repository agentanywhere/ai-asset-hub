import type { ReactNode } from 'react';

export function HelpDocSection({
  id,
  title,
  content,
  children,
}: {
  id: string;
  title: string;
  /** Short intro paragraph (plain text). */
  content?: string;
  /** Rich body: lists, code blocks, subheadings. */
  children?: ReactNode;
}) {
  return (
    <section id={id} className="card content-card help-doc-section">
      <h2 className="content-card-title help-doc-section-title">{title}</h2>
      {content ? (
        <p className="content-card-body help-doc-intro">{content}</p>
      ) : null}
      {children ? <div className="help-doc-body">{children}</div> : null}
    </section>
  );
}
