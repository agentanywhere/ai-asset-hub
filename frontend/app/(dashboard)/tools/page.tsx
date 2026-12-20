import Link from 'next/link';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';
import { ToolsListClient } from './ToolsListClient';

export default function ToolsPage() {
  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Tools' }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <h1 className="page-title">Tools & APIs</h1>
            <p className="page-subtitle">
              Callable services and connectors (REST or MCP). Version endpoint URLs and promote through lifecycle.
            </p>
          </div>
          <HelpIcon title="Tools help">
            <p>
              Register HTTP APIs, MCP tools, or connectors. The <strong>type</strong> field distinguishes rest vs mcp.
              Attach an endpoint URL per version and verify reachability from the detail page.
            </p>
          </HelpIcon>
        </div>
        <Link href="/tools/new" className="btn btn-primary">
          Register tool
        </Link>
      </header>

      <ToolsListClient />
    </>
  );
}
