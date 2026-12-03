import { redirect } from "next/navigation";
import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";
import type { DemoInfo } from "@/lib/demo";

/** Sane's signed-in user: GET /api/v1/auth/me (Sane's UserPublic). */
export type SaneUser = {
  id: string;
  email: string;
  created_at: string;
  is_sane_admin: boolean;
  display_name: string | null;
  preferred_language: string | null;
};

/** Bugout's GET /api/v1/membership: the signed-in user's place in Bugout. */
export type Membership = {
  userId: string;
  groupId: string;
  role: "admin" | "member";
};

/** A member of this Bugout: Sane's user plus their Bugout role. */
export type CurrentUser = SaneUser & { role: Membership["role"] };

/**
 * Who is here. Sessions are Sane's httpOnly `sane_session` cookie; identity is
 * Sane's /auth/me, and the Bugout role is /membership (which also joins an
 * owner, allowlisted or invited account on its first visit).
 */
export type SessionState =
  | { kind: "signed_out" }
  | { kind: "not_a_member"; user: SaneUser }
  | { kind: "member"; user: CurrentUser };

export async function getSessionState(): Promise<SessionState> {
  let membership: Membership;
  try {
    membership = await serverApi<Membership>("/api/v1/membership");
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return { kind: "signed_out" };
    if (err instanceof ApiError && err.code === "not_a_member") {
      const user = await serverApi<SaneUser>("/api/v1/auth/me").catch(() => null);
      return user ? { kind: "not_a_member", user } : { kind: "signed_out" };
    }
    throw err;
  }
  const user = await serverApi<SaneUser>("/api/v1/auth/me");
  return { kind: "member", user: { ...user, role: membership.role } };
}

/** The signed-in member, or null (signed out, or signed in but not a member). */
export async function getCurrentUser(): Promise<CurrentUser | null> {
  const state = await getSessionState();
  return state.kind === "member" ? state.user : null;
}

export async function requireUser(): Promise<CurrentUser> {
  const state = await getSessionState();
  if (state.kind === "not_a_member") redirect("/login?notice=not_a_member");
  if (state.kind !== "member") redirect("/login");
  return state.user;
}

/** Sane's GET /api/v1/auth/providers: the sign-in methods that are on. */
export type Providers = {
  password: boolean;
  magic_link: boolean;
  oauth: string[];
  /** Set only on a demo site: how often Sane's worker resets its data. */
  demo: DemoInfo | null;
};

export function signInProviders(): Promise<Providers> {
  return serverApi<Providers>("/api/v1/auth/providers");
}
