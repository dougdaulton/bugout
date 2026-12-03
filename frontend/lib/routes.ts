/**
 * Which screens a signed-out visitor may open. The middleware sends them to
 * /login for any other path. The map and the preparedness guide are open to
 * everyone: they show public data only (fire, evacuation zones, alerts, kits),
 * and the map asks a visitor to sign in where its personal features would be.
 */
const PUBLIC_EXACT = new Set([
  "/",
  "/login",
  "/login/two-step",
  "/auth/verify",
  "/map",
  "/prepare",
]);
// /api/* is proxied to the Python backend, which does its own auth checks.
const PUBLIC_PREFIXES = ["/api/"];

export function isPublicPath(pathname: string): boolean {
  if (PUBLIC_EXACT.has(pathname)) return true;
  return PUBLIC_PREFIXES.some((p) => pathname === p || pathname.startsWith(p));
}
