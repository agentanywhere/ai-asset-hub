'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { api } from '@/lib/api';

/** Natural-language assist that suggests a search query for Discover / Search. */
export function DiscoveryAssist() {
  const router = useRouter();
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [note, setNote] = useState('');

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError('');
    setNote('');
    try {
      const res = await api.postDiscoveryAssist({ question: question.trim() });
      if (res.note) setNote(res.note);
      const q = res.suggested_q?.trim();
      if (q) {
        router.push(`/search?q=${encodeURIComponent(q)}`);
      } else {
        setError('No suggested query returned');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Assist failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
      <p className="section-label">Ask discovery</p>
      <p className="cell-muted" style={{ fontSize: '0.875rem', marginBottom: '0.75rem' }}>
        Describe what you need in plain language. We suggest a search query and open Global search.
      </p>
      <form onSubmit={handleSubmit} style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'flex-start' }}>
        <label htmlFor="discovery-assist-q" style={{ position: 'absolute', width: 1, height: 1, overflow: 'hidden', clip: 'rect(0 0 0 0)' }}>
          Question
        </label>
        <input
          id="discovery-assist-q"
          className="input"
          style={{ flex: '1 1 240px' }}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. fraud models with Indian residency"
          aria-label="Discovery question"
          disabled={loading}
        />
        <button type="submit" className="btn btn-primary" disabled={loading || !question.trim()}>
          {loading ? 'Thinking…' : 'Suggest search'}
        </button>
      </form>
      {note && <p className="cell-muted" style={{ fontSize: '0.8125rem', marginTop: '0.5rem' }}>{note}</p>}
      {error && <p role="alert" style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginTop: '0.5rem' }}>{error}</p>}
    </div>
  );
}
