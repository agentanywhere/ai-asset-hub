import Link from 'next/link';
import {
  BookOpen,
  Compass,
  KeyRound,
  PackageCheck,
  Server,
  TerminalSquare,
  ExternalLink,
  PlayCircle,
} from 'lucide-react';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { ReplayOnboardingTour } from '@/components/ReplayOnboardingTour';
import { HelpDocSection } from './HelpDocSection';

/** Same-origin API docs via Next rewrite (never emit Docker DNS like http://api:8000). */
const API_DOCS_URL = '/api/docs';

const TOPICS: {
  href: string;
  external?: boolean;
  icon: React.ReactNode;
  title: string;
  description: string;
}[] = [
  {
    href: '#getting-started',
    icon: <Compass size={18} aria-hidden />,
    title: 'Get started',
    description: 'Sign in, load demo data, and find your way around in the first five minutes.',
  },
  {
    href: '#sidebar',
    icon: <BookOpen size={18} aria-hidden />,
    title: 'Where things live',
    description: 'A map of the left navigation: what each item is for and when to use it.',
  },
  {
    href: '#how-tos',
    icon: <PackageCheck size={18} aria-hidden />,
    title: 'Common tasks',
    description: 'Register a model, upload an artifact, publish and approve an internal module.',
  },
  {
    href: '#roles',
    icon: <KeyRound size={18} aria-hidden />,
    title: 'Sign in & roles',
    description: 'Default credentials, what viewer / editor / admin can do, and where SSO fits.',
  },
  {
    href: '#self-host',
    icon: <Server size={18} aria-hidden />,
    title: 'Self-host & operate',
    description: 'Run the stack with Docker Compose, configure URLs, and harden for production.',
  },
  {
    href: '#build',
    icon: <TerminalSquare size={18} aria-hidden />,
    title: 'API, SDK & CLI',
    description: 'REST under /api/v1, the Python SDK, and the ahub CLI for scripts and CI.',
  },
];

/** Doc filenames ship with the product tree; no private-GitHub URLs (anonymous 404). */
const BUNDLED_DOCS: { name: string; desc: string }[] = [
  { name: 'docs/QUICKSTART.md', desc: 'Shortest path: Docker, URLs, first login, first asset.' },
  { name: 'docs/USER-GUIDE.md', desc: 'Asset families, versions, content custody, lineage, audit, search.' },
  { name: 'docs/DOCKER.md', desc: 'Compose files, ports, volumes, env vars, production settings.' },
  { name: 'docs/API-REFERENCE.md', desc: 'REST reference and authentication patterns.' },
  { name: 'docs/CONSUMER-CI.md', desc: 'CI/CD: publish from a pipeline, gate a deploy on provenance.' },
  { name: 'docs/EXTENDING.md', desc: 'Storage backend contract, plugin seam, what belongs in core.' },
  { name: 'docs/EDITIONS.md', desc: 'Community versus commercial feature split.' },
  { name: 'docs/FAQ.md', desc: 'Common questions and fixes.' },
  { name: 'docs/TROUBLESHOOTING.md', desc: 'Symptom, cause and next step for common failures.' },
];

export default function HelpPage() {
  return (
    <>
      <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'Help' }]} />

      <header className="page-header help-hero">
        <h1 className="page-title">Help</h1>
        <p className="help-page-lead">
          Everything you need to use and run the Asset Hub. Pick a topic below, or open the in-page{' '}
          <strong>(i)</strong> icons for field-level guidance.
        </p>
        <div className="help-hero-actions">
          <a className="btn btn-primary" href={API_DOCS_URL} target="_blank" rel="noopener noreferrer">
            <ExternalLink size={14} aria-hidden />
            Interactive API docs
          </a>
          <Link className="btn btn-ghost" href="/quickstart">
            <PlayCircle size={14} aria-hidden />
            Public quick start
          </Link>
          <ReplayOnboardingTour />
        </div>
      </header>

      <section className="help-card-grid" aria-label="Help topics">
        {TOPICS.map((t) => (
          <a key={t.href} href={t.href} className="help-card">
            <span className="help-card-icon">{t.icon}</span>
            <h2 className="help-card-title">{t.title}</h2>
            <p className="help-card-desc">{t.description}</p>
          </a>
        ))}
      </section>

      <HelpDocSection
        id="getting-started"
        title="Get started"
        content="Three steps to a useful first session. Repeat any time you onboard a teammate."
      >
        <ol>
          <li>
            Sign in from <Link href="/login">Login</Link> using the email and password supplied
            by your administrator.
          </li>
          <li>
            Open <Link href="/">Asset catalog</Link> for counts. If empty and you are an admin, click{' '}
            <strong>Load demo data</strong> to seed sample models, datasets, prompts, and more.
          </li>
          <li>
            Open <Link href="/search">Search</Link>, type a term (e.g. <code>fraud</code>), narrow by type or tag,
            and save the query for reuse.
          </li>
        </ol>
        <div className="help-callout">
          <strong>Welcome tour</strong> — a guided overlay runs once on the dashboard. Use{' '}
          <em>Replay welcome tour</em> at the top of this page to see it again.
        </div>
      </HelpDocSection>

      <HelpDocSection
        id="sidebar"
        title="Where things live (sidebar map)"
        content="Each row matches a link in the left navigation, in the same order."
      >
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Menu item</th>
                <th>What it is</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  <Link href="/">Asset catalog</Link>
                </td>
                <td>Home dashboard: counts, recent items, and admin usage insights.</td>
              </tr>
              <tr>
                <td>
                  <Link href="/search">Search</Link>
                </td>
                <td>One query across models, datasets, prompts, applications, tools, artifacts, and modules.</td>
              </tr>
              <tr>
                <td>
                  <Link href="/models">Models</Link>
                </td>
                <td>Model registry: metadata, framework, task, versioned entries.</td>
              </tr>
              <tr>
                <td>
                  <Link href="/datasets">Datasets</Link>
                </td>
                <td>Dataset registry: metadata and version history.</td>
              </tr>
              <tr>
                <td>
                  <Link href="/prompts">Prompts</Link>
                </td>
                <td>Prompt library: reusable templates and versioned text.</td>
              </tr>
              <tr>
                <td>
                  <Link href="/artifacts">Artifacts</Link>
                </td>
                <td>File-backed binaries (checkpoints, bundles) with upload and presigned download.</td>
              </tr>
              <tr>
                <td>
                  <Link href="/modules">Modules</Link>
                </td>
                <td>
                  Internal module hub: governed registry for skill packages with publish, package upload, and
                  approval. <Link href="/modules/pending">Pending approvals</Link> queue (admins).
                </td>
              </tr>
              <tr>
                <td>
                  <Link href="/admin/governance">Governance</Link>
                </td>
                <td>
                  Commercial edition: tenant orgs, user invites, classification policy, integration mirrors. Requires{' '}
                  <code>EDITION=enterprise</code>.
                </td>
              </tr>
              <tr>
                <td>Help</td>
                <td>This page.</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="help-muted" style={{ marginTop: '0.75rem', marginBottom: 0 }}>
          <strong>Applications</strong> and <strong>Tools</strong> are asset types in search and counts, not
          top-level registries. Find them via global search and filters.
        </p>
      </HelpDocSection>

      <HelpDocSection
        id="how-tos"
        title="Common tasks"
        content="The shortest path to do something useful. Need more depth? Open the (i) on each page."
      >
        <div className="help-recipe-grid">
          <div className="help-recipe">
            <h3 className="help-recipe-title">Register a model</h3>
            <ol>
              <li>
                <Link href="/models">Models</Link> → <strong>Register model</strong>.
              </li>
              <li>Fill name, owner, license, tags, and an optional initial version.</li>
              <li>Add more versions later from the model detail page.</li>
            </ol>
          </div>
          <div className="help-recipe">
            <h3 className="help-recipe-title">Upload an artifact file</h3>
            <ol>
              <li>
                <Link href="/artifacts">Artifacts</Link> → <strong>Register artifact</strong>.
              </li>
              <li>
                On detail, <strong>Add version</strong> if needed → select the version → <strong>Upload file</strong> →{' '}
                <strong>Save content</strong>.
              </li>
              <li>
                Use <strong>Download file</strong> on that version; the current file pointer stays in sync.
              </li>
            </ol>
          </div>
          <div className="help-recipe">
            <h3 className="help-recipe-title">Register an application endpoint</h3>
            <ol>
              <li>
                <Link href="/applications">Applications</Link> → <strong>Register application</strong>.
              </li>
              <li>
                On detail, <strong>Add version</strong> → set content kind to <strong>Endpoint URL</strong> → save.
              </li>
              <li>
                <strong>Verify content</strong>, then promote lifecycle to published.
              </li>
            </ol>
          </div>
          <div className="help-recipe">
            <h3 className="help-recipe-title">Publish &amp; approve a module</h3>
            <ol>
              <li>
                <Link href="/modules">Modules</Link> → <strong>Create module</strong> →{' '}
                <strong>Publish new version</strong> → upload package.
              </li>
              <li>
                Admin: open <Link href="/modules/pending">Pending approvals</Link> → Approve or Reject.
              </li>
              <li>Consumers see <strong>Download</strong> on approved versions.</li>
            </ol>
          </div>
          <div className="help-recipe">
            <h3 className="help-recipe-title">Save a search</h3>
            <ol>
              <li>
                <Link href="/search">Search</Link> → set query and filters.
              </li>
              <li>
                Under <strong>Saved searches</strong>, name and save it.
              </li>
              <li>Click the saved name later to re-run instantly.</li>
            </ol>
          </div>
          <div className="help-recipe">
            <h3 className="help-recipe-title">Enable semantic search</h3>
            <ol>
              <li>
                API needs an embedding key. See <code>docs/USER-GUIDE.md</code> in the product tree, or the{' '}
                <Link href="/quickstart">public quick start</Link>.
              </li>
              <li>
                Admin: <code>POST /api/v1/embed/backfill</code> once.
              </li>
              <li>
                On <Link href="/search">Search</Link>, tick <strong>Semantic</strong>.
              </li>
            </ol>
          </div>
          <div className="help-recipe">
            <h3 className="help-recipe-title">Issue an API key (admin)</h3>
            <ol>
              <li>
                Open <Link href="/settings/api-keys">API keys</Link> in the header.
              </li>
              <li>Create a key, copy the <code>ahub_…</code> token.</li>
              <li>
                Send as <code>X-API-Key</code> from CI / CLI / SDK.
              </li>
            </ol>
          </div>
        </div>
      </HelpDocSection>

      <HelpDocSection
        id="roles"
        title="Sign in &amp; roles"
        content="Email + password authentication. API keys for scripts. SSO and tenant orgs in the commercial edition."
      >
        <div className="help-roles-grid">
          <div className="help-role-card">
            <div className="help-role-card-name">Viewer</div>
            <p>Read-only catalog, search, registries, and downloads where policy allows.</p>
          </div>
          <div className="help-role-card">
            <div className="help-role-card-name">Editor</div>
            <p>
              Viewer plus: create and update assets, upload artifact files, publish module versions and packages.
              Cannot approve modules or manage users.
            </p>
          </div>
          <div className="help-role-card">
            <div className="help-role-card-name">Admin</div>
            <p>
              Editor plus: load demo data, register users, create API keys, run embedding backfill, and approve or
              reject module versions.
            </p>
          </div>
        </div>
        <div className="help-callout" style={{ marginTop: '1rem' }}>
          <strong>Commercial edition</strong> — when the API runs with <code>EDITION=enterprise</code>, admins get{' '}
          <Link href="/admin/governance">Governance</Link> for tenant orgs, invites, classification policy, and
          integration mirrors. SSO via OIDC may provision users; tenant org assignment is still set from the
          directory table.
        </div>
      </HelpDocSection>

      <HelpDocSection
        id="self-host"
        title="Self-host &amp; operate"
        content="Docker Compose is the recommended path. Same image set powers local dev and small production."
      >
        <pre className="help-code">docker compose up --build</pre>
        <ul>
          <li>
            <strong>UI:</strong> <code>http://localhost:9000</code> (default Compose host port)
          </li>
          <li>
            <strong>API:</strong> <code>http://localhost:9001</code> ·{' '}
            <a href={API_DOCS_URL} target="_blank" rel="noopener noreferrer">
              interactive docs
            </a>{' '}
            (same-origin <code>/api/docs</code>)
          </li>
          <li>
            <strong>PostgreSQL:</strong> host port <code>9432</code> (avoids local <code>5432</code>).
          </li>
          <li>
            Stop with <code>docker compose down</code>. Helpful Make targets: <code>make up</code>,{' '}
            <code>make down</code>, <code>make build</code>, <code>make test-backend-unit</code>.
          </li>
        </ul>
        <div className="help-callout">
          <strong>Before production:</strong> set <code>SECRET_KEY</code>, <code>ADMIN_EMAIL</code>,{' '}
          <code>ADMIN_PASSWORD</code>, real <code>CORS_ORIGINS</code>, terminate TLS at your proxy, and use managed
          PostgreSQL plus durable object storage. Report vulnerabilities through the private advisory route in{' '}
          <code>SECURITY.md</code>, never in a public issue.
        </div>
        <p className="help-muted" style={{ marginBottom: 0 }}>
          Local dev without Docker? See <code>docs/DOCKER.md</code> in the product tree for compose files,
          ports and environment variables, or start from the{' '}
          <Link href="/quickstart">public quick start</Link>.
        </p>
      </HelpDocSection>

      <HelpDocSection
        id="build"
        title="API, SDK &amp; CLI"
        content="The browser UI is a thin client over /api/v1. Same auth and same data over HTTPS."
      >
        <ul>
          <li>
            <strong>Base path:</strong> <code>/api/v1</code>
          </li>
          <li>
            <strong>Auth:</strong> session cookie after UI login,{' '}
            <code>Authorization: Bearer &lt;jwt&gt;</code>, or <code>X-API-Key: ahub_…</code>.
          </li>
          <li>
            <strong>Live spec:</strong>{' '}
            <a href={API_DOCS_URL} target="_blank" rel="noopener noreferrer">
              {API_DOCS_URL}
            </a>
          </li>
        </ul>
        <h3>Python SDK and ahub CLI</h3>
        <pre className="help-code">{`pip install -e sdk/python
export AHUB_BASE_URL=http://localhost:9001
export AHUB_API_KEY=ahub_...
ahub search -q "your query"`}</pre>
        <p className="help-muted" style={{ marginBottom: 0 }}>
          See <code>sdk/python/README.md</code> and <code>docs/API-REFERENCE.md</code> in the repository.
        </p>
      </HelpDocSection>

      <HelpDocSection id="docs" title="Documentation">
        <p className="help-muted">
          These files ship with the product. Open them in your checkout; they are not published as anonymous web
          pages.
        </p>
        <div className="help-doclinks">
          {BUNDLED_DOCS.map((d) => (
            <div key={d.name} className="help-doclink">
              <span className="help-doclink-name">{d.name}</span>
              <span className="help-doclink-desc">{d.desc}</span>
            </div>
          ))}
        </div>
      </HelpDocSection>

      <div className="help-footer-card">
        <div className="help-footer-text">
          Apache 2.0 · CONTRIBUTING.md · CODE_OF_CONDUCT.md · SECURITY.md (in the product tree).
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <Link className="btn btn-ghost" href="/">
            <PlayCircle size={14} aria-hidden />
            Back to catalog
          </Link>
          <Link className="btn btn-ghost" href="/quickstart">
            <PlayCircle size={14} aria-hidden />
            Quick start
          </Link>
        </div>
      </div>
    </>
  );
}
