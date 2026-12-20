'use client';

import { useState } from 'react';
import { api } from '@/lib/api';

/**
 * Presigned MinIO URL download (artifacts only). Kept for programmatic /
 * same-network use. Detail pages use VersionContentDownloadButton (streaming
 * GET) because SigV4 URLs embed the Docker-internal hostname and are unreachable
 * from a browser outside the compose network.
 */
export function DownloadButton({
  artifactId,
  versionId,
}: {
  artifactId: string;
  versionId?: string;
}) {
  const [loading, setLoading] = useState(false);

  async function handleClick() {
    setLoading(true);
    try {
      if (versionId) {
        const { url } = await api.getVersionContentDownloadUrl('artifacts', artifactId, versionId);
        window.open(url, '_blank');
      } else {
        const { url } = await api.getArtifactDownloadUrl(artifactId);
        window.open(url, '_blank');
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <button type="button" onClick={handleClick} disabled={loading} className="btn btn-ghost" style={{ fontSize: '0.875rem' }}>
      {loading ? 'Preparing…' : 'Download file'}
    </button>
  );
}
