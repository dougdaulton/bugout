import { NextRequest, NextResponse } from "next/server";

const PUBLIC_EXACT = new Set(["/", "/login", "/login/two-step", "/auth/verify"]);
// /api/* is proxied to the Python backend, which does its own auth checks.
const PUBLIC_PREFIXES = ["/api/"];

function isPublic(pathname: string): boolean {
  if (PUBLIC_EXACT.has(pathname)) return true;
  return PUBLIC_PREFIXES.some((p) => pathname === p || pathname.startsWith(p));
}

// The backend's session cookie (Sane's default name). Its value is checked by
// the backend; this is only a fast redirect for signed-out visitors.
const SESSION_COOKIE = process.env.SESSION_COOKIE_NAME ?? "sane_session";

function hasSessionCookie(req: NextRequest): boolean {
  return Boolean(req.cookies.get(SESSION_COOKIE));
}

export function middleware(req: NextRequest): NextResponse {
  const { pathname } = req.nextUrl;
  if (isPublic(pathname)) return NextResponse.next();

  if (!hasSessionCookie(req)) {
    return NextResponse.redirect(new URL("/login", req.nextUrl.origin));
  }
  return NextResponse.next();
}

export const config = {
  matcher: [
    "/((?!_next/static|_next/image|favicon\\.ico|manifest\\.webmanifest|icon\\.svg|.*\\.(?:png|jpg|jpeg|gif|svg|ico|webp|css|js|map|txt|woff2?)$).*)",
  ],
};
