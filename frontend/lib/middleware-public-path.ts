/** Paths that must never redirect an unauthenticated visitor to /login. */
export function isPublicUnauthenticatedPath(path: string): boolean {
  if (path === '/login' || path.startsWith('/login/')) return true;
  if (path === '/quickstart' || path === '/quickstart/') return true;
  if (path === '/.well-known' || path.startsWith('/.well-known/')) return true;
  return false;
}
