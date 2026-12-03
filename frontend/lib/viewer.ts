import type { SessionState } from "@/lib/session";

/**
 * Who is looking at the map. A member gets their places, the route check and
 * the rest; a guest (signed out, or signed in to an account that isn't a
 * member of this Bugout) sees the public layers only and a prompt to sign in
 * where the personal features would be, and the screens make no personal
 * API calls for them.
 */
export type Viewer =
  | { kind: "member"; userId: string; email: string; isAdmin: boolean }
  | { kind: "guest"; account: { email: string } | null };

export function viewerOf(state: SessionState): Viewer {
  if (state.kind === "member") {
    return {
      kind: "member",
      userId: state.user.id,
      email: state.user.email,
      isAdmin: state.user.role === "admin",
    };
  }
  return {
    kind: "guest",
    account: state.kind === "not_a_member" ? { email: state.user.email } : null,
  };
}

/** Whether the viewer may use their own places (and the API calls behind them). */
export function isMember(viewer: Viewer): viewer is Extract<Viewer, { kind: "member" }> {
  return viewer.kind === "member";
}
