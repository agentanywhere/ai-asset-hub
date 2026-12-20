'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api } from '@/lib/api';
import { HelpIcon } from '@/components/HelpIcon';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';

export default function NewModulePage() {
  const router = useRouter();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [owner, setOwner] = useState('');
  const [orgScope, setOrgScope] = useState('');
  const [projectScope, setProjectScope] = useState('');
  const [tags, setTags] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const created = await api.createModule({
        name: name.trim(),
        description: description.trim() || undefined,
        owner: owner.trim() || undefined,
        org_scope: orgScope.trim() || undefined,
        project_scope: projectScope.trim() || undefined,
        tags: tags.trim() ? tags.split(',').map((t) => t.trim()).filter(Boolean) : undefined,
      });
      router.push(`/modules/${created.id}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create module');
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <header className="page-header">
        <Link href="/modules" className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← Modules
        </Link>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <h1 className="page-title">Create internal module</h1>
            <p className="page-subtitle">Define module ownership/scope, then publish versions for approval.</p>
          </div>
          <HelpIcon title="Create module help">
            <p>
              <strong>Name</strong> must be unique. Use <strong>org/project scope</strong> to segment teams, and tags for
              discovery. After create, you will publish versions and upload packages from the module page.
            </p>
            <p>Creating a module requires <strong>editor</strong> or <strong>admin</strong> role.</p>
          </HelpIcon>
        </div>
      </header>

      <Card style={{ padding: '1.5rem', maxWidth: 560 }}>
        <CardContent className="p-0">
          <form onSubmit={handleSubmit}>
            <label className="label" htmlFor="nm-name">Name *</label>
            <Input
              id="nm-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              style={{ marginBottom: '1rem' }}
            />

            <label className="label" htmlFor="nm-description">Description</label>
            <textarea
              id="nm-description"
              className="flex min-h-[100px] w-full rounded-lg border border-input bg-transparent px-2.5 py-1 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              style={{ marginBottom: '1rem' }}
            />

            <label className="label" htmlFor="nm-owner">Owner</label>
            <Input
              id="nm-owner"
              value={owner}
              onChange={(e) => setOwner(e.target.value)}
              placeholder="platform-team"
              style={{ marginBottom: '1rem' }}
            />

            <label className="label" htmlFor="nm-org">Org scope</label>
            <Input
              id="nm-org"
              value={orgScope}
              onChange={(e) => setOrgScope(e.target.value)}
              placeholder="platform"
              style={{ marginBottom: '1rem' }}
            />

            <label className="label" htmlFor="nm-project">Project scope</label>
            <Input
              id="nm-project"
              value={projectScope}
              onChange={(e) => setProjectScope(e.target.value)}
              placeholder="agents"
              style={{ marginBottom: '1rem' }}
            />

            <label className="label" htmlFor="nm-tags">Tags (comma-separated)</label>
            <Input
              id="nm-tags"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              placeholder="skill, internal"
              style={{ marginBottom: '1rem' }}
            />

            {error && <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem', fontWeight: 500 }}>{error}</p>}

            <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1rem' }}>
              <Button type="submit" disabled={loading}>
                {loading ? 'Creating…' : 'Create module'}
              </Button>
              <Link href="/modules" className="btn btn-ghost">Cancel</Link>
            </div>
          </form>
        </CardContent>
      </Card>
    </>
  );
}
