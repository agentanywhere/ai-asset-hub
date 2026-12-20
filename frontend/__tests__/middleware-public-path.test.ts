import { isPublicUnauthenticatedPath } from '../lib/middleware-public-path';

describe('isPublicUnauthenticatedPath', () => {
  it('opens login, quickstart and the whole /.well-known prefix', () => {
    expect(isPublicUnauthenticatedPath('/login')).toBe(true);
    expect(isPublicUnauthenticatedPath('/login/forgot-password')).toBe(true);
    expect(isPublicUnauthenticatedPath('/quickstart')).toBe(true);
    expect(isPublicUnauthenticatedPath('/.well-known')).toBe(true);
    expect(isPublicUnauthenticatedPath('/.well-known/hub-keys')).toBe(true);
    expect(isPublicUnauthenticatedPath('/.well-known/pre-release-tidy-probe.txt')).toBe(true);
  });

  it('does not open private app routes', () => {
    expect(isPublicUnauthenticatedPath('/models')).toBe(false);
    expect(isPublicUnauthenticatedPath('/')).toBe(false);
    expect(isPublicUnauthenticatedPath('/well-known/hub-keys')).toBe(false);
  });
});
