/**
 * CustodyIndicator unit tests.
 */
import { resolveCustodyIndicator } from '@/components/asset/CustodyIndicator';

describe('resolveCustodyIndicator', () => {
  it('marks uploaded content as Hub holds bytes', () => {
    const r = resolveCustodyIndicator({
      content_kind: 'uploaded',
      storage_path: 'custody/model/x/blob',
    });
    expect(r.state).toBe('custody');
    expect(r.holdsBytes).toBe(true);
  });

  it('marks external_uri as Reference only', () => {
    const r = resolveCustodyIndicator({
      content_kind: 'external_uri',
      external_uri: 's3://bucket/x',
    });
    expect(r.state).toBe('reference');
    expect(r.holdsBytes).toBe(false);
  });

  it('marks retrieving metadata', () => {
    const r = resolveCustodyIndicator({
      content_kind: 'none',
      metadata: { custody: { retrieval_status: 'downloading' } },
    });
    expect(r.state).toBe('retrieving');
  });
});
