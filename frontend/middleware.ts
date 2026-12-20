import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

import { isPublicUnauthenticatedPath } from './lib/middleware-public-path';

export function middleware(request: NextRequest) {
  const token = request.cookies.get('auth_token')?.value;
  const path = request.nextUrl.pathname;
  if (isPublicUnauthenticatedPath(path)) return NextResponse.next();
  if (!token) return NextResponse.redirect(new URL('/login', request.url));
  return NextResponse.next();
}

// Keep this literal: Next statically validates matcher using path-to-regexp.
// Public exceptions, including /.well-known, belong in the handler above.
export const config = { matcher: ['/((?!api|_next/static|_next/image|favicon.ico).*)'] };
