/**
 * Issue 2: the sign-in page showed a bare "Internal Server Error". That text is
 * what the Next.js rewrite proxy answers when it cannot get a reply from the
 * API (down, connection dropped, or no answer within 30 seconds). The API's own
 * errors are JSON and keep their message.
 */
import { apiErrorMessage } from '@/lib/api';

describe('apiErrorMessage', () => {
  it('names the unreachable API when the proxy answers plain text', () => {
    const message = apiErrorMessage(500, 'Internal Server Error');
    expect(message).toContain('could not be reached (HTTP 500)');
    expect(message).toContain('docker compose logs api');
  });

  it('treats an HTML gateway page or an empty 5xx body the same way', () => {
    expect(apiErrorMessage(502, '<html><body>Bad Gateway</body></html>')).toContain(
      'could not be reached (HTTP 502)',
    );
    expect(apiErrorMessage(504, '')).toContain('could not be reached (HTTP 504)');
  });

  it("keeps the API's own JSON 500 message", () => {
    expect(
      apiErrorMessage(500, '{"detail":"Sign in failed. Check backend logs for details."}'),
    ).toBe('Sign in failed. Check backend logs for details.');
    expect(apiErrorMessage(500, '{"detail":"Internal server error"}')).toBe('Internal server error');
  });

  it('keeps the existing handling of client errors', () => {
    expect(apiErrorMessage(401, '{"detail":"Incorrect email or password"}')).toBe(
      'Incorrect email or password',
    );
    expect(
      apiErrorMessage(429, '{"detail":{"code":"rate_limit.exceeded","message":"Too many attempts."}}'),
    ).toBe('Too many attempts.');
    expect(apiErrorMessage(422, '{"detail":[{"msg":"field required"},{"msg":"bad email"}]}')).toBe(
      'field required; bad email',
    );
    expect(apiErrorMessage(404, 'Not Found')).toBe('Not Found');
    expect(apiErrorMessage(400, '')).toBe('HTTP 400');
    expect(apiErrorMessage(409, '{"error":"other shape"}')).toBe('{"error":"other shape"}');
  });
});
